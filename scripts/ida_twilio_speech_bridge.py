"""Twilio <Connect><Stream> bridge for Ida's gated ElevenLabs Speech Engine.

Run this as a separate long-lived service, not inside Lambda. It is the only
audio path between Twilio and ElevenLabs. The Speech Engine brain is hosted on
the same process at /ws so disclosure playback acknowledgements can update the
same in-memory brain state.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import time
from typing import Any

from aiohttp import ClientSession, WSMsgType, web
from elevenlabs import AsyncElevenLabs
from twilio.request_validator import RequestValidator

from src.ida_speech_engine_brain import from_environment

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger("nhid.ida.twilio_bridge")

SPEECH_ENGINE_ID = os.environ.get("SPEECH_ENGINE_ID", "").strip()
PUBLIC_BRIDGE_URL = os.environ.get("PUBLIC_BRIDGE_URL", "").rstrip("/")
PUBLIC_BRIDGE_WS_URL = os.environ.get("PUBLIC_BRIDGE_WS_URL", "").strip()
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()

client: AsyncElevenLabs | None = None
speech_engine: Any = None
brain = None
token_lock = asyncio.Lock()
stream_tokens: dict[str, float] = {}


def _configuration_error() -> str | None:
    required = {
        "ELEVENLABS_API_KEY": os.environ.get("ELEVENLABS_API_KEY", "").strip(),
        "SPEECH_ENGINE_ID": SPEECH_ENGINE_ID,
        "TWILIO_AUTH_TOKEN": TWILIO_AUTH_TOKEN,
        "PUBLIC_BRIDGE_URL": PUBLIC_BRIDGE_URL,
        "PUBLIC_BRIDGE_WS_URL": PUBLIC_BRIDGE_WS_URL,
    }
    missing = [name for name, value in required.items() if not value]
    return ", ".join(missing) if missing else None


async def _issue_stream_token() -> str:
    token = secrets.token_urlsafe(32)
    async with token_lock:
        now = time.time()
        for key, expiry in list(stream_tokens.items()):
            if expiry <= now:
                stream_tokens.pop(key, None)
        stream_tokens[token] = now + 180
    return token


async def _consume_stream_token(token: str) -> bool:
    async with token_lock:
        expiry = stream_tokens.pop(token, None)
    return expiry is not None and expiry > time.time()


async def incoming_call(request: web.Request) -> web.Response:
    """Twilio voice webhook: return TwiML that routes the entire call to us."""
    if _configuration_error():
        return web.Response(status=503, text="Ida voice bridge is not configured")
    form = await request.post()
    signature = request.headers.get("X-Twilio-Signature", "")
    canonical_url = PUBLIC_BRIDGE_URL + request.rel_url.path_qs
    if not RequestValidator(TWILIO_AUTH_TOKEN).validate(canonical_url, form, signature):
        return web.Response(status=403, text="forbidden")

    token = await _issue_stream_token()
    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response><Connect>"
        f'<Stream url="{PUBLIC_BRIDGE_WS_URL}">'
        f'<Parameter name="bridge_token" value="{token}"/>'
        "</Stream></Connect></Response>"
    )
    return web.Response(text=twiml, content_type="text/xml")


async def speech_engine_brain(request: web.Request) -> web.WebSocketResponse:
    """ElevenLabs connects here with its signed Speech Engine authorization."""
    if speech_engine is None or brain is None:
        raise web.HTTPServiceUnavailable(text="Speech Engine is not configured")
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    session = speech_engine.create_session(ws, debug=False)

    async def on_init(conversation_id: str) -> None:
        await brain.on_init(conversation_id, session)

    async def on_transcript(transcript) -> None:
        await brain.on_transcript(transcript, session)

    async def on_close() -> None:
        brain.on_close(session)

    session.on("init", on_init)
    session.on("user_transcript", on_transcript)
    session.on("close", on_close)
    try:
        await session.run()
    finally:
        brain.on_close(session)
    return ws


async def media_stream(request: web.Request) -> web.WebSocketResponse:
    """Bidirectional Twilio stream; no agent audio can bypass this relay."""
    if client is None or brain is None:
        raise web.HTTPServiceUnavailable(text="Speech Engine is not configured")
    twilio_ws = web.WebSocketResponse()
    await twilio_ws.prepare(request)

    stream_sid: str | None = None
    conversation_id: str | None = None
    el_session: ClientSession | None = None
    el_ws = None
    pump_task: asyncio.Task | None = None
    disclosure_mark_pending: str | None = None
    disclosure_mark_invalidated = False
    first_agent_response = True

    async def pump_elevenlabs_to_twilio() -> None:
        nonlocal conversation_id, disclosure_mark_pending
        nonlocal disclosure_mark_invalidated, first_agent_response
        assert el_ws is not None
        async for msg in el_ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                event = json.loads(msg.data)
            except (TypeError, ValueError):
                logger.warning("Ignoring malformed ElevenLabs event")
                continue

            event_type = event.get("type")
            if event_type == "conversation_initiation_metadata":
                metadata = event.get("conversation_initiation_metadata_event") or {}
                conversation_id = (
                    metadata.get("conversation_id")
                    or event.get("conversation_id")
                )
            elif event_type == "audio":
                audio = (event.get("audio_event") or {}).get("audio_base_64")
                if audio and stream_sid:
                    await twilio_ws.send_str(json.dumps({
                        "event": "media",
                        "streamSid": stream_sid,
                        "media": {"payload": audio},
                    }))
            elif event_type == "interruption":
                if stream_sid:
                    await twilio_ws.send_str(json.dumps({
                        "event": "clear",
                        "streamSid": stream_sid,
                    }))
                if first_agent_response and conversation_id:
                    disclosure_mark_invalidated = True
                    disclosure_mark_pending = None
                    brain.mark_disclosure_interrupted(conversation_id)
            elif event_type == "agent_response_complete":
                if first_agent_response and stream_sid:
                    mark_name = "nhid-disclosure-" + secrets.token_hex(8)
                    disclosure_mark_pending = mark_name
                    disclosure_mark_invalidated = False
                    await twilio_ws.send_str(json.dumps({
                        "event": "mark",
                        "streamSid": stream_sid,
                        "mark": {"name": mark_name},
                    }))
                    first_agent_response = False
            elif event_type == "ping":
                ping_event = (event.get("ping_event") or {}).get("event_id")
                await el_ws.send_str(json.dumps({
                    "type": "pong",
                    "event_id": ping_event,
                }))

    try:
        async for msg in twilio_ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                event = json.loads(msg.data)
            except (TypeError, ValueError):
                await twilio_ws.close(code=1003, message=b"invalid event")
                break

            event_type = event.get("event")
            if event_type == "start":
                start = event.get("start") or {}
                stream_sid = start.get("streamSid")
                params = start.get("customParameters") or {}
                token = str(params.get("bridge_token") or "")
                if not stream_sid or not await _consume_stream_token(token):
                    await twilio_ws.close(code=1008, message=b"unauthorized stream")
                    break

                el_session = ClientSession()
                signed = await client.conversational_ai.conversations.get_signed_url(
                    agent_id=SPEECH_ENGINE_ID,
                )
                el_ws = await el_session.ws_connect(signed.signed_url)
                await el_ws.send_str(json.dumps({
                    "type": "conversation_initiation_client_data",
                }))
                pump_task = asyncio.create_task(pump_elevenlabs_to_twilio())

            elif event_type == "media" and el_ws is not None:
                payload = (event.get("media") or {}).get("payload")
                if payload:
                    await el_ws.send_str(json.dumps({"user_audio_chunk": payload}))

            elif event_type == "mark":
                name = (event.get("mark") or {}).get("name")
                if (
                    name and name == disclosure_mark_pending
                    and not disclosure_mark_invalidated and conversation_id
                ):
                    brain.mark_disclosure_heard(conversation_id)
                    disclosure_mark_pending = None

            elif event_type == "stop":
                break

    except Exception as exc:  # noqa: BLE001
        logger.error("Media bridge failed: %s", type(exc).__name__)
    finally:
        if conversation_id and disclosure_mark_pending:
            brain.mark_disclosure_interrupted(conversation_id)
        if pump_task:
            pump_task.cancel()
            try:
                await pump_task
            except asyncio.CancelledError:
                pass
        if el_ws is not None and not el_ws.closed:
            await el_ws.close()
        if el_session is not None and not el_session.closed:
            await el_session.close()

    return twilio_ws


async def make_app() -> web.Application:
    global client, speech_engine, brain
    missing = _configuration_error()
    if missing:
        raise RuntimeError("Missing Ida voice bridge configuration: " + missing)

    client = AsyncElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
    speech_engine = await client.speech_engine.get(SPEECH_ENGINE_ID)
    brain = from_environment()

    app = web.Application()
    app.router.add_post("/incoming-call", incoming_call)
    app.router.add_get("/media-stream", media_stream)
    app.router.add_get("/ws", speech_engine_brain)
    return app


if __name__ == "__main__":
    if _configuration_error():
        raise RuntimeError("Missing Ida voice bridge configuration: " + str(_configuration_error()))
    web.run_app(make_app(), port=int(os.environ.get("IDA_BRIDGE_PORT", "3003")))

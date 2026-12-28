"""Run Ida's gated ElevenLabs Speech Engine brain WebSocket server.

This service receives transcripts from ElevenLabs, generates candidate text,
and routes every candidate through IdaSpeechOutputGate before TTS. The Twilio
media bridge is a separate service and must be the only audio route to the call.
"""
from __future__ import annotations

import asyncio
import logging
import os

from elevenlabs import AsyncElevenLabs

from src.ida_speech_engine_brain import from_environment

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger("nhid.ida.speech_engine")


async def main() -> None:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    engine_id = os.environ.get("SPEECH_ENGINE_ID", "").strip()
    if not api_key or not engine_id:
        raise RuntimeError("ELEVENLABS_API_KEY and SPEECH_ENGINE_ID are required")

    client = AsyncElevenLabs(api_key=api_key)
    engine = await client.speech_engine.get(engine_id)
    brain = from_environment()

    async def on_error(error, session):
        # Avoid logging transcript content or provider payloads.
        logger.error("Speech Engine session error: %s", type(error).__name__)
        brain.on_close(session)

    async def on_disconnect(session):
        logger.warning("Speech Engine session disconnected")
        brain.on_close(session)

    port = int(os.environ.get("IDA_BRAIN_PORT", "3001"))
    path = os.environ.get("IDA_BRAIN_PATH", "/ws")
    logger.info("Starting Ida Speech Engine brain on port %s path %s", port, path)
    await engine.serve(
        port=port,
        path=path,
        debug=False,
        on_init=brain.on_init,
        on_transcript=brain.on_transcript,
        on_close=brain.on_close,
        on_disconnect=on_disconnect,
        on_error=on_error,
    )


if __name__ == "__main__":
    asyncio.run(main())

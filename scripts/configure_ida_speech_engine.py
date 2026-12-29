"""Create and configure the ElevenLabs Speech Engine used by Ida's Twilio bridge.

Required environment:
  ELEVENLABS_API_KEY
  IDA_BRAIN_WS_URL       e.g. wss://voice.example.org/ws
  SPEECH_ENGINE_SHARED_SECRET
"""
from __future__ import annotations

import asyncio
import os

from elevenlabs import AsyncElevenLabs, ConversationConfigInput, SpeechEngineConfig


async def main() -> None:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    ws_url = os.environ.get("IDA_BRAIN_WS_URL", "").strip()
    shared_secret = os.environ.get("SPEECH_ENGINE_SHARED_SECRET", "").strip()
    if not all((api_key, ws_url, shared_secret)):
        raise RuntimeError(
            "ELEVENLABS_API_KEY, IDA_BRAIN_WS_URL, and "
            "SPEECH_ENGINE_SHARED_SECRET are required"
        )

    client = AsyncElevenLabs(api_key=api_key)
    engine = await client.speech_engine.create(
        name="NHID Clinical Ida",
        speech_engine=SpeechEngineConfig(ws_url=ws_url),
    )
    tts = {
        "model_id": os.environ.get("IDA_TTS_MODEL_ID", "eleven_flash_v2"),
        "agent_output_audio_format": "ulaw_8000",
    }
    voice_id = os.environ.get("IDA_TTS_VOICE_ID", "").strip()
    if voice_id:
        tts["voice_id"] = voice_id

    await client.speech_engine.update(
        speech_engine_id=engine.engine_id,
        asr={"user_input_audio_format": "ulaw_8000"},
        tts=tts,
        speech_engine={
            "request_headers": {"x-api-key": shared_secret},
        },
        conversation=ConversationConfigInput(
            client_events=[
                "audio",
                "interruption",
                "agent_response",
                "user_transcript",
                "conversation_initiation_metadata",
                "ping",
                "agent_response_complete",
            ],
        ),
        overrides={"first_message": False},
    )
    print(engine.engine_id)


if __name__ == "__main__":
    asyncio.run(main())

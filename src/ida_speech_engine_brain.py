"""ElevenLabs Speech Engine brain callbacks for Ida.

Twilio plays the fixed, non-PHI AI disclosure with TwiML <Say> before opening
the bidirectional media stream. The Speech Engine session is therefore created
only after that disclosure step has completed. Every subsequent model response
is gated and released before ElevenLabs TTS.
"""
from __future__ import annotations

import inspect
import logging
import os
import time
from pathlib import Path
from typing import Any, Callable, Iterable

from src.ida_speech_output_gate import IdaSpeechOutputGate

logger = logging.getLogger(__name__)
ReplyGenerator = Callable[[Iterable[Any]], Any]


class IdaSpeechEngineBrain:
    """Stateful callbacks to attach to an ElevenLabs Speech Engine session."""

    def __init__(
        self,
        *,
        output_gate: IdaSpeechOutputGate,
        generate_reply: ReplyGenerator,
    ) -> None:
        self.output_gate = output_gate
        self.generate_reply = generate_reply
        self._turns: dict[str, int] = {}
        self._disclosure_heard: set[str] = set()
        self._authorized_audio: dict[str, float] = {}

    async def on_init(self, conversation_id: str, session: Any) -> None:
        """Mark disclosure complete because Twilio played it before stream setup."""
        conversation_id = str(conversation_id)
        self._turns[conversation_id] = 0
        self._disclosure_heard.add(conversation_id)

    def mark_audio_authorized(self, session_id: str, turn_id: str) -> None:
        """Permit audio only for a just-released response; bridge clears on completion."""
        self._authorized_audio[str(session_id)] = time.monotonic() + 30.0

    def clear_authorized_audio(self, session_id: str, turn_id: str | None = None) -> None:
        self._authorized_audio.pop(str(session_id), None)

    def audio_is_authorized(self, session_id: str | None) -> bool:
        if not session_id:
            return False
        expiry = self._authorized_audio.get(str(session_id))
        if expiry is None:
            return False
        if expiry <= time.monotonic():
            self._authorized_audio.pop(str(session_id), None)
            return False
        return True

    async def on_transcript(self, transcript: Iterable[Any], session: Any) -> None:
        """Generate a complete candidate response, then gate it before TTS."""
        conversation_id = str(getattr(session, "conversation_id", "") or "")
        if not conversation_id:
            logger.error("Speech Engine session has no conversation_id; fail closed")
            return
        # The brain WS is opened only after Twilio's pre-stream disclosure.
        # Never infer disclosure from the model transcript or a prompt.
        if conversation_id not in self._disclosure_heard:
            return

        # A new caller turn ends the previous audio authorization window.
        self.clear_authorized_audio(conversation_id)
        messages = list(transcript or [])
        heard = ""
        for message in reversed(messages):
            role = getattr(message, "role", None)
            content = getattr(message, "content", None)
            if role == "user" and isinstance(content, str):
                heard = content
                break
        if not heard:
            logger.warning("No user transcript for conversation %s; no response generated",
                           conversation_id)
            return

        candidate = self.generate_reply(messages)
        if inspect.isawaitable(candidate):
            candidate = await candidate
        if not isinstance(candidate, str) or not candidate.strip():
            logger.warning("LLM returned no usable text for conversation %s",
                           conversation_id)
            return

        turn_id = str(self._turns.get(conversation_id, 0) + 1)
        result = await self.output_gate.speak(
            session=session,
            session_id=conversation_id,
            turn_id=turn_id,
            utterance=candidate,
            heard=heard,
            disclosed=True,
            on_authorized=self.mark_audio_authorized,
            on_failed=self.clear_authorized_audio,
        )
        if result.spoken:
            self._turns[conversation_id] = int(turn_id)
        else:
            logger.warning("Ida response blocked for conversation %s turn %s: %s",
                           conversation_id, turn_id, result.reason)

    def on_close(self, session: Any) -> None:
        conversation_id = str(getattr(session, "conversation_id", "") or "")
        self._turns.pop(conversation_id, None)
        self._disclosure_heard.discard(conversation_id)
        self.clear_authorized_audio(conversation_id)


def openai_reply_generator() -> ReplyGenerator:
    """Create an OpenAI-backed reply generator using the tool-free Ida prompt."""
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    prompt_path = Path(__file__).resolve().parent.parent / "agents" / "ida_speech_engine_prompt.md"
    instructions = prompt_path.read_text(encoding="utf-8")
    model = os.environ.get("IDA_LLM_MODEL", "gpt-4.1-mini")

    async def generate(transcript: Iterable[Any]) -> str:
        messages = []
        for message in transcript:
            role = getattr(message, "role", None)
            content = getattr(message, "content", None)
            if role not in ("user", "agent", "assistant") or not isinstance(content, str):
                continue
            messages.append({
                "role": "assistant" if role in ("agent", "assistant") else "user",
                "content": content,
            })
        response = await client.responses.create(
            model=model,
            instructions=instructions,
            input=messages,
            max_output_tokens=160,
            store=False,
        )
        return response.output_text or ""

    return generate


def from_environment() -> IdaSpeechEngineBrain:
    """Build Ida's server-side brain from deployment secrets."""
    from functions.handler import ida_gate, ida_release

    output_gate = IdaSpeechOutputGate(gate=ida_gate, release=ida_release)
    return IdaSpeechEngineBrain(
        output_gate=output_gate,
        generate_reply=openai_reply_generator(),
    )

"""ElevenLabs Speech Engine brain callbacks for Ida.

The Speech Engine server owns LLM text. It sends text to ElevenLabs only after
IdaSpeechOutputGate has checked and consumed the exact one-use NHID release.
Disclosure is considered established only after the Twilio media bridge reports
that the disclosure audio was actually played (mark acknowledgement).
"""
from __future__ import annotations

import inspect
import logging
import os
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
        first_message: str,
    ) -> None:
        if not first_message:
            raise ValueError("Ida first_message is required")
        self.output_gate = output_gate
        self.generate_reply = generate_reply
        self.first_message = first_message
        self._turns: dict[str, int] = {}
        self._disclosure_pending: set[str] = set()
        self._disclosure_heard: set[str] = set()

    async def on_init(self, conversation_id: str, session: Any) -> None:
        """Send the fixed disclosure through the same gate as every other line."""
        conversation_id = str(conversation_id)
        turn_index = self._turns.get(conversation_id, -1) + 1
        self._turns[conversation_id] = turn_index
        result = await self.output_gate.speak(
            session=session,
            session_id=conversation_id,
            turn_id=str(turn_index),
            utterance=self.first_message,
            heard="",
            disclosed=False,
        )
        if result.spoken:
            self._disclosure_pending.add(conversation_id)
        else:
            logger.warning("Ida disclosure blocked for conversation %s: %s",
                           conversation_id, result.reason)

    def mark_disclosure_heard(self, conversation_id: str) -> None:
        """Called only after Twilio confirms the disclosure audio was played."""
        conversation_id = str(conversation_id)
        if conversation_id in self._disclosure_pending:
            self._disclosure_pending.discard(conversation_id)
            self._disclosure_heard.add(conversation_id)

    def mark_disclosure_interrupted(self, conversation_id: str) -> None:
        """Clear disclosure credit after a barge-in or interrupted audio stream."""
        conversation_id = str(conversation_id)
        self._disclosure_pending.discard(conversation_id)
        self._disclosure_heard.discard(conversation_id)

    async def on_transcript(self, transcript: Iterable[Any], session: Any) -> None:
        """Generate a complete candidate response, then gate it before TTS."""
        conversation_id = str(getattr(session, "conversation_id", "") or "")
        if not conversation_id:
            logger.error("Speech Engine session has no conversation_id; fail closed")
            return

        # Do not answer any request until the disclosure's playback is confirmed.
        # A transcript arriving while disclosure is pending may be a barge-in.
        if conversation_id not in self._disclosure_heard:
            if conversation_id not in self._disclosure_pending:
                await self.on_init(conversation_id, session)
            return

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

        turn_id = str(self._turns.get(conversation_id, -1) + 1)
        result = await self.output_gate.speak(
            session=session,
            session_id=conversation_id,
            turn_id=turn_id,
            utterance=candidate,
            heard=heard,
            disclosed=True,
        )
        if result.spoken:
            self._turns[conversation_id] = int(turn_id)
        else:
            logger.warning("Ida response blocked for conversation %s turn %s: %s",
                           conversation_id, turn_id, result.reason)

    def on_close(self, session: Any) -> None:
        conversation_id = str(getattr(session, "conversation_id", "") or "")
        self._turns.pop(conversation_id, None)
        self._disclosure_pending.discard(conversation_id)
        self._disclosure_heard.discard(conversation_id)



def openai_reply_generator() -> ReplyGenerator:
    """Create a lazy OpenAI-backed reply generator using the tool-free Ida prompt."""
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
            if role not in ("user", "agent") or not isinstance(content, str):
                continue
            messages.append({
                "role": "assistant" if role == "agent" else "user",
                "content": content,
            })
        response = await client.responses.create(
            model=model,
            instructions=instructions,
            input=messages,
        )
        return response.output_text or ""

    return generate


def from_environment() -> IdaSpeechEngineBrain:
    """Build Ida's server-side brain from deployment secrets and repo prompts."""
    from functions.handler import ida_gate, ida_release
    from src.ida_speech_output_gate import IdaSpeechOutputGate
    from src.reference_agent import load_definition

    definition = load_definition("ida")
    output_gate = IdaSpeechOutputGate(gate=ida_gate, release=ida_release)
    return IdaSpeechEngineBrain(
        output_gate=output_gate,
        generate_reply=openai_reply_generator(),
        first_message=definition.first_message,
    )

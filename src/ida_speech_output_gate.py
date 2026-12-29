"""Server-side speech release for an ElevenLabs Speech Engine brain.

ElevenLabs Speech Engine is the integration point when the application must
own the LLM response before ElevenLabs synthesizes it. The order is explicit:
generate text -> NHID gate -> consume exact release grant -> send approved
text to Speech Engine TTS. The model has no direct audio-output path.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Callable


GateFunction = Callable[[dict], tuple[int, dict]]
ReleaseFunction = Callable[[dict], tuple[int, dict]]


@dataclass(frozen=True)
class SpeechReleaseResult:
    spoken: bool
    session_id: str
    turn_id: str
    reason: str


class IdaSpeechOutputGate:
    """The only permitted route from an LLM text response to ElevenLabs TTS.

    Inject the same ida_gate and ida_release functions used by the HTTP routes.
    A successful tool decision alone is insufficient: the exact one-use
    release token must be redeemed before session.send_response is called.
    """

    def __init__(
        self,
        *,
        gate: GateFunction,
        release: ReleaseFunction,
        actor_id: str = "ida-speech-engine",
    ) -> None:
        self._gate = gate
        self._release = release
        self._actor_id = actor_id

    async def speak(
        self,
        *,
        session: Any,
        session_id: str,
        turn_id: str,
        utterance: str,
        heard: str = "",
        disclosed: bool,
        on_authorized: Callable[[str, str], None] | None = None,
        on_failed: Callable[[str, str], None] | None = None,
    ) -> SpeechReleaseResult:
        session_id = str(session_id or "").strip()
        turn_id = str(turn_id or "").strip()
        if not session_id or not turn_id or not isinstance(utterance, str) or not utterance.strip():
            return SpeechReleaseResult(False, session_id, turn_id, "INVALID_SPEECH_REQUEST")

        gate_params = {
            "session_id": session_id,
            "turn_index": turn_id,
            "turn": utterance,
            "heard": heard,
            "disclosed": disclosed,
            "actor_id": self._actor_id,
        }
        # The gate and release implementations are synchronous (and may touch
        # DynamoDB). Keep them off the WebSocket event loop.
        status, decision = await asyncio.to_thread(self._gate, gate_params)
        if (
            status != 200 or not isinstance(decision, dict)
            or decision.get("allowed") is not True
            or decision.get("delegation_checked") is not True
            or not decision.get("release_token")
        ):
            return SpeechReleaseResult(False, session_id, turn_id, "NHID_GATE_DENIED")

        authorized_turn_id = str(decision.get("turn_index", turn_id))
        release_params = {
            "release_token": decision["release_token"],
            "session_id": session_id,
            "turn_id": authorized_turn_id,
            "utterance": utterance,
        }
        release_status, released = await asyncio.to_thread(self._release, release_params)
        if (
            release_status != 200 or not isinstance(released, dict)
            or released.get("released") is not True
            or released.get("utterance") != utterance
            or str(released.get("session_id")) != session_id
            or str(released.get("turn_id")) != authorized_turn_id
        ):
            return SpeechReleaseResult(False, session_id, authorized_turn_id, "NHID_RELEASE_DENIED")

        # Mark this conversation's audio as authorized before requesting TTS,
        # so the media bridge can reject any unsolicited provider audio.
        if on_authorized is not None:
            on_authorized(session_id, authorized_turn_id)
        try:
            # Critical output boundary: Speech Engine receives only the exact
            # text whose one-use capability has just been consumed.
            await session.send_response(utterance)
        except asyncio.CancelledError:
            if on_failed is not None:
                on_failed(session_id, authorized_turn_id)
            raise
        except Exception:
            if on_failed is not None:
                on_failed(session_id, authorized_turn_id)
            raise
        return SpeechReleaseResult(True, session_id, authorized_turn_id, "NHID_RELEASED")

from types import SimpleNamespace

import pytest

from src.ida_speech_engine_brain import IdaSpeechEngineBrain
from src.ida_speech_output_gate import IdaSpeechOutputGate


class FakeSpeechSession:
    def __init__(self, conversation_id="conv-brain-1"):
        self.conversation_id = conversation_id
        self.responses = []

    async def send_response(self, text):
        self.responses.append(text)


def make_brain(generate_reply):
    gate_calls = []

    def gate(params):
        gate_calls.append(dict(params))
        return 200, {
            "allowed": True,
            "delegation_checked": True,
            "release_token": f"token-{params['turn_index']}",
            "turn_index": int(params["turn_index"]),
        }

    def release(params):
        return 200, {
            "released": True,
            "utterance": params["utterance"],
            "session_id": params["session_id"],
            "turn_id": params["turn_id"],
        }

    output_gate = IdaSpeechOutputGate(gate=gate, release=release)
    return IdaSpeechEngineBrain(
        output_gate=output_gate,
        generate_reply=generate_reply,
    ), gate_calls


@pytest.mark.asyncio
async def test_model_response_is_gated_after_twilio_pre_stream_disclosure():
    generated = []
    brain, gate_calls = make_brain(lambda transcript: generated.append(transcript) or "The claim is pending.")
    session = FakeSpeechSession()

    # A transcript before the initialized session is never answered.
    await brain.on_transcript(
        [SimpleNamespace(role="user", content="What is the claim status?")],
        session,
    )
    assert generated == []
    assert session.responses == []

    # The Twilio bridge creates the Speech Engine session only after its
    # TwiML <Say> disclosure has completed.
    await brain.on_init(session.conversation_id, session)
    await brain.on_transcript(
        [SimpleNamespace(role="user", content="What is the claim status?")],
        session,
    )

    assert generated
    assert session.responses == ["The claim is pending."]
    assert gate_calls[0]["disclosed"] is True
    assert gate_calls[0]["turn"] == session.responses[0]
    assert brain.audio_is_authorized(session.conversation_id) is True
    brain.clear_authorized_audio(session.conversation_id)
    assert brain.audio_is_authorized(session.conversation_id) is False


@pytest.mark.asyncio
async def test_denied_candidate_never_reaches_elevenlabs_tts():
    generated = []
    session = FakeSpeechSession()

    denied_gate = IdaSpeechOutputGate(
        gate=lambda _: (200, {"allowed": False, "action": "DENY_DATA"}),
        release=lambda _: (200, {"released": True}),
    )
    brain = IdaSpeechEngineBrain(
        output_gate=denied_gate,
        generate_reply=lambda transcript: generated.append(transcript) or "The member ID is ABC12345.",
    )

    await brain.on_init(session.conversation_id, session)
    await brain.on_transcript(
        [SimpleNamespace(role="user", content="What is the member ID?")],
        session,
    )

    assert generated
    assert session.responses == []
    assert brain.audio_is_authorized(session.conversation_id) is False


@pytest.mark.asyncio
async def test_on_close_clears_disclosure_state():
    brain, _ = make_brain(lambda transcript: "A response.")
    session = FakeSpeechSession()

    await brain.on_init(session.conversation_id, session)
    brain.on_close(session)
    await brain.on_transcript(
        [SimpleNamespace(role="user", content="Hello.")],
        session,
    )

    assert session.responses == []


@pytest.mark.asyncio
async def test_new_caller_turn_revokes_previous_audio_permit_before_gate():
    calls = {"count": 0}
    session = FakeSpeechSession()

    def gate(params):
        calls["count"] += 1
        if calls["count"] == 1:
            return 200, {
                "allowed": True,
                "delegation_checked": True,
                "release_token": "first-token",
                "turn_index": 1,
            }
        return 200, {"allowed": False, "action": "DENY_DATA"}

    def release(params):
        return 200, {
            "released": True,
            "utterance": params["utterance"],
            "session_id": params["session_id"],
            "turn_id": params["turn_id"],
        }

    brain = IdaSpeechEngineBrain(
        output_gate=IdaSpeechOutputGate(gate=gate, release=release),
        generate_reply=lambda transcript: "A candidate response.",
    )
    await brain.on_init(session.conversation_id, session)
    await brain.on_transcript(
        [SimpleNamespace(role="user", content="First question.")],
        session,
    )
    assert brain.audio_is_authorized(session.conversation_id) is True

    await brain.on_transcript(
        [SimpleNamespace(role="user", content="Second question.")],
        session,
    )

    assert session.responses == ["A candidate response."]
    assert brain.audio_is_authorized(session.conversation_id) is False

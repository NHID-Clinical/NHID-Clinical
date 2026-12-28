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
    brain = IdaSpeechEngineBrain(
        output_gate=output_gate,
        generate_reply=generate_reply,
        first_message="Hi, this is Ida, an automated AI assistant.",
    )
    return brain, gate_calls


@pytest.mark.asyncio
async def test_disclosure_is_gated_and_waits_for_media_playback_ack():
    generated = []
    brain, gate_calls = make_brain(lambda transcript: generated.append(transcript) or "The claim is pending.")
    session = FakeSpeechSession()

    await brain.on_init(session.conversation_id, session)
    assert session.responses == ["Hi, this is Ida, an automated AI assistant."]
    assert gate_calls[0]["disclosed"] is False

    await brain.on_transcript([SimpleNamespace(role="user", content="What is the claim status?")], session)
    assert generated == []
    assert len(session.responses) == 1

    brain.mark_disclosure_heard(session.conversation_id)
    await brain.on_transcript([SimpleNamespace(role="user", content="What is the claim status?")], session)

    assert generated
    assert session.responses[-1] == "The claim is pending."
    assert gate_calls[-1]["disclosed"] is True


@pytest.mark.asyncio
async def test_interrupted_disclosure_is_repeated_before_answering():
    generated = []
    brain, gate_calls = make_brain(lambda transcript: generated.append(transcript) or "A response.")
    session = FakeSpeechSession()

    await brain.on_init(session.conversation_id, session)
    brain.mark_disclosure_interrupted(session.conversation_id)
    await brain.on_transcript([SimpleNamespace(role="user", content="My member ID is ABC12345.")], session)

    assert session.responses == [
        "Hi, this is Ida, an automated AI assistant.",
        "Hi, this is Ida, an automated AI assistant.",
    ]
    assert generated == []
    assert [call["disclosed"] for call in gate_calls] == [False, False]


@pytest.mark.asyncio
async def test_model_text_is_not_sent_when_disclosure_has_not_been_confirmed():
    generated = []
    brain, _ = make_brain(lambda transcript: generated.append(transcript) or "A response.")
    session = FakeSpeechSession()

    await brain.on_transcript([SimpleNamespace(role="user", content="Hello.")], session)

    assert session.responses == ["Hi, this is Ida, an automated AI assistant."]
    assert generated == []

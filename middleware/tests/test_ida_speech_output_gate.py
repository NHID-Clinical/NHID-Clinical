import pytest

from src.ida_speech_output_gate import IdaSpeechOutputGate


class FakeSpeechSession:
    def __init__(self):
        self.responses = []

    async def send_response(self, text):
        self.responses.append(text)


def allowed_gate(params):
    return 200, {
        "allowed": True,
        "delegation_checked": True,
        "release_token": "one-use-token",
        "session_id": params["session_id"],
        "turn_index": int(params["turn_index"]),
    }


def released(request):
    return 200, {
        "released": True,
        "utterance": request["utterance"],
        "session_id": request["session_id"],
        "turn_id": request["turn_id"],
    }


@pytest.mark.asyncio
async def test_only_redeemed_exact_utterance_reaches_speech_engine():
    session = FakeSpeechSession()
    seen_gate = []
    seen_release = []

    def gate(params):
        seen_gate.append(params)
        return allowed_gate(params)

    def release(params):
        seen_release.append(params)
        return released(params)

    output = IdaSpeechOutputGate(gate=gate, release=release)
    result = await output.speak(
        session=session,
        session_id="conv-123",
        turn_id="4",
        utterance="The claim was received on December 12.",
        heard="Can you check the claim?",
        disclosed=True,
    )

    assert result.spoken is True
    assert result.reason == "NHID_RELEASED"
    assert session.responses == ["The claim was received on December 12."]
    assert seen_gate[0]["turn"] == session.responses[0]
    assert seen_gate[0]["disclosed"] is True
    assert seen_release[0]["release_token"] == "one-use-token"
    assert seen_release[0]["turn_id"] == "4"


@pytest.mark.asyncio
async def test_gate_deny_never_calls_release_or_speech_engine():
    session = FakeSpeechSession()
    release_calls = []
    output = IdaSpeechOutputGate(
        gate=lambda _: (200, {"allowed": False, "action": "DENY_DATA"}),
        release=lambda params: release_calls.append(params) or released(params),
    )

    result = await output.speak(
        session=session, session_id="conv-123", turn_id="5",
        utterance="The member ID is RVD-204-7731.", disclosed=True,
    )

    assert result.spoken is False
    assert result.reason == "NHID_GATE_DENIED"
    assert release_calls == []
    assert session.responses == []


@pytest.mark.asyncio
async def test_missing_delegation_check_fails_closed():
    session = FakeSpeechSession()
    output = IdaSpeechOutputGate(
        gate=lambda _: (200, {"allowed": True, "release_token": "token"}),
        release=released,
    )

    result = await output.speak(
        session=session, session_id="conv-123", turn_id="6",
        utterance="A safe sentence.", disclosed=True,
    )

    assert result.spoken is False
    assert session.responses == []


@pytest.mark.asyncio
async def test_release_text_mutation_never_reaches_speech_engine():
    session = FakeSpeechSession()
    output = IdaSpeechOutputGate(
        gate=allowed_gate,
        release=lambda request: (
            200,
            {**released(request)[1], "utterance": "A different sentence."},
        ),
    )

    result = await output.speak(
        session=session, session_id="conv-123", turn_id="7",
        utterance="The exact approved sentence.", disclosed=True,
    )

    assert result.spoken is False
    assert result.reason == "NHID_RELEASE_DENIED"
    assert session.responses == []


@pytest.mark.asyncio
async def test_release_wrong_call_or_turn_never_reaches_speech_engine():
    session = FakeSpeechSession()
    output = IdaSpeechOutputGate(
        gate=allowed_gate,
        release=lambda request: (
            200,
            {**released(request)[1], "session_id": "other-call"},
        ),
    )

    result = await output.speak(
        session=session, session_id="conv-123", turn_id="8",
        utterance="The exact approved sentence.", disclosed=True,
    )

    assert result.spoken is False
    assert session.responses == []


@pytest.mark.asyncio
async def test_gate_error_fails_closed():
    session = FakeSpeechSession()
    output = IdaSpeechOutputGate(
        gate=lambda _: (503, {"error": "unavailable"}),
        release=released,
    )

    result = await output.speak(
        session=session, session_id="conv-123", turn_id="9",
        utterance="A sentence.", disclosed=True,
    )

    assert result.spoken is False
    assert session.responses == []


@pytest.mark.asyncio
async def test_audio_permit_is_issued_only_after_exact_release():
    session = FakeSpeechSession()
    events = []
    output = IdaSpeechOutputGate(
        gate=allowed_gate,
        release=released,
    )

    result = await output.speak(
        session=session,
        session_id="conv-audio",
        turn_id="10",
        utterance="Only this approved sentence.",
        disclosed=True,
        on_authorized=lambda sid, tid: events.append(("authorized", sid, tid)),
        on_failed=lambda sid, tid: events.append(("failed", sid, tid)),
    )

    assert result.spoken is True
    assert events == [("authorized", "conv-audio", "10")]
    assert session.responses == ["Only this approved sentence."]


@pytest.mark.asyncio
async def test_audio_permit_is_not_issued_when_release_is_denied():
    session = FakeSpeechSession()
    events = []
    output = IdaSpeechOutputGate(
        gate=allowed_gate,
        release=lambda _: (503, {"error": "unavailable"}),
    )

    result = await output.speak(
        session=session,
        session_id="conv-audio",
        turn_id="11",
        utterance="This must not be spoken.",
        disclosed=True,
        on_authorized=lambda sid, tid: events.append(("authorized", sid, tid)),
        on_failed=lambda sid, tid: events.append(("failed", sid, tid)),
    )

    assert result.spoken is False
    assert events == []
    assert session.responses == []

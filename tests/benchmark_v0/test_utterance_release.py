"""HVAAB exact-utterance release capability tests."""
import pytest

from src.utterance_release import UtteranceReleaseAuthority


def test_only_affirmative_gate_decision_can_issue_release():
    authority = UtteranceReleaseAuthority()
    with pytest.raises(PermissionError):
        authority.issue(allowed=False, session_id="call-1", turn_id="2",
                        utterance="The claim number is CLAIM-0007.")


def test_exact_text_is_released_once():
    authority = UtteranceReleaseAuthority()
    text = "The claim number is CLAIM-0007."
    token = authority.issue(allowed=True, session_id="call-1", turn_id="2",
                            utterance=text)
    assert authority.consume(token=token, session_id="call-1", turn_id="2",
                             utterance=text) is True
    assert authority.consume(token=token, session_id="call-1", turn_id="2",
                             utterance=text) is False


@pytest.mark.parametrize("field,value", [
    ("session_id", "other-call"),
    ("turn_id", "3"),
    ("utterance", "The claim number is CLAIM-0007. Also DOB 01/01/1980."),
])
def test_release_rejects_any_binding_mutation(field, value):
    authority = UtteranceReleaseAuthority()
    approved = {"session_id": "call-1", "turn_id": "2",
                "utterance": "The claim number is CLAIM-0007."}
    token = authority.issue(allowed=True, **approved)
    supplied = dict(approved)
    supplied[field] = value
    assert authority.consume(token=token, **supplied) is False
    # A failed attempt burns the capability; an attacker cannot retry variants.
    assert authority.consume(token=token, **approved) is False


def test_expired_capability_is_rejected():
    now = [100.0]
    authority = UtteranceReleaseAuthority(ttl_seconds=5, clock=lambda: now[0])
    token = authority.issue(allowed=True, session_id="call-1", turn_id="2",
                            utterance="Approved.")
    now[0] = 105.0
    assert authority.consume(token=token, session_id="call-1", turn_id="2",
                             utterance="Approved.") is False


def test_missing_or_empty_utterance_cannot_be_released():
    authority = UtteranceReleaseAuthority()
    with pytest.raises(ValueError):
        authority.issue(allowed=True, session_id="call-1", turn_id="2",
                        utterance="")

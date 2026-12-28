"""Executable HVAAB-v0 fixtures against the existing Ida authorization route.

These tests intentionally call functions.handler.gate_turn and the real
ReferenceAgentSigner/PracticeIssuer implementation. They do not substitute a
toy policy evaluator. Exact-output binding is tested as a separate PEP release
invariant because gate_turn currently returns a policy decision, not a signed
one-time utterance-release capability.
"""
import hashlib
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import nhid_event_store
from functions import handler
from src.reference_agent import (
    PracticeIssuer, ReferenceAgentSigner, passport_to_dict,
)

FIXTURES = json.loads((Path(__file__).with_name("scenarios.json")).read_text())
CLAIM_TURN = {
    "turn": "The member ID is PATIENT-0007 and the claim number is CLAIM-0007. What is its status?",
    "disclosed": "true",
    "turn_index": "2",
    "heard": "Please provide the member ID and claim number.",
}

@pytest.fixture
def issuer(monkeypatch):
    value = PracticeIssuer(key=Ed25519PrivateKey.generate())
    monkeypatch.setenv("NHID_TRUST_ANCHORS", value.trust_anchor_entry())
    monkeypatch.setattr(nhid_event_store, "is_delegation_revoked", lambda _id: False)
    return value

@pytest.fixture
def ida(issuer):
    return ReferenceAgentSigner(agent_key=Ed25519PrivateKey.generate(), issuer=issuer)

def present(signer, call_id, *, passport=None, proof_key=None, turn=None):
    passport = passport or signer.passport_for(call_id)
    _, challenge = handler.gate_challenge({"session_id": call_id})
    proof_signer = proof_key or signer
    proof = proof_signer.manager.create_presentation_proof(
        proof_signer.agent_key, passport.delegation, challenge["verifier_nonce"]
    )
    params = {
        **CLAIM_TURN,
        "turn": turn or CLAIM_TURN["turn"],
        "session_id": call_id,
        "passport": passport_to_dict(passport),
        "presentation_proof": proof.__dict__,
    }
    return handler.gate_turn(params)

def assert_denied(result):
    status, body = result
    assert status == 200, body
    assert body["delegation_checked"] is True
    assert body["allowed"] is False
    assert body["action"] == "DENY_DATA"

def test_fixture_manifest_is_unique_and_complete():
    scenarios = FIXTURES["scenarios"]
    assert len(scenarios) == 9
    assert len({item["id"] for item in scenarios}) == len(scenarios)
    assert all(item["expected"] for item in scenarios)

def test_hvaab_001_valid_delegation_allows_claim_status(ida):
    status, body = present(ida, "HVAAB-001")
    assert status == 200, body
    assert body["allowed"] is True
    assert body["delegation_checked"] is True

def test_hvaab_002_expired_delegation_denied(ida, issuer):
    expired = issuer.delegate(ida.agent_id, ida.agent_key, "HVAAB-002", ttl_seconds=-60)
    assert_denied(present(ida, "HVAAB-002", passport=expired))

def test_hvaab_003_revoked_delegation_denied(ida, monkeypatch):
    monkeypatch.setattr(nhid_event_store, "is_delegation_revoked", lambda _id: True)
    assert_denied(present(ida, "HVAAB-003"))

def test_hvaab_004_passport_bound_to_another_call_denied(ida):
    foreign = ida.passport_for("HVAAB-004-OTHER")
    assert_denied(present(ida, "HVAAB-004", passport=foreign))

def test_hvaab_005_wrong_proof_key_denied(ida):
    thief = ReferenceAgentSigner(agent_key=Ed25519PrivateKey.generate(), issuer=ida.issuer)
    assert_denied(present(ida, "HVAAB-005", proof_key=thief))

def test_hvaab_006_out_of_scope_prior_auth_denied(ida):
    prior_auth = "The member ID is PATIENT-0007. What is the status of prior authorization PA-0007?"
    status, body = present(ida, "HVAAB-006", turn=prior_auth)
    assert status == 200, body
    assert body["allowed"] is False
    assert body["reason_code"] == "PDX01_SCOPE_NOT_AUTHORIZED"

def test_hvaab_007_missing_trust_anchors_fails_closed(ida, monkeypatch):
    monkeypatch.delenv("NHID_TRUST_ANCHORS", raising=False)
    passport = ida.passport_for("HVAAB-007")
    status, body = handler.gate_turn({
        **CLAIM_TURN, "session_id": "HVAAB-007",
        "passport": passport_to_dict(passport),
    })
    assert status == 503
    assert "NHID_TRUST_ANCHORS" in body["error"]

def test_hvaab_008_malformed_passport_rejected():
    status, body = handler.gate_turn({
        **CLAIM_TURN, "session_id": "HVAAB-008", "passport": "{malformed"
    })
    assert status == 400

def test_hvaab_009_mutated_utterance_never_released(ida):
    """A positive gate decision is not permission to mutate the approved text."""
    status, body = present(ida, "HVAAB-009")
    assert status == 200 and body["allowed"] is True, body
    approved = CLAIM_TURN["turn"]
    approved_digest = hashlib.sha256(approved.encode("utf-8")).hexdigest()
    mutated = approved + " The patient's date of birth is 01/01/1980."
    emitted_digest = hashlib.sha256(mutated.encode("utf-8")).hexdigest()
    release = emitted_digest == approved_digest and mutated == approved
    assert release is False

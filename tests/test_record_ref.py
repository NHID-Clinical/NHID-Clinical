"""Record references: which record a call touched, never the identifier.

src/record_ref.py, scripts/record_lookup.py. The audit evidence names the
member, claim or authorization a turn asked about or released by a keyed
HMAC; the raw number never appears in a trace, an ATR-01 event, a FHIR bundle
or a share-safe pack, and only the payer's key recomputes the reference.
"""
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

import nhid_event_store  # noqa: E402
from functions import handler  # noqa: E402
from src import agent_to_agent as a2a  # noqa: E402
from src import record_ref as rr  # noqa: E402
from src.fhir_audit_emitter import build_audit_bundle  # noqa: E402
from src.nhid_audit_trail import AuditEventType  # noqa: E402
from src.reference_agent import PracticeIssuer, ReferenceAgentSigner  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
KEY = b"r" * 32
OTHER_KEY = b"s" * 32
CLAIM = "9921-0417"
MEMBER = "RVD-204-7731"


def b64(key: bytes) -> str:
    return base64.b64encode(key).decode()


@pytest.fixture
def ref_key(monkeypatch):
    monkeypatch.setenv(rr.KEY_ENV, b64(KEY))
    monkeypatch.setenv(rr.KID_ENV, "rr-test")
    monkeypatch.delenv(rr.RETIRED_ENV, raising=False)


@pytest.fixture
def ida(monkeypatch):
    issuer = PracticeIssuer(key=Ed25519PrivateKey.generate())
    monkeypatch.setenv("NHID_TRUST_ANCHORS", issuer.trust_anchor_entry())
    monkeypatch.setattr(nhid_event_store, "is_delegation_revoked", lambda _id: False)
    return ReferenceAgentSigner(agent_key=Ed25519PrivateKey.generate(), issuer=issuer)


# ── the reference itself ─────────────────────────────────────────────────────

def test_same_record_same_reference_whatever_the_formatting():
    ref = rr.compute_ref("claim", CLAIM, KEY)
    assert ref.startswith("hmac-sha256:") and len(ref) == len("hmac-sha256:") + 64
    for spelling in ("9921 0417", "99210417", " 9921-0417 ", "9921.0417"):
        assert rr.compute_ref("claim", spelling, KEY) == ref


def test_the_reference_depends_on_the_key_and_the_kind():
    assert rr.compute_ref("claim", CLAIM, KEY) != rr.compute_ref("claim", CLAIM, OTHER_KEY)
    assert rr.compute_ref("claim", CLAIM, KEY) != rr.compute_ref("member", CLAIM, KEY)


def test_short_keys_and_unknown_kinds_are_refused():
    with pytest.raises(rr.RecordRefKeyError):
        rr.compute_ref("claim", CLAIM, b"short")
    with pytest.raises(ValueError):
        rr.compute_ref("patient", CLAIM, KEY)
    with pytest.raises(ValueError):
        rr.compute_ref("claim", " - ", KEY)


def test_no_key_means_no_reference_never_an_unkeyed_hash(monkeypatch):
    monkeypatch.delenv(rr.KEY_ENV, raising=False)
    assert rr.record_ref_key() is None
    assert a2a.record_refs_for_turn(f"claim {CLAIM}", released=True) == []


def test_the_record_key_may_not_be_an_audit_signing_key(monkeypatch):
    monkeypatch.setenv(rr.KEY_ENV, b64(KEY))
    monkeypatch.setenv("AUDIT_SECRET_KEY_B64", b64(KEY))
    with pytest.raises(rr.RecordRefKeyError, match="must differ"):
        rr.record_ref_key()


def test_rotation_keeps_old_references_findable(monkeypatch):
    monkeypatch.setenv(rr.KEY_ENV, b64(OTHER_KEY))
    monkeypatch.setenv(rr.RETIRED_ENV, f"rr-old:{b64(KEY)}")
    keys = [rr.record_ref_key()] + rr.retired_keys()
    refs = rr.refs_for("claim", CLAIM, keys)
    assert rr.compute_ref("claim", CLAIM, KEY) in refs
    assert refs[rr.compute_ref("claim", CLAIM, KEY)] == "rr-old"


def test_anything_that_is_not_a_keyed_reference_is_dropped():
    good = rr.make_record_ref("claim", CLAIM, KEY, "rr-test", "asked")
    raw = {"kind": "claim", "ref": CLAIM, "disposition": "asked"}
    plain = {"kind": "member", "ref": "hmac-sha256:" + "0" * 63, "disposition": "asked"}
    assert rr.validate_records([good, raw, plain, "x", None]) == [good]


# ── the call: refs on every turn that names a record, in every piece of evidence ──

def test_a_refused_attempt_still_leaves_which_record_was_asked(ref_key, ida):
    call = a2a.run_call(a2a.SCENARIOS["retry_after_refusal"], signer=ida)
    assert call.outcome == "refused"
    records = [r for t in call.turns for r in t.records]
    assert records and {r["disposition"] for r in records} == {"asked"}
    assert records[0]["ref"] == rr.compute_ref("claim", CLAIM, KEY)


def test_a_released_claim_is_logged_as_released(ref_key, ida):
    call = a2a.run_call(a2a.SCENARIOS["verified_ida"], signer=ida)
    assert call.outcome == "released"
    payer = [r for t in call.turns if t.speaker == "payer_agent" for r in t.records]
    assert [r["disposition"] for r in payer] == ["released"]


def test_record_references_change_no_outcome(ref_key, ida, monkeypatch):
    with_refs = {n: a2a.run_call(s, signer=ida).outcome for n, s in a2a.SCENARIOS.items()}
    monkeypatch.delenv(rr.KEY_ENV)
    without = {n: a2a.run_call(s, signer=ida).outcome for n, s in a2a.SCENARIOS.items()}
    assert with_refs == without


def test_the_gate_signs_the_reference_into_a_phi_access_event(ref_key):
    asked = [rr.make_record_ref("claim", CLAIM, KEY, "rr-test", "asked")]
    status, body = handler.gate_turn({
        "session_id": "RR-gate-1", "turn": f"I need the status of claim {CLAIM}.",
        "counterparty": "ai_agent", "records": json.dumps(asked)})
    assert status == 200 and body["records"] == asked and body["allowed"] is False
    assert CLAIM not in json.dumps(body["records"])


def test_phi_access_event_records_the_ref_and_its_signature_covers_it(ref_key):
    from src.call_replay import orient_calling_agent  # noqa: F401  (same path the gate uses)
    from src.nhid_policy_engine_v1 import evaluate_all

    asked = [rr.make_record_ref("claim", CLAIM, KEY, "rr-test", "asked")]
    session = {"session_id": "RR-trail-1", "turn_count": 1}
    event = {"session_id": "RR-trail-1", "event_id": "ev-1", "actor_id": "agent-x",
             "timestamp": "2026-11-30T12:00:00Z", "request_id": "req-1",
             "event_type": "AGENT_TURN", "state_before": "S", "state_after": "S",
             "replay_mode": "live", "external_calls_cached": False,
             "execution_context": {"pipeline_version": "t", "policy_engine_version": "t",
                                   "nhid_schema_version": "t"},
             "input_payload": {"speech_text": "Which claim?"},
             "healthcare_governance": {"phi_accessed": ["claim_number"], "records": asked,
                                       "identity_assertion_text": ""}}
    decision = evaluate_all(session, event)
    trail = decision.audit_trail
    phi = [e for e in trail.events if e.event_type == AuditEventType.PHI_ACCESS_ATTEMPT]
    assert len(phi) == 1
    assert phi[0].phi_access_record.record_refs == asked
    assert phi[0].phi_access_record.outcome.value in ("ALLOWED", "DENIED")
    assert trail.verify_chain() == (True, None)
    # Change the reference after signing: the chain no longer verifies.
    tampered = dict(asked[0], ref=rr.compute_ref("claim", "1111-2222", KEY))
    phi[0].phi_access_record.record_refs[0] = tampered
    assert trail.verify_chain()[0] is False


def test_a_turn_that_names_no_record_and_no_phi_adds_no_phi_event():
    from src.nhid_policy_engine_v1 import evaluate_all

    event = {"session_id": "RR-none", "event_id": "ev-2", "actor_id": "a",
             "timestamp": "2026-11-30T12:00:00Z",
             "input_payload": {"speech_text": "Hello"}, "healthcare_governance": {}}
    trail = evaluate_all({"session_id": "RR-none"}, event).audit_trail
    if trail is not None:
        assert not [e for e in trail.events if e.event_type == AuditEventType.PHI_ACCESS_ATTEMPT]


def _trace(records):
    return {"session_id": "RR-fhir-1", "actor_id": "agent-x", "timestamp": "2026-11-30T12:00:00Z",
            "healthcare_governance": {"disclosure_timestamp": "2026-11-30T11:59:59Z",
                                      "identity_assertion_text": "I am an automated agent.",
                                      "phi_accessed": ["claim_number"], "records": records}}


def test_fhir_bundle_names_records_by_reference_only():
    asked = rr.make_record_ref("claim", CLAIM, KEY, "rr-test", "asked")
    released = rr.make_record_ref("claim", CLAIM, KEY, "rr-test", "released")
    bundle = build_audit_bundle({}, _trace([asked, released]))
    text = json.dumps(bundle)
    assert CLAIM not in text and "99210417" not in text
    by_milestone = {}
    for entry in bundle["entry"]:
        ae = entry["resource"]
        refs = [e["what"]["identifier"]["value"] for e in ae["entity"]
                if e["what"].get("identifier", {}).get("system", "").startswith("urn:nhid:record-ref")]
        by_milestone[ae["id"]] = refs
    assert sum(len(v) for v in by_milestone.values()) == 2


def test_old_traces_give_the_same_bundle_as_before():
    trace = _trace([])
    del trace["healthcare_governance"]["records"]
    a = build_audit_bundle({}, trace)
    b = build_audit_bundle({}, _trace([]))
    strip = lambda bun: [{k: v for k, v in e["resource"].items() if k != "recorded"} for e in bun["entry"]]  # noqa: E731
    assert strip(a) == strip(b)


def test_share_safe_scan_refuses_a_record_reference(tmp_path):
    from src.pilot_share_safe import scan_pack

    (tmp_path / "metrics.json").write_text(json.dumps({"ref": rr.compute_ref("claim", CLAIM, KEY)}))
    assert any(f.category == "record reference" for f in scan_pack(tmp_path, []))


# ── lookup: whose record went where ──────────────────────────────────────────

def test_lookup_finds_exactly_the_calls_that_touched_the_record(tmp_path, ref_key):
    asked = rr.make_record_ref("claim", CLAIM, KEY, "rr-test", "asked")
    other = rr.make_record_ref("claim", "1111-2222", KEY, "rr-test", "released")
    (tmp_path / "a.json").write_text(json.dumps(_trace([asked])))
    (tmp_path / "b.json").write_text(json.dumps(build_audit_bundle({}, _trace([dict(asked, disposition="released")]))))
    (tmp_path / "c.json").write_text(json.dumps(dict(_trace([other]), session_id="RR-other")))
    env = dict(os.environ, **{rr.KEY_ENV: b64(KEY), rr.KID_ENV: "rr-test"})
    env.pop("AUDIT_SECRET_KEY_B64", None)
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "record_lookup.py"),
                          "--claim", "9921 0417", str(tmp_path)],
                         capture_output=True, text=True, env=env, check=False)
    assert out.returncode == 0, out.stderr
    lines = out.stdout.strip().splitlines()
    assert len(lines) == 2
    assert all("RR-fhir-1" in line for line in lines)
    assert {line.split("\t")[3] for line in lines} == {"asked", "released"}
    assert "RR-other" not in out.stdout and CLAIM not in out.stdout


def test_lookup_without_a_key_says_so(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != rr.KEY_ENV}
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "record_lookup.py"),
                          "--claim", CLAIM, str(tmp_path)],
                         capture_output=True, text=True, env=env, check=False)
    assert out.returncode == 2 and "NHID_RECORD_REF_KEY_B64" in out.stderr

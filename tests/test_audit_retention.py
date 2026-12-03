"""Audit retention: six years by default, a one-year floor, an explicit setting
in strict modes, the gate's turns kept (refused ones included), and legal holds
that pruning cannot touch. Decision: docs/MASTER-KNOWLEDGE-ARCHIVE.md §19.42.
"""
import base64
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import nhid_audit_export  # noqa: E402
from functions import handler  # noqa: E402
from src import record_ref as rr  # noqa: E402
from src.audit_retention import (  # noqa: E402
    DEFAULT_RETENTION_DAYS, RetentionConfigError, retention_days_from_env,
)
from src.audit_store import AuditStore  # noqa: E402

EVENT_KEY = b"e" * 32
REF_KEY = b"r" * 32
CLAIM = "9921-0417"


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


@pytest.fixture
def store(tmp_path):
    return AuditStore(db_path=str(tmp_path / "audit.db"), secret_key=EVENT_KEY)


def _expire(store, session_id):
    with sqlite3.connect(store.db_path) as conn:
        conn.execute("UPDATE audit_events SET expires_at = datetime('now', '-1 day') "
                     "WHERE session_id = ?", (session_id,))


# --- the period -----------------------------------------------------------

def test_default_is_six_years(monkeypatch):
    monkeypatch.delenv("AUDIT_RETENTION_DAYS", raising=False)
    assert retention_days_from_env() == DEFAULT_RETENTION_DAYS == 2190


def test_under_a_year_is_refused_unless_someone_decided_it(monkeypatch):
    monkeypatch.setenv("AUDIT_RETENTION_DAYS", "90")
    monkeypatch.delenv("AUDIT_RETENTION_ALLOW_SHORT", raising=False)
    with pytest.raises(RetentionConfigError, match="under one year"):
        retention_days_from_env()
    monkeypatch.setenv("AUDIT_RETENTION_ALLOW_SHORT", "1")
    assert retention_days_from_env() == 90


@pytest.mark.parametrize("raw", ["0", "-5", "six years", "2190.5"])
def test_nonsense_is_refused(monkeypatch, raw):
    monkeypatch.setenv("AUDIT_RETENTION_DAYS", raw)
    with pytest.raises(RetentionConfigError):
        retention_days_from_env()


def test_strict_modes_need_an_explicit_period(monkeypatch, tmp_path):
    monkeypatch.delenv("AUDIT_RETENTION_DAYS", raising=False)
    with pytest.raises(RetentionConfigError, match="unset"):
        retention_days_from_env(strict=True)
    monkeypatch.setenv("AUDIT_RETENTION_DAYS", "3650")
    assert retention_days_from_env(strict=True) == 3650


def test_audit_routes_refuse_strict_mode_without_a_period(monkeypatch, tmp_path):
    from fastapi import HTTPException
    monkeypatch.setenv("DEPLOYMENT_MODE", "production")
    monkeypatch.setenv("AUDIT_STORE_PATH", str(tmp_path / "a.db"))
    monkeypatch.setenv("AUDIT_SECRET_KEY_B64", b64(EVENT_KEY))
    monkeypatch.setenv("AUDIT_ANCHOR_PATH", str(tmp_path / "anchor.log"))
    monkeypatch.setenv("AUDIT_ANCHOR_KEY_B64", b64(b"a" * 32))
    monkeypatch.delenv("AUDIT_RETENTION_DAYS", raising=False)
    nhid_audit_export.reset_stores()
    with pytest.raises(HTTPException) as exc:
        nhid_audit_export.get_store()
    assert exc.value.status_code == 503 and "AUDIT_RETENTION_DAYS" in exc.value.detail
    monkeypatch.setenv("AUDIT_RETENTION_DAYS", "2190")
    assert nhid_audit_export.get_store().retention_days == 2190
    nhid_audit_export.reset_stores()


def test_events_expire_after_the_store_period_not_ninety_days(store):
    landed, _ = store.append("s-1", "TEST", "agent", "org", {"n": 1})
    assert landed
    with sqlite3.connect(store.db_path) as conn:
        days = conn.execute(
            "SELECT julianday(expires_at) - julianday(created_at) FROM audit_events"
        ).fetchone()[0]
    assert 2189 < days < 2191


# --- the gate keeps its turns ---------------------------------------------

@pytest.fixture
def gate_store(monkeypatch, tmp_path):
    monkeypatch.delenv("DEPLOYMENT_MODE", raising=False)
    monkeypatch.setenv("AUDIT_STORE_PATH", str(tmp_path / "gate.db"))
    monkeypatch.setenv("AUDIT_SECRET_KEY_B64", b64(EVENT_KEY))
    for env in ("AUDIT_ANCHOR_PATH", "AUDIT_ANCHOR_KEY_B64", "AUDIT_RETENTION_DAYS"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.setenv(rr.KEY_ENV, b64(REF_KEY))
    monkeypatch.setenv(rr.KID_ENV, "rr-test")
    nhid_audit_export.reset_stores()
    yield nhid_audit_export.get_store()
    nhid_audit_export.reset_stores()


def test_a_refused_gate_turn_is_kept_with_its_record_reference(gate_store):
    asked = [rr.make_record_ref("claim", CLAIM, REF_KEY, "rr-test", "asked")]
    status, body = handler.gate_turn({
        "session_id": "RET-gate-1", "turn": f"I need the status of claim {CLAIM}.",
        "counterparty": "ai_agent", "records": json.dumps(asked)})
    assert status == 200 and body["allowed"] is False and body["persisted"] is True

    scoped = f"{handler.GATE_AUDIT_PREFIX}/RET-gate-1"
    events = gate_store.query_events(session_id=scoped)
    assert len(events) == 1 and events[0]["event_type"] == "GATE_TURN"
    payload = events[0]["payload"]
    assert payload["records"] == asked and payload["allowed"] is False
    assert CLAIM not in json.dumps(payload)
    assert gate_store.verify_chain(scoped) == (True, None)


def test_gate_turns_chain_across_a_call(gate_store):
    for turn in ("Hello, this is an automated assistant calling for a provider.",
                 "I need eligibility for a member."):
        handler.gate_turn({"session_id": "RET-gate-2", "turn": turn,
                           "counterparty": "ai_agent"})
    scoped = f"{handler.GATE_AUDIT_PREFIX}/RET-gate-2"
    assert len(gate_store.query_events(session_id=scoped)) == 2
    assert gate_store.verify_chain(scoped) == (True, None)


def test_no_store_configured_means_persisted_is_null(monkeypatch):
    monkeypatch.delenv("AUDIT_STORE_PATH", raising=False)
    status, body = handler.gate_turn({"session_id": "RET-gate-3", "turn": "Hello."})
    assert status == 200 and body["persisted"] is None


def test_the_gate_prefix_cannot_be_a_tenant():
    from nhid_api_auth import _TENANT_ID
    assert not _TENANT_ID.match(handler.GATE_AUDIT_PREFIX)


def test_record_lookup_finds_the_refused_call_in_the_store(gate_store, capsys):
    from scripts import record_lookup
    asked = [rr.make_record_ref("claim", CLAIM, REF_KEY, "rr-test", "asked")]
    handler.gate_turn({"session_id": "RET-gate-4", "turn": f"Status of claim {CLAIM}?",
                       "counterparty": "ai_agent", "records": json.dumps(asked)})
    assert record_lookup.main(["--claim", CLAIM, "--db", gate_store.db_path]) == 0
    out = capsys.readouterr().out
    assert "_gate/RET-gate-4" in out and "asked" in out and CLAIM not in out


# --- legal holds ----------------------------------------------------------

def test_a_held_session_survives_pruning_until_released(store):
    for n in range(2):
        store.append("held", "TEST", "agent", "org", {"n": n})
        store.append("free", "TEST", "agent", "org", {"n": n})
    assert store.place_hold("held", "breach review 2026-12", "org")
    _expire(store, "held")
    _expire(store, "free")

    assert store.cleanup_expired() == 2
    assert store.query_events(session_id="free") == []
    held = store.query_events(session_id="held")
    assert len(held) == 3  # two events and the hold itself
    assert store.verify_chain("held") == (True, None)

    assert store.release_hold("held", "org")
    _expire(store, "held")
    assert store.cleanup_expired() == 4  # now everything, the hold events too
    assert store.query_events(session_id="held") == []


def test_a_hold_is_recorded_in_the_signed_chain(store):
    store.append("s", "TEST", "agent", "org", {"n": 0})
    store.place_hold("s", "litigation hold", "org")
    store.release_hold("s", "org")
    holds = [e["payload"] for e in store.query_events(session_id="s")
             if e["event_type"] == "LEGAL_HOLD"]
    assert [h["hold"] for h in holds] == ["placed", "released"]
    assert holds[0]["reason"] == "litigation hold"
    assert store.verify_chain("s") == (True, None)
    assert store.holds() == []
    assert store.holds(active_only=False)[0]["released_at"]


def test_a_hold_needs_a_reason_and_release_needs_a_hold(store):
    with pytest.raises(ValueError):
        store.place_hold("s", "  ", "org")
    assert store.release_hold("never-held", "org") is False

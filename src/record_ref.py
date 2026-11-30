"""Record references: which member, claim or authorization a call touched,
without putting the identifier in the log.

Docs: docs/terminology.md ("record reference"), docs/claim-boundaries.md.

A recording tells you a call happened. It does not tell you, without listening
to it, whose record the payer's agent looked up. When a caller later turns out
not to be who it claimed, that is the question the payer has to answer: whose
data went to whom. So every turn that names a record logs a *record
reference*:

    {"kind": "claim", "ref": "hmac-sha256:<hex>", "kid": "rr-2026-11",
     "alg": "HMAC-SHA256", "disposition": "asked" | "released"}

`ref` is HMAC-SHA256 under the payer's own key over `"<kind>:<normalized id>"`.
The raw identifier never enters a trace, an audit event or an evidence bundle.
Only someone holding the key can recompute a reference, so only the payer can
answer "which calls touched this member?" (`refs_for`, and
`scripts/record_lookup.py`).

What this is NOT:
  * De-identification. A value derived from an identifier is not a HIPAA
    re-identification code (45 CFR 164.514(c)); these references are
    pseudonymous data inside the payer's audit system. Treat them as PHI.
  * A new control. This is detail inside ATR-01's audit record; it changes no
    decision, outcome or baseline.

Without a key nothing is computed (`record_ref_key()` returns None) and the
evidence says so. There is deliberately no unkeyed fallback: member and claim
numbers come from small spaces, so a plain hash can be reversed by trying them
all.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import re
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

KEY_ENV = "NHID_RECORD_REF_KEY_B64"
KID_ENV = "NHID_RECORD_REF_KID"
RETIRED_ENV = "NHID_RECORD_REF_KEYS_RETIRED"   # "kid:b64,kid:b64"
ALG = "HMAC-SHA256"
PREFIX = "hmac-sha256:"
KINDS = ("member", "claim", "authorization")
DISPOSITIONS = ("asked", "released")
MIN_KEY_BYTES = 32
#: Keys that must never double as a record-reference key: if the audit signing
#: key also produced record references, a leak of one would expose both.
_OTHER_AUDIT_KEY_ENVS = ("AUDIT_SECRET_KEY_B64", "AUDIT_ANCHOR_KEY_B64")

_SEPARATORS = re.compile(r"[\s\-_./]")


class RecordRefKeyError(ValueError):
    """The configured record-reference key is unusable."""


def require_key_length(key: bytes, name: str = "key") -> bytes:
    """Refuse keys shorter than 32 bytes (shared rule with call verification)."""
    if len(key) < MIN_KEY_BYTES:
        raise RecordRefKeyError(f"{name} must be at least {MIN_KEY_BYTES} bytes")
    return key


def normalize(raw_id: str) -> str:
    """The same record always gives the same reference: case, spaces and
    separators do not matter ("9921-0417", "9921 0417" and "99210417" match)."""
    return _SEPARATORS.sub("", str(raw_id)).upper()


def compute_ref(kind: str, raw_id: str, key: bytes) -> str:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    ident = normalize(raw_id)
    if not ident:
        raise ValueError("an empty identifier has no record reference")
    require_key_length(key, "record reference key")
    digest = hmac.new(key, f"{kind}:{ident}".encode(), hashlib.sha256).hexdigest()
    return PREFIX + digest


def make_record_ref(kind: str, raw_id: str, key: bytes, kid: str,
                    disposition: str = "asked") -> Dict[str, str]:
    if disposition not in DISPOSITIONS:
        raise ValueError(f"disposition must be one of {DISPOSITIONS}")
    return {"kind": kind, "ref": compute_ref(kind, raw_id, key), "kid": kid,
            "alg": ALG, "disposition": disposition}


def _decode(value: str, name: str) -> bytes:
    try:
        key = base64.b64decode(value.strip(), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise RecordRefKeyError(f"{name} is not valid base64") from exc
    return require_key_length(key, name)


def record_ref_key(env: Optional[Mapping[str, str]] = None) -> Optional[Tuple[bytes, str]]:
    """(key, kid) from the environment, or None when record references are off.

    Raises RecordRefKeyError when a key is set but unusable: too short, not
    base64, or the same as an audit signing or anchor key.
    """
    env = os.environ if env is None else env
    raw = (env.get(KEY_ENV) or "").strip()
    if not raw:
        return None
    key = _decode(raw, KEY_ENV)
    for other in _OTHER_AUDIT_KEY_ENVS:
        value = (env.get(other) or "").strip()
        if not value:
            continue
        try:
            other_key = base64.b64decode(value)
        except (binascii.Error, ValueError):
            continue  # not ours to validate; that key's own loader reports it
        if hmac.compare_digest(other_key, key):
            raise RecordRefKeyError(f"{KEY_ENV} must differ from {other}")
    kid = (env.get(KID_ENV) or "").strip() or "rr-1"
    return key, kid


def retired_keys(env: Optional[Mapping[str, str]] = None) -> List[Tuple[bytes, str]]:
    """Older keys, still used for lookup after a rotation."""
    env = os.environ if env is None else env
    out: List[Tuple[bytes, str]] = []
    for item in (env.get(RETIRED_ENV) or "").split(","):
        item = item.strip()
        if not item:
            continue
        kid, _, b64 = item.partition(":")
        if not b64:
            raise RecordRefKeyError(f"{RETIRED_ENV} entries are kid:base64key")
        out.append((_decode(b64, f"{RETIRED_ENV} ({kid})"), kid.strip()))
    return out


def refs_for(kind: str, raw_id: str, keys: Sequence[Tuple[bytes, str]]) -> Dict[str, str]:
    """Every reference this record could carry, one per key: {ref: kid}."""
    return {compute_ref(kind, raw_id, key): kid for key, kid in keys}


def validate_records(records: Iterable[Mapping]) -> List[Dict[str, str]]:
    """Keep only well-formed references; anything that is not a keyed hash is
    dropped rather than logged (it might be a raw identifier)."""
    out = []
    for r in records or ():
        if not isinstance(r, Mapping):
            continue
        ref = r.get("ref")
        if (isinstance(ref, str) and re.fullmatch(PREFIX + r"[0-9a-f]{64}", ref)
                and r.get("kind") in KINDS and r.get("disposition") in DISPOSITIONS):
            out.append({"kind": r["kind"], "ref": ref, "kid": str(r.get("kid") or ""),
                        "alg": ALG, "disposition": r["disposition"]})
    return out

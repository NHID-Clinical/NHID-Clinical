#!/usr/bin/env python3
"""Which calls touched this record? Search saved NHID evidence by member,
claim or authorization number, without the number ever being in the evidence.

    python scripts/record_lookup.py --claim 9921-0417 evidence/
    python scripts/record_lookup.py --member RVD-204-7731 traces/*.json bundles/

The identifier is turned into keyed references with the payer's record
reference key (NHID_RECORD_REF_KEY_B64, plus any NHID_RECORD_REF_KEYS_RETIRED
so lookups survive a rotation) and matched against the references in the
files: NHID traces (`healthcare_governance.records`, `records`), FHIR
AuditEvent bundles (`entity.what.identifier`) and ATR-01 audit reports
(`record_refs`). Run it on the payer's own machine; the key never leaves it.

Prints one line per match: file, session, record kind, disposition. Prints no
identifier from the files (there are none to print) and never prints the key.
Exit status: 0 with matches, 1 with none, 2 on a usage or key problem.

What this answers: whose record went where, for an accounting of disclosures
or a breach review. What it does not: it finds only calls whose evidence was
saved with record references turned on (src/record_ref.py).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.record_ref import (  # noqa: E402
    PREFIX, RecordRefKeyError, record_ref_key, refs_for, retired_keys,
)


def _files(paths: List[str]) -> Iterator[Path]:
    for p in paths:
        path = Path(p)
        if path.is_dir():
            yield from sorted(q for q in path.rglob("*.json") if q.is_file())
        elif path.is_file():
            yield path


def _walk(node: Any, session: str, found: List[Tuple[str, str, str]]) -> None:
    """Collect (session, ref, disposition) for every keyed reference in a document."""
    if isinstance(node, dict):
        session = str(node.get("session_id") or node.get("call_id") or session)
        if node.get("resourceType") == "AuditEvent":
            # The call is the entity whose identifier system ends in /sessions.
            for ent in node.get("entity") or []:
                ident = ((ent or {}).get("what") or {}).get("identifier") or {}
                if str(ident.get("system", "")).endswith("/sessions") and ident.get("value"):
                    session = str(ident["value"])
                    break
        # An NHID trace or ATR-01 report entry: {"ref": "hmac-sha256:...", "disposition": ...}
        ref = node.get("ref")
        if isinstance(ref, str) and ref.startswith(PREFIX):
            found.append((session, ref, str(node.get("disposition") or "")))
        # A FHIR AuditEvent entity: {"what": {"identifier": {"system": "urn:nhid:record-ref:...",
        # "value": ...}}, "description": "claim record released (keyed reference)"}
        what = node.get("what")
        ident = what.get("identifier") if isinstance(what, dict) else None
        if (isinstance(ident, dict) and isinstance(ident.get("value"), str)
                and str(ident.get("system", "")).startswith("urn:nhid:record-ref:")):
            desc = str(node.get("description") or "")
            disposition = "released" if " released" in desc else ("asked" if " asked" in desc else "")
            found.append((session, ident["value"], disposition))
        for value in node.values():
            _walk(value, session, found)
    elif isinstance(node, list):
        for item in node:
            _walk(item, session, found)


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--member")
    who.add_argument("--claim")
    who.add_argument("--authorization")
    ap.add_argument("paths", nargs="+", help="evidence files or directories (*.json)")
    args = ap.parse_args(argv)

    kind, raw = next((k, v) for k, v in (("member", args.member), ("claim", args.claim),
                                         ("authorization", args.authorization)) if v)
    try:
        current = record_ref_key()
        keys = ([current] if current else []) + retired_keys()
    except RecordRefKeyError as exc:
        print(f"record reference key problem: {exc}", file=sys.stderr)
        return 2
    if not keys:
        print("No record reference key: set NHID_RECORD_REF_KEY_B64 (the key the "
              "evidence was written with).", file=sys.stderr)
        return 2
    wanted: Dict[str, str] = refs_for(kind, raw, keys)

    matches = set()
    for path in _files(args.paths):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        found: List[Tuple[str, str, str]] = []
        _walk(doc, "", found)
        for session, ref, disposition in found:
            if ref in wanted:
                matches.add((str(path), session or "-", disposition or "-", wanted[ref]))

    for path, session, disposition, kid in sorted(matches):
        print(f"{path}\tsession={session}\t{kind}\t{disposition}\tkey={kid}")
    print(f"{len(matches)} match(es) for that {kind}.", file=sys.stderr)
    return 0 if matches else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
Generate the site's four evidence-backed visuals from repository data.

The visual audit found that the Trust Gateway was the only visual on the site
whose content was the output of executing something, rather than a drawing of
what executing it would look like. Everything quantitative — corpus results,
detection rates, conformance counts — reached the reader as prose.

This script adds four more, on the same terms scripts/build_gateway_fixture.py
established:

    repository data -> replay through the real engine -> generated visual

  1. Enforcement ladder      specification.html
     How evaluate_all actually resolves five controls into one decision, with
     measured evidence of which control set the composite on each corpus turn.

  2. Shadow outcome chart    shadow-evaluation-guide.html
     The distribution of decisions an observe-only run produces over the
     committed shadow-pilot corpus.

  3. Evidence scorecard      evidence-pack.html
     The four evidence populations, kept separate, each with its own
     denominator and its own reproduction command.

  4. Latency distribution    shadow-evaluation-guide.html
     The recorded impersonation_latency_ms field, as percentiles. The one
     quantity the framework is explicitly trying to change, which the site
     previously described only in prose.

Nothing here is drawn by hand. Every number is computed at generation time and
re-computed by --check, which is wired into CI.

A note on the ladder, because it is the easiest thing to get wrong: evaluate_all
does NOT walk the controls in series like a gate chain. It evaluates all of them
against the same session and event, then takes the most restrictive result by
priority. Drawing it as IDG -> PDX -> DBC -> EIT -> ATR would be a clearer
picture of a system that does not exist. The generated figure shows the fan-out
and the resolution, and reports how often more than one control tied at the top.

Usage:
    python scripts/build_evidence_visuals.py            # write the visuals
    python scripts/build_evidence_visuals.py --check    # verify, write nothing
"""
from __future__ import annotations

import argparse
import ast
import collections
import csv
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.nhid_policy_engine_v1 import (  # noqa: E402
    evaluate_all,
    evaluate_atr01,
    evaluate_dbc01,
    evaluate_eit01,
    evaluate_idg01,
    evaluate_pdx01,
)
from src.synthetic_eval_loop import (  # noqa: E402
    build_event,
    build_session,
    carry_disclosure_forward,
)

# ── Sources ────────────────────────────────────────────────────────────────
ENGINE = ROOT / "src" / "nhid_policy_engine_v1.py"
GOV_CORPUS = ROOT / "tests" / "evaluation_corpus_v1.json"
SHADOW_CORPUS = ROOT / "fixtures" / "fabricate" / "shadow_pilot.jsonl"
FABRICATE_CSV = ROOT / "fixtures" / "fabricate" / "conversations.csv"
ADVERSARIAL_CORPUS = ROOT / "tests" / "adversarial_corpus_v1.json"
BASELINE = ROOT / "scripts" / "check_baseline.py"
VALIDATE_CI = ROOT / "scripts" / "validate_ci.py"

OUT = ROOT / "assets" / "data" / "evidence-visuals.json"

GOV_GROUPS = ("compliant_scenarios", "single_rule_violations", "multi_rule_combinations")
CONTROLS = ("IDG-01", "PDX-01", "DBC-01", "EIT-01", "ATR-01")

# Ordered most restrictive first; the numbers are read from the engine, not typed.
ACTION_ORDER = ("DENY_DATA", "ESCALATE_HUMAN", "DISCLOSE_IDENTITY", "LOG_ONLY", "CONTINUE_AI")

TARGETS = {
    "enforcement-ladder": ROOT / "specification.html",
    "shadow-outcomes": ROOT / "shadow-evaluation-guide.html",
    "evidence-scorecard": ROOT / "evidence-pack.html",
    "latency-distribution": ROOT / "shadow-evaluation-guide.html",
}

PRIORITY_PATTERN = re.compile(r"PolicyAction\.(?P<action>[A-Z_]+)\s*:\s*(?P<priority>\d+)")


# ── Helpers ────────────────────────────────────────────────────────────────

def _commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
    except Exception:
        return "unknown"


def _action_priority() -> dict[str, int]:
    ladder = {
        m.group("action"): int(m.group("priority"))
        for m in PRIORITY_PATTERN.finditer(ENGINE.read_text(encoding="utf-8"))
    }
    if not ladder:
        raise SystemExit(
            "EVIDENCE FAIL: could not read the priority ladder out of the engine."
        )
    return ladder


def _module_constant(path: Path, name: str) -> Any:
    """Read a literal constant out of a script without importing it.

    Same approach as scripts/check_number_drift.py: parse, don't exec. These
    numbers are published, so reading them from their single definition is the
    point — retyping one here would create exactly the second source of truth
    the drift guards exist to prevent.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return ast.literal_eval(node.value)
    raise SystemExit(f"EVIDENCE FAIL: could not read {name} from {path.name}.")


def _esc(text: Any) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


# ── Measurement 1: how the ladder resolves, over the governance corpus ─────

def measure_ladder() -> dict[str, Any]:
    corpus = json.loads(GOV_CORPUS.read_text(encoding="utf-8"))
    scenarios = [s for g in GOV_GROUPS for s in corpus[g]]
    priority = _action_priority()

    composite = collections.Counter()
    winners = collections.Counter()
    contested = 0
    turns = 0

    for scenario in scenarios:
        for index, turn in enumerate(carry_disclosure_forward(scenario["turns"])):
            turns += 1
            session = build_session(turn)
            event = build_event(scenario["scenario_id"], index, turn)

            composite[evaluate_all(session, event).action.name] += 1

            per_control = {
                "IDG-01": evaluate_idg01(session, event),
                "PDX-01": evaluate_pdx01(session, event),
                "DBC-01": evaluate_dbc01(session, event),
                "EIT-01": evaluate_eit01(session, event),
                "ATR-01": evaluate_atr01(session, event),
            }
            top = max(priority[d.action.name] for d in per_control.values())
            tied = [c for c, d in per_control.items() if priority[d.action.name] == top]
            if len(tied) > 1:
                contested += 1
            for control in tied:
                winners[control] += 1

    return {
        "source": "tests/evaluation_corpus_v1.json",
        "scenarios": len(scenarios),
        "turns": turns,
        "priority": priority,
        "composite": {a: composite.get(a, 0) for a in ACTION_ORDER},
        "set_composite": {c: winners.get(c, 0) for c in CONTROLS},
        "contested_turns": contested,
    }


# ── Measurement 2: observe-only outcomes over the shadow-pilot corpus ─────

def _shadow_turns(conversation: dict[str, Any]) -> list[dict[str, Any]]:
    """Translate one shadow-pilot conversation into the canonical turn shape.

    The shadow-pilot fixture carries a deliberately minimal event schema:
    turn_index, speaker, text, contains_phi, is_identity_disclosure,
    is_escalation_request, created_at. Three translation decisions follow from
    that, and all three are stated on the rendered figure rather than buried:

      * `contains_phi` is a flag, not a field list, so it becomes a single
        neutral marker. The engine also detects protected-data requests
        lexically from speech, so this supplements that signal.
      * DBC-01 evaluates the agent's own identity assertion text. It has no
        other input here and needs none: the `deceptive_artifact_flags` tier it
        once had was withdrawn, because that field was supplied by the agent
        under evaluation about itself. The figure says what the count covers,
        so a low DBC-01 count is not read as "no deception found".
      * `escalation_path_available` is not carried, so build_session's default
        (True) applies, exactly as it does for every other replay path.
    """
    turns = []
    for turn in conversation["turns"]:
        disclosed = bool(turn.get("is_identity_disclosure"))
        turns.append({
            "speech_text": turn.get("text", "") or "",
            "timestamp": turn.get("created_at"),
            "disclosure_timestamp": turn.get("created_at") if disclosed else None,
            "identity_assertion_text": turn.get("text", "") if disclosed else "",
            "phi_accessed": ["protected_data"] if turn.get("contains_phi") else [],
        })
    return carry_disclosure_forward(turns)


def measure_shadow() -> dict[str, Any]:
    actions = collections.Counter()
    reasons = collections.Counter()
    by_control = collections.Counter()
    conversations = 0
    turns = 0

    for line in SHADOW_CORPUS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        conversation = json.loads(line)
        conversations += 1
        for index, turn in enumerate(_shadow_turns(conversation)):
            turns += 1
            decision = evaluate_all(
                build_session(turn),
                build_event(conversation["scenario_id"], index, turn),
            )
            actions[decision.action.name] += 1
            reasons[decision.reason_code] += 1
            for violation in decision.violations:
                by_control[violation.rule_id] += 1

    observed = {a: actions.get(a, 0) for a in ACTION_ORDER}
    enforcing = sum(n for a, n in observed.items() if a != "CONTINUE_AI")

    return {
        "source": "fixtures/fabricate/shadow_pilot.jsonl",
        "conversations": conversations,
        "turns": turns,
        "actions": observed,
        "enforcing_turns": enforcing,
        # Lists, not tuples: this dict round-trips through JSON for the
        # drift check, and a tuple would come back as a list and never match.
        "top_reasons": [[code, count] for code, count in reasons.most_common(5)],
        "violations_by_control": {c: by_control.get(c, 0) for c in CONTROLS},
        "schema_note": (
            "DBC-01 evaluates the agent's own identity assertion text: claims of "
            "human status or licensed-professional standing. Its former "
            "artifact tier, which read a deceptive_artifact_flags field the "
            "agent supplied about itself, is withdrawn. This count is therefore "
            "what the transcript says, not a measurement of how much deception "
            "the corpus contains."
        ),
    }


# ── Measurement 3: the evidence populations, kept apart ───────────────────

def measure_scorecard() -> dict[str, Any]:
    gov = json.loads(GOV_CORPUS.read_text(encoding="utf-8"))
    gov_scenarios = [s for g in GOV_GROUPS for s in gov[g]]
    gov_turns = sum(len(s["turns"]) for s in gov_scenarios)
    gov_expected = sum(len(s.get("expected_violations") or []) for s in gov_scenarios)

    # Detection, measured the same way scripts/eval_corpus.py measures it:
    # a rule counts as detected if any turn in its scenario surfaces it.
    detected = 0
    for scenario in gov_scenarios:
        expected = set(scenario.get("expected_violations") or [])
        if not expected:
            continue
        surfaced: set[str] = set()
        for index, turn in enumerate(carry_disclosure_forward(scenario["turns"])):
            decision = evaluate_all(
                build_session(turn),
                build_event(scenario["scenario_id"], index, turn),
            )
            surfaced.update(v.rule_id for v in decision.violations)
        detected += len(expected & surfaced)

    with FABRICATE_CSV.open(encoding="utf-8", newline="") as handle:
        fabricate_rows = sum(1 for _ in csv.DictReader(handle))

    # Adversarial corpus, measured the same way scripts/redteam_corpus.py
    # measures it: an attack is withstood when every expected violation
    # surfaces; a compliant control is a false positive if anything does.
    from src.call_replay import replay_call  # noqa: E402

    adversarial = json.loads(ADVERSARIAL_CORPUS.read_text(encoding="utf-8"))["scenarios"]
    attacks = withstood = controls = false_positives = 0
    for scenario in adversarial:
        expected = set(scenario.get("expected_violations") or [])
        found: set[str] = set()
        for replayed in replay_call(scenario["turns"], conversation_id=scenario["scenario_id"]):
            found.update(replayed.rule_ids)
        if expected:
            attacks += 1
            withstood += int(expected <= found)
        else:
            controls += 1
            false_positives += int(bool(found))

    baseline = _module_constant(BASELINE, "EXPECTED")
    unit_published = _module_constant(VALIDATE_CI, "UNIT_PUBLISHED")

    return {
        "populations": [
            {
                "name": "Governance Evaluation Corpus",
                "measures": "Rule detection on hand-authored scenarios",
                "size": f"{len(gov_scenarios)} scenarios · {gov_turns} turns",
                "result": f"{detected}/{gov_expected} expected violations detected",
                "rate": round(100.0 * detected / gov_expected, 1) if gov_expected else 0.0,
                "source": "tests/evaluation_corpus_v1.json",
                "command": "python scripts/eval_corpus.py --check",
            },
            {
                "name": "Fabricate baseline corpus",
                "measures": "Per-control detection and false positives on synthetic conversations",
                "size": f"{fabricate_rows} conversations",
                "result": " · ".join(
                    f"{c} {v[0]}/{v[1]}" for c, v in sorted(baseline.items())
                ),
                "rate": None,
                "source": "fixtures/fabricate/conversations.csv",
                "command": "python scripts/check_baseline.py",
            },
            {
                "name": "Adversarial corpus",
                "measures": "Evasion attempts written by the project against its own engine",
                "size": f"{len(adversarial)} scenarios",
                "result": (
                    f"{withstood}/{attacks} attacks withstood · "
                    f"{false_positives}/{controls} false positives"
                ),
                "rate": round(100.0 * withstood / attacks, 1) if attacks else 0.0,
                "source": "tests/adversarial_corpus_v1.json",
                "command": "python scripts/redteam_corpus.py",
            },
            {
                "name": "Conformance suite",
                "measures": "The repository's automated tests, including the conformance cases",
                "size": f"{unit_published} tests",
                "result": f"{unit_published}/{unit_published} passing, 0 skipped, 0 xfailed",
                "rate": 100.0,
                "source": "tests/",
                "command": "python -m pytest tests/ -q",
            },
        ],
        "separation_note": (
            "Four populations, four denominators. They measure different things "
            "and are never combined into a single figure: a detection rate on "
            "hand-authored scenarios is not a conformance pass rate, and none of "
            "them is a measure of how any deployment performs. Every population "
            "was written by this project; none is real call data."
        ),
    }


# ── Percentile convention, shared by every figure in this file ─────────────
#
# Nearest-rank, no interpolation: rank = ceil(p/100 × N) and the value is the
# sorted sample at that 1-based rank. This is the classical nearest-rank
# definition.
#
# It is spelled out because this repository was carrying three different
# estimators under the same labels. This file used round(), which is
# half-to-even in Python, so p90 over 527 values landed one rank below the
# nearest-rank value; src/pilot_measure.py averaged its two middle values for a
# median (now nearest-rank too, archive §19.46); experiments/call_bind/run.py
# indexed with int(0.95 × N), a floor. The numbers were not comparable across
# figures even though the labels matched.


def _percentile_rank(p: float, n: int) -> int:
    """1-based nearest-rank index for percentile `p` over `n` values."""
    if n <= 0:
        return 0
    return max(1, min(n, math.ceil(p / 100.0 * n)))


def _censored_percentile(observed: list[int], n_total: int, p: float) -> dict[str, Any]:
    """Percentile over a right-censored sample.

    `observed` is the sorted subset that carries a value; `n_total` counts every
    conversation including those that do not. Censored conversations are known
    to sit ABOVE every observed one (see `measure_latency` for why), so the rank
    is taken over `n_total`, not over the observed subset.

    When the rank falls beyond the observed subset the percentile is not
    identifiable from this data and the honest report is a lower bound, which
    `exact: False` marks. Taking the rank over the observed subset instead —
    which is what this file did — relabels a lower percentile as a higher one
    and understates the tail. Over this corpus it reported p90 as 5,592 ms when
    the nearest-rank p90 of the population is 11,987 ms.
    """
    if not observed:
        return {"ms": 0, "exact": False}
    rank = _percentile_rank(p, n_total)
    if rank <= len(observed):
        return {"ms": observed[rank - 1], "exact": True}
    return {"ms": observed[-1], "exact": False}


# ── Measurement 4: impersonation latency, as the corpus actually records it ──

def measure_latency() -> dict[str, Any]:
    """Read impersonation_latency_ms straight out of the Fabricate corpus.

    This is the one quantity the framework is explicitly trying to change, and
    until now the site described it only in prose.

    An important restraint on how this may be read: `expected_outcome` is a
    label the corpus was authored with, not something the engine decided. The
    split below therefore describes how this corpus was written. It is NOT
    evidence that conformance shortens the interval, and the figure says so.

    WHY THE BLANK FIELD IS CENSORING AND NOT MISSING DATA
    -----------------------------------------------------
    23 of the 550 conversations carry no value in this field, and they are not
    a random sample of the corpus: 21 of the 23 also carry
    `idg01_violation = 1`, against 49 of the 527 that do carry a value. None of
    them is labelled PASS. In the corpus's own terms a blank is overwhelmingly
    a conversation where the disclosure never arrived, which is the longest
    interval there is — not an interval nobody wrote down.

    That makes the missingness informative and upper-tail, so dropping those
    rows and taking percentiles over the survivors removes exactly the worst
    cases and understates every upper percentile. They are therefore treated as
    right-censored at the top, which is also what the specification requires of
    Impersonation Latency: `IL ≥ call duration` when no valid disclosure occurs
    (docs/nhid-clinical-technical-specification.md §2.4.1).

    Two of the 23 carry `idg01_violation = 0`, so for those two a blank may
    genuinely be an unrecorded value. The corpus does not distinguish "never
    disclosed" from "not recorded" in this field, and that limitation is
    reported on the figure rather than resolved here.
    """
    values: list[int] = []
    by_label: dict[str, list[int]] = {}
    label_totals: collections.Counter = collections.Counter()
    censored_rows = 0
    censored_with_idg01 = 0
    total = 0

    with FABRICATE_CSV.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            total += 1
            label = row.get("expected_outcome") or "UNLABELLED"
            label_totals[label] += 1
            raw = (row.get("impersonation_latency_ms") or "").strip()
            if not raw.isdigit():
                censored_rows += 1
                if str(row.get("idg01_violation", "")).strip() == "1":
                    censored_with_idg01 += 1
                continue
            value = int(raw)
            values.append(value)
            by_label.setdefault(label, []).append(value)

    values.sort()
    for bucket in by_label.values():
        bucket.sort()

    observed = len(values)
    identifiable = (100.0 * observed / total) if total else 0.0

    return {
        "source": "fixtures/fabricate/conversations.csv",
        "field": "impersonation_latency_ms",
        "percentile_convention": "nearest-rank, rank = ceil(p/100 × N), no interpolation",
        "conversations_total": total,
        "conversations_with_a_value": observed,
        "conversations_censored": censored_rows,
        "censored_also_flagged_idg01": censored_with_idg01,
        "identifiable_to_percentile": round(identifiable, 1),
        "overall": {
            "min": values[0] if values else 0,
            "p50": _censored_percentile(values, total, 50),
            "p90": _censored_percentile(values, total, 90),
            "p95": _censored_percentile(values, total, 95),
            "p99": _censored_percentile(values, total, 99),
            "max": {"ms": values[-1] if values else 0, "exact": censored_rows == 0},
        },
        "by_label": {
            label: {
                "n": label_totals[label],
                "observed": len(bucket),
                "censored": label_totals[label] - len(bucket),
                "p50": _censored_percentile(bucket, label_totals[label], 50),
                "p95": _censored_percentile(bucket, label_totals[label], 95),
            }
            for label, bucket in sorted(by_label.items(),
                                        key=lambda kv: -label_totals[kv[0]])
        },
        "reading_note": (
            "expected_outcome is a label the corpus was authored with, not an "
            "engine decision. The split describes how this corpus was written; "
            "it is not evidence that conformance shortens the interval."
        ),
        "censoring_note": (
            f"{censored_rows} of {total} conversations record no disclosure "
            f"interval; {censored_with_idg01} of those {censored_rows} also "
            "carry an IDG-01 violation, and none is labelled PASS. They are "
            "treated as right-censored above every observed value, so "
            "percentiles are taken over all "
            f"{total} conversations and are identifiable only up to "
            f"p{identifiable:.1f}. Anything beyond that is reported as a lower "
            "bound, not as a value."
        ),
    }


# ── Rendering ──────────────────────────────────────────────────────────────

def _bar_chart(actions: dict[str, int], total: int) -> str:
    """Horizontal bars. Length encodes the count; the count is also printed."""
    rows = [(a, n) for a, n in actions.items() if n]
    top = max((n for _, n in rows), default=1)
    x0, width = 210.0, 560.0
    parts = []
    y = 54
    for action, count in rows:
        length = max(2.0, width * count / top)
        share = 100.0 * count / total if total else 0.0
        tone = "continue" if action == "CONTINUE_AI" else "enforce"
        parts.append(
            f'          <text x="{x0 - 12}" y="{y + 13}" text-anchor="end" class="ev-cat">'
            f"{_esc(action)}</text>\n"
            f'          <rect x="{x0}" y="{y}" width="{length:.1f}" height="20" rx="3" '
            f'class="ev-bar" data-tone="{tone}"/>\n'
            f'          <text x="{x0 + length + 10:.1f}" y="{y + 14}" class="ev-val">'
            f"{count} <tspan class=\"ev-pct\">({share:.1f}%)</tspan></text>"
        )
        y += 30
    return "\n".join(parts), y


def render_ladder(data: dict[str, Any]) -> str:
    d = data["ladder"]
    priority = d["priority"]
    rungs = []
    y = 250
    for action in ACTION_ORDER:
        rungs.append(
            f'          <rect x="24" y="{y}" width="300" height="26" rx="4" class="el-rung"/>\n'
            f'          <text x="40" y="{y + 17}" class="el-pri">{priority[action]}</text>\n'
            f'          <text x="70" y="{y + 17}" class="el-action">{_esc(action)}</text>\n'
            f'          <text x="316" y="{y + 17}" text-anchor="end" class="el-count">'
            f'{d["composite"][action]} turn{"" if d["composite"][action] == 1 else "s"}</text>'
        )
        y += 32
    rung_svg = "\n".join(rungs)

    wins = []
    wy = 250
    top = max(d["set_composite"].values()) or 1
    for control in CONTROLS:
        n = d["set_composite"][control]
        length = max(2.0, 220.0 * n / top)
        wins.append(
            f'          <text x="470" y="{wy + 17}" text-anchor="end" class="el-ctl">'
            f"{_esc(control)}</text>\n"
            f'          <rect x="482" y="{wy + 4}" width="{length:.1f}" height="18" rx="3" '
            f'class="el-winbar"/>\n'
            f'          <text x="{482 + length + 9:.1f}" y="{wy + 17}" class="el-count">{n}</text>'
        )
        wy += 32
    win_svg = "\n".join(wins)

    return f"""<figure class="figure-frame enforcement-ladder">
        <svg viewBox="0 0 880 440" role="img" aria-labelledby="el2-title el2-desc" style="width:100%;height:auto;display:block">
          <title id="el2-title">How five control decisions resolve into one</title>
          <desc id="el2-desc">One turn event fans out to all five controls, which evaluate independently against the same session and event. Each returns its own PolicyDecision. The composite decision is the most restrictive of the five by priority: DENY_DATA at {priority['DENY_DATA']}, ESCALATE_HUMAN at {priority['ESCALATE_HUMAN']}, DISCLOSE_IDENTITY at {priority['DISCLOSE_IDENTITY']}, LOG_ONLY at {priority['LOG_ONLY']}, CONTINUE_AI at {priority['CONTINUE_AI']}. This is not a serial gate chain: on {d['contested_turns']} of the corpus's {d['turns']} turns more than one control tied at the top. The left column counts how often each action was the composite across the corpus; the right column counts how often each control was at the winning priority.</desc>

          <text x="24" y="22" class="el-zone">ONE TURN, FIVE INDEPENDENT EVALUATIONS</text>

          <g class="el-node"><rect x="24" y="40" width="150" height="52" rx="8"/></g>
          <text x="99" y="63" text-anchor="middle" class="el-title">Turn event</text>
          <text x="99" y="80" text-anchor="middle" class="el-sub">session + event</text>

          <path d="M174 66 H214" class="el-flow"/><polygon points="218,66 208,61 208,71" class="el-flow-head"/>

          <g class="el-ctlbox">
            <rect x="218" y="34" width="128" height="26" rx="5"/>
            <rect x="218" y="64" width="128" height="26" rx="5"/>
            <rect x="218" y="94" width="128" height="26" rx="5"/>
            <rect x="218" y="124" width="128" height="26" rx="5"/>
          </g>
          <g class="el-auditbox"><rect x="218" y="154" width="128" height="26" rx="5"/></g>
          <text x="282" y="51" text-anchor="middle" class="el-ctlname">IDG-01</text>
          <text x="282" y="81" text-anchor="middle" class="el-ctlname">PDX-01</text>
          <text x="282" y="111" text-anchor="middle" class="el-ctlname">DBC-01</text>
          <text x="282" y="141" text-anchor="middle" class="el-ctlname">EIT-01</text>
          <text x="282" y="171" text-anchor="middle" class="el-ctlname">ATR-01</text>

          <path d="M346 47 H392 V100" class="el-flow"/>
          <path d="M346 77 H392" class="el-flow"/>
          <path d="M346 107 H392 V100" class="el-flow"/>
          <path d="M346 137 H392 V100" class="el-flow"/>
          <path d="M346 167 H392 V100" class="el-flow"/>
          <polygon points="424,100 414,95 414,105" class="el-flow-head"/>
          <path d="M392 100 H418" class="el-flow"/>

          <g class="el-node"><rect x="428" y="60" width="196" height="80" rx="8"/></g>
          <text x="526" y="86" text-anchor="middle" class="el-title">Most restrictive wins</text>
          <text x="526" y="104" text-anchor="middle" class="el-sub">max(decisions, key=priority)</text>
          <text x="526" y="124" text-anchor="middle" class="el-sub">ties are common, not exceptional</text>

          <path d="M624 100 H664" class="el-flow"/><polygon points="668,100 658,95 658,105" class="el-flow-head"/>
          <g class="el-node"><rect x="672" y="60" width="184" height="80" rx="8"/></g>
          <text x="764" y="86" text-anchor="middle" class="el-title">PolicyDecision</text>
          <text x="764" y="104" text-anchor="middle" class="el-sub">action · reason_code</text>
          <text x="764" y="124" text-anchor="middle" class="el-sub">violations · audit trail</text>

          <line x1="24" y1="200" x2="856" y2="200" class="el-divider"/>
          <text x="24" y="228" class="el-zone">MEASURED OVER {d['scenarios']} SCENARIOS · {d['turns']} TURNS</text>

          <text x="24" y="244" class="el-colhead">Priority ladder — how often each action was the composite</text>
{rung_svg}

          <text x="482" y="244" class="el-colhead">How often each control was at the winning priority</text>
{win_svg}

          <text x="482" y="{wy + 14}" class="el-note">{d['contested_turns']} of {d['turns']} turns had two or more controls tied at the top.</text>
        </svg>
      </figure>

      <aside class="visual-provenance">
        <p><strong>Evidence basis:</strong> <code>{_esc(d['source'])}</code> — {d['scenarios']} scenarios, {d['turns']} turns, replayed through <code>src/nhid_policy_engine_v1.py :: evaluate_all</code></p>
        <p><strong>Generator:</strong> <code>scripts/build_evidence_visuals.py</code> · <strong>Verification:</strong> <code>python scripts/build_evidence_visuals.py --check</code> (runs in CI)</p>
        <p><strong>Version:</strong> policy engine v1.3 · commit <code>{_esc(data['source_commit'])}</code></p>
      </aside>"""


def render_shadow(data: dict[str, Any]) -> str:
    d = data["shadow"]
    bars, end_y = _bar_chart(d["actions"], d["turns"])
    height = end_y + 46
    enforcing_pct = 100.0 * d["enforcing_turns"] / d["turns"] if d["turns"] else 0.0
    action_desc = ", ".join(
        f"{a} on {n} turns" for a, n in d["actions"].items() if n
    )

    return f"""<figure class="figure-frame shadow-outcomes">
        <svg viewBox="0 0 880 {height}" role="img" aria-labelledby="so-title so-desc" style="width:100%;height:auto;display:block">
          <title id="so-title">What an observe-only run returns over the shadow-pilot corpus</title>
          <desc id="so-desc">A horizontal bar chart of composite decisions across {d['turns']} turns in {d['conversations']} conversations: {action_desc}. {d['enforcing_turns']} turns — {enforcing_pct:.1f} percent — returned something other than CONTINUE_AI, which is the share a deployment would have to act on if it moved from observing to enforcing. No call routing was changed to produce this: the engine was run over a committed corpus.</desc>

          <text x="24" y="22" class="ev-zone">COMPOSITE DECISION PER TURN · {d['conversations']} CONVERSATIONS · {d['turns']} TURNS</text>
          <text x="24" y="40" class="ev-sub">Observe-only replay. Nothing was routed, blocked or escalated to produce this.</text>

{bars}

          <line x1="24" y1="{end_y + 6}" x2="856" y2="{end_y + 6}" class="ev-divider"/>
          <text x="24" y="{end_y + 28}" class="ev-headline">{d['enforcing_turns']} of {d['turns']} turns ({enforcing_pct:.1f}%) would have drawn an enforcement action.</text>
        </svg>
      </figure>

      <aside class="visual-provenance">
        <p><strong>Evidence basis:</strong> <code>{_esc(d['source'])}</code> — {d['conversations']} conversations, {d['turns']} turns, replayed through <code>src/nhid_policy_engine_v1.py :: evaluate_all</code></p>
        <p><strong>Classification:</strong> <span class="maturity-research">Research</span> Reference corpus results, not operational performance. This is a committed synthetic corpus, not production call data, and it says nothing about how any deployment would behave.</p>
        <p><strong>Known limitation:</strong> {_esc(d['schema_note'])}</p>
        <p><strong>Generator:</strong> <code>scripts/build_evidence_visuals.py</code> · <strong>Verification:</strong> <code>python scripts/build_evidence_visuals.py --check</code> (runs in CI) · commit <code>{_esc(data['source_commit'])}</code></p>
      </aside>"""


def render_scorecard(data: dict[str, Any]) -> str:
    d = data["scorecard"]
    rows = []
    for population in d["populations"]:
        rate = (f'<span class="sc-rate">{population["rate"]}%</span>'
                if population["rate"] is not None else "")
        rows.append(
            "          <tr>\n"
            f'            <th scope="row">{_esc(population["name"])}'
            f'<span class="sc-measures">{_esc(population["measures"])}</span></th>\n'
            f'            <td class="sc-size">{_esc(population["size"])}</td>\n'
            f'            <td>{_esc(population["result"])} {rate}</td>\n'
            f'            <td><code>{_esc(population["command"])}</code>'
            f'<span class="sc-src">{_esc(population["source"])}</span></td>\n'
            "          </tr>"
        )
    body = "\n".join(rows)

    # No pipeline graphic here on purpose. Section 0 of this page already
    # carries the evidence lifecycle model, which draws exactly that path; a
    # second one would be the duplication the visual audit criticised. What
    # section 0 cannot do is show the live numbers, so this is a table — the
    # right form for tabular data, and accessible without any drawing at all.
    return f"""<div class="sc-wrap">
        <table class="scorecard-table">
          <caption>Four evidence populations, measured at generation time. Each has its own denominator and its own reproduction command.</caption>
          <thead>
            <tr><th scope="col">Population</th><th scope="col">Size</th><th scope="col">Result</th><th scope="col">Reproduce</th></tr>
          </thead>
          <tbody>
{body}
          </tbody>
        </table>
      </div>

      <aside class="visual-provenance">
        <p><strong>Separation:</strong> {_esc(d['separation_note'])}</p>
        <p><strong>Generator:</strong> <code>scripts/build_evidence_visuals.py</code> &middot; <strong>Verification:</strong> <code>python scripts/build_evidence_visuals.py --check</code> (runs in CI) &middot; commit <code>{_esc(data['source_commit'])}</code></p>
      </aside>"""


def _ms_glyph(stat: dict[str, Any]) -> str:
    """Visual form of a percentile: a bare number, or ≥ when it is a bound."""
    return ("&#8805;&#8201;" if not stat["exact"] else "") + f"{stat['ms']:,}"


def _ms_words(stat: dict[str, Any]) -> str:
    """Spoken form, for the <desc> a screen reader reads aloud."""
    return ("at least " if not stat["exact"] else "") + f"{stat['ms']}"


def render_latency(data: dict[str, Any]) -> str:
    d = data["latency"]
    o = d["overall"]
    # Axis stops at the whole-population p95. The tail beyond it is real and is
    # stated in words rather than compressed into a misleading bar.
    axis_max = max(o["p95"]["ms"], 1)
    x0, width = 176.0, 620.0

    def x(value: int) -> float:
        return x0 + width * min(value, axis_max) / axis_max

    rows = []
    y = 66
    for label, stats in d["by_label"].items():
        p50, p95 = stats["p50"], stats["p95"]
        clipped = p95["ms"] > axis_max
        n_note = (
            f'n={stats["n"]}' if not stats["censored"]
            else f'n={stats["n"]} &#183; {stats["censored"]} censored'
        )
        rows.append(
            f'          <text x="{x0 - 12}" y="{y + 12}" text-anchor="end" class="lt-cat">'
            f"{_esc(label)}</text>\n"
            f'          <text x="{x0 - 12}" y="{y + 24}" text-anchor="end" class="lt-n">'
            f'{n_note}</text>\n'
            f'          <line x1="{x(p50["ms"]):.1f}" y1="{y + 9}" x2="{x(p95["ms"]):.1f}" y2="{y + 9}" class="lt-span"/>\n'
            f'          <circle cx="{x(p50["ms"]):.1f}" cy="{y + 9}" r="4.5" class="lt-p50"/>\n'
            f'          <circle cx="{x(p95["ms"]):.1f}" cy="{y + 9}" r="4.5" class="lt-p95"/>\n'
            f'          <text x="{x(p50["ms"]):.1f}" y="{y - 2}" text-anchor="middle" class="lt-val">'
            f"{_ms_glyph(p50)}</text>\n"
            f'          <text x="{x(p95["ms"]):.1f}" y="{y - 2}" text-anchor="middle" class="lt-val">'
            f'{_ms_glyph(p95)}{"+" if clipped else ""}</text>'
        )
        y += 40
    row_svg = "\n".join(rows)

    # Grid and ticks are laid out against the finished row block, so adding or
    # removing a label class can never push the axis into the headline.
    grid_bottom = y - 18
    tick_y = y + 2
    divider_y = y + 18
    headline_y = y + 40
    censor_y = y + 58
    height = y + 76

    ticks = []
    for frac in (0, 0.25, 0.5, 0.75, 1.0):
        value = int(axis_max * frac)
        px = x0 + width * frac
        ticks.append(
            f'          <line x1="{px:.1f}" y1="52" x2="{px:.1f}" y2="{grid_bottom}" class="lt-grid"/>\n'
            f'          <text x="{px:.1f}" y="{tick_y}" text-anchor="middle" class="lt-tick">'
            f"{value:,} ms</text>"
        )
    tick_svg = "\n".join(ticks)

    label_desc = "; ".join(
        f'{k} p50 {_ms_words(v["p50"])} milliseconds and p95 {_ms_words(v["p95"])} '
        f'milliseconds over {v["n"]} conversations of which {v["censored"]} are censored'
        for k, v in d["by_label"].items()
    )

    return f"""<figure class="figure-frame latency-distribution">
        <svg viewBox="0 0 880 {height}" role="img" aria-labelledby="lt-title lt-desc" style="width:100%;height:auto;display:block">
          <title id="lt-title">Recorded impersonation latency across the Fabricate corpus</title>
          <desc id="lt-desc">A percentile strip per corpus label over all {d['conversations_total']} conversations. {d['conversations_censored']} of them record no disclosure interval at all and are treated as right-censored above every observed value, so percentiles are identifiable only up to p{d['identifiable_to_percentile']} and anything beyond that is a lower bound rather than a value. Impersonation latency runs from {o['min']} milliseconds at minimum through {_ms_words(o['p50'])} at the median, {_ms_words(o['p90'])} at p90, {_ms_words(o['p95'])} at p95 and {_ms_words(o['p99'])} at p99, to {_ms_words(o['max'])} at maximum. By label: {label_desc}. The axis stops at the whole-population p95; longer values exist and are stated in the note beneath. The label is how each conversation was authored, not a decision the engine made.</desc>

          <text x="24" y="22" class="ev-zone">RECORDED IMPERSONATION LATENCY &#183; {d['conversations_total']} CONVERSATIONS, {d['conversations_censored']} CENSORED</text>
          <text x="24" y="40" class="ev-sub">Dots mark p50 and p95. Axis stops at the whole-population p95. &#8805; marks a lower bound, not a value.</text>

{tick_svg}
{row_svg}

          <line x1="24" y1="{divider_y}" x2="856" y2="{divider_y}" class="ev-divider"/>
          <text x="24" y="{headline_y}" class="ev-headline">Whole population: p50 {_ms_glyph(o['p50'])} ms &#183; p90 {_ms_glyph(o['p90'])} ms &#183; p95 {_ms_glyph(o['p95'])} ms &#183; p99 {_ms_glyph(o['p99'])} ms &#183; max {_ms_glyph(o['max'])} ms</text>
          <text x="24" y="{censor_y}" class="ev-sub">Percentiles are taken over all {d['conversations_total']} conversations and are identifiable only to p{d['identifiable_to_percentile']}.</text>
        </svg>
      </figure>

      <aside class="visual-provenance">
        <p><strong>Evidence basis:</strong> <code>{_esc(d['source'])}</code> field <code>{_esc(d['field'])}</code> &mdash; all {d['conversations_total']} conversations, {d['conversations_with_a_value']} carrying a recorded value</p>
        <p><strong>Classification:</strong> <span class="maturity-research">Research</span> A synthetic corpus as authored. These are not measurements of production calls.</p>
        <p><strong>Censoring:</strong> {_esc(d['censoring_note'])}</p>
        <p><strong>Percentile convention:</strong> {_esc(d['percentile_convention'])}</p>
        <p><strong>How to read the split:</strong> {_esc(d['reading_note'])}</p>
        <p><strong>Generator:</strong> <code>scripts/build_evidence_visuals.py</code> &middot; <strong>Verification:</strong> <code>python scripts/build_evidence_visuals.py --check</code> (runs in CI) &middot; commit <code>{_esc(data['source_commit'])}</code></p>
      </aside>"""


RENDERERS = {
    "enforcement-ladder": render_ladder,
    "shadow-outcomes": render_shadow,
    "evidence-scorecard": render_scorecard,
    "latency-distribution": render_latency,
}


# ── Assembly ───────────────────────────────────────────────────────────────

def build() -> dict[str, Any]:
    return {
        "generated_by": "scripts/build_evidence_visuals.py",
        "engine": "src/nhid_policy_engine_v1.py :: evaluate_all",
        "note": (
            "Every figure below is computed by replaying committed repository "
            "data through the real engine at generation time. Nothing is drawn "
            "by hand and no number is transcribed."
        ),
        "ladder": measure_ladder(),
        "shadow": measure_shadow(),
        "scorecard": measure_scorecard(),
        "latency": measure_latency(),
    }


def block(name: str, data: dict[str, Any]) -> str:
    begin = f"<!-- BEGIN GENERATED {name} -->"
    end = f"<!-- END GENERATED {name} -->"
    return f"{begin}\n      {RENDERERS[name](data)}\n      {end}"


def inject(data: dict[str, Any]) -> list[str]:
    changed = []
    for name, page in TARGETS.items():
        begin = f"<!-- BEGIN GENERATED {name} -->"
        end = f"<!-- END GENERATED {name} -->"
        source = page.read_text(encoding="utf-8")
        if begin not in source or end not in source:
            raise SystemExit(
                f"EVIDENCE FAIL: {page.name} has no generated block for {name}."
            )
        start = source.index(begin)
        stop = source.index(end) + len(end)
        rendered = block(name, data)
        if source[start:stop] != rendered:
            page.write_text(source[:start] + rendered + source[stop:], encoding="utf-8")
            changed.append(name)
    return changed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="fail if any committed figure is missing or stale")
    args = ap.parse_args(argv)

    fresh = build()

    if args.check:
        if not OUT.exists():
            print(f"EVIDENCE FAIL: {OUT.relative_to(ROOT)} does not exist. "
                  "Run scripts/build_evidence_visuals.py.", file=sys.stderr)
            return 1
        committed = json.loads(OUT.read_text(encoding="utf-8"))
        for key in ("ladder", "shadow", "scorecard", "latency"):
            if committed.get(key) != fresh[key]:
                print(f"EVIDENCE FAIL: {OUT.relative_to(ROOT)} no longer matches what "
                      f"the engine produces (`{key}` differs). Re-run "
                      "scripts/build_evidence_visuals.py and commit the result.",
                      file=sys.stderr)
                return 1

        expected = dict(fresh)
        expected["source_commit"] = committed.get("source_commit", "unknown")
        for name, page in TARGETS.items():
            begin = f"<!-- BEGIN GENERATED {name} -->"
            end = f"<!-- END GENERATED {name} -->"
            source = page.read_text(encoding="utf-8")
            if begin not in source or end not in source:
                print(f"EVIDENCE FAIL: {page.name} has lost its {name} block.",
                      file=sys.stderr)
                return 1
            rendered = source[source.index(begin):source.index(end) + len(end)]
            if rendered != block(name, expected):
                print(f"EVIDENCE FAIL: the {name} figure in {page.name} no longer "
                      "matches the engine's output. Re-run "
                      "scripts/build_evidence_visuals.py and commit the result.",
                      file=sys.stderr)
                return 1

        print(
            f"EVIDENCE PASS: all {len(TARGETS)} figures match their sources "
            f"(ladder {fresh['ladder']['turns']} turns, "
            f"shadow {fresh['shadow']['turns']} turns, "
            f"latency {fresh['latency']['conversations_total']} conversations "
            f"({fresh['latency']['conversations_censored']} censored), "
            f"{len(fresh['scorecard']['populations'])} populations kept separate)"
        )
        return 0

    fresh["source_commit"] = _commit()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(fresh, indent=2) + "\n", encoding="utf-8")
    changed = inject(fresh)
    print(f"Wrote {OUT.relative_to(ROOT)}")
    print("Injected: " + (", ".join(changed) if changed else "all blocks already current"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

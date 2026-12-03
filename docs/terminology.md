# NHID-Clinical — Terminology

**Status:** terminology reference · **Added:** 2026-07-18 · CC BY 4.0

> The controlled vocabulary for describing NHID-Clinical consistently across
> the specification, playbook, website, and external communications. Pairs
> with [positioning.md](positioning.md) (the category) and
> [claim-boundaries.md](claim-boundaries.md) (what may be claimed).

---

## Preferred vs. deprecated terms

| Use | Not | Why |
| :-- | :-- | :-- |
| **non-human actor**, **AI-operated system**, **delegated AI agent** | autonomous AI, autonomous agent | "Autonomous" implies independent goal-pursuit and planning; healthcare deployments retain human oversight and mixed authority. The actual problem is a machine actor acting for an organization *without a human present in the interaction*. |
| **operational AI governance framework** | AI governance framework (unqualified), healthcare AI governance framework | Unqualified "AI governance" implies model validation, bias, and clinical-safety governance — all out of scope. "Operational" scopes it to deployment-time conduct, identity, and audit. |
| **non-human-actor identity and delegated-authorization protocol** (for the lower layer) | identity layer (unqualified), trust infrastructure, control plane | The lower layer is a protocol with prior art, not general identity infrastructure. "Trust infrastructure" / "control plane" imply production-grade federation and enforcement not yet built. |
| **mapped to** / **aligns with** / **can support** (standards) | compliant with, certified, required by | NHID-Clinical maps to external frameworks; it is not certified against any and mandated by none. Reproduce the framework's existing "mapped, not certified" discipline. |
| **voluntary open proposal with standards-oriented artifacts** / **input to a work item** | emerging standard, standards candidate, the standard | "Emerging standard" implies multi-stakeholder convergence and competing implementations already underway. Not yet true. |
| **reference implementation** | production system, deployed infrastructure | The engine and NHID-Auth v2 are reference code. Revocation is durable within a deployment but does not propagate across organizations; trust anchors are static with no discovery; key custody is demo-grade. |
| **cross-organizational** | cross-domain (alone) | "Cross-organizational" names the actual boundary — between two organizations that do not jointly control a trust domain. |

## The two layers

- **Governance layer** — the transparency and accountability controls on the
  interaction: identity disclosure (IDG-01), pre-data-exchange sequencing
  (PDX-01), deceptive-behavior check (DBC-01), escalation (EIT-01), audit
  trail (ATR-01), and the Conformance Test Suite (CTS). Native category: operational AI governance / agent
  governance. Present with governance/compliance vocabulary.
- **Identity / security layer** — NHID-Auth v2: the cryptographic
  non-human-actor identity and scoped-delegation mechanism. Native category:
  non-human identity governance / AI security. Present with protocol/security
  vocabulary to a security-engineering audience.

## Core concepts

- **Legal hold** — a session whose audit events must not be pruned, whatever their
  age, until the hold is released (`AuditStore.place_hold`, `POST` and `DELETE
  /v1/audit/hold/{session_id}`). Placing and releasing it are signed `LEGAL_HOLD`
  events in that session's chain, so the hold is evidence too. It sits on top of
  the retention period (`AUDIT_RETENTION_DAYS`, six years by default,
  `src/audit_retention.py`). Detail inside ATR-01, not a control.

- **Record reference** — which member, claim or authorization a call turn named or
  released, written as a keyed hash: HMAC-SHA256 under the payer's own key over
  `"<kind>:<normalized id>"` (`src/record_ref.py`), with a `disposition` of `asked`
  (named, nothing released) or `released`. It answers "whose record went to this
  caller?" without the identifier ever entering a trace, an ATR-01 event or a FHIR
  bundle; only the payer, holding the key, can recompute it
  (`scripts/record_lookup.py`). **Pseudonymous, not de-identified**: a value derived
  from an identifier is not a 45 CFR 164.514(c) re-identification code, so treat it
  as PHI. Off until the payer sets `NHID_RECORD_REF_KEY_B64`; there is no unkeyed
  fallback. Detail inside ATR-01, not a control.

- **Impersonation Latency** — the elapsed time between interaction start and the
  point at which a non-human actor discloses its non-human identity to the human
  recipient. Reported in seconds and in conversational turns, with turns as the
  normative unit (`IL = 0` turns means disclosure preceded any data request).

  Written `IL₀` where the conformant target needs one token: `IL₀ :⟺ IL(turns) = 0`.
  That is shorthand for a value this project already publishes, not a new metric, and
  normative text keeps the long form. It carries one property worth stating — `IL₀ ⟹ E = 0`,
  where `E` is Pre-Disclosure PHI Exposure — because a disclosure on the first turn has no
  turn before it to have exposed anything on. See the technical specification §2.4 for the
  turn-granularity limit on that implication.

  The term is deliberate and retained: the window it names is the interval during
  which a human recipient may reasonably believe they are talking to another
  human. Naming that window is the point.

  What the metric **does not** establish, stated explicitly because the name
  invites the opposite reading:

  - It does **not** determine that impersonation occurred.
  - It does **not** establish intent, malicious or otherwise.
  - It does **not** detect an impersonator, and NHID-Clinical performs no
    voice, acoustic or signal analysis of any kind.
  - It does **not** prevent impersonation.
  - It does **not** establish authentication or authorization. A disclosed
    agent may still be unauthorized; an undisclosed one may be perfectly
    authorized.

  Impersonation Latency measures disclosure timing. Everything else about the
  caller is a separate question answered — or not answered — by other controls.

  **Measurement validity:** disclosure is observed through a transcript, so a
  reported Impersonation Latency is only as accurate as the transcription path
  that produced it. See the ASR dependency in
  [scope-boundary-fairness-clinical.md](scope-boundary-fairness-clinical.md).

  **Verbal channel only.** A separate *notification latency* (connect to a rendered
  notice on the representative's screen) is a CANDIDATE measure for a non-verbal
  disclosure channel. It is reported beside Impersonation Latency, never merged with it,
  and does not redefine it. See
  [proposals/verification-and-nonverbal-disclosure.md](proposals/verification-and-nonverbal-disclosure.md).
- **Delegated authority / delegation** — a provider organization granting a
  non-human actor scoped authority to act on its behalf, expressed as a
  signed, NPI-anchored, expiring, revocable object.
- **Scope attenuation (monotonic narrowing)** — the safety property of the
  delegation chain: each hop may only restrict, never expand, the authority
  it received, as checked by the verifier at evaluation time. A compromised
  middle hop cannot grant itself authority the provider never gave. Say
  "checked/enforced by the verifier," not "structurally enforced" — the
  latter implies a cryptographic guarantee where the reference implementation
  performs application-layer checks.
- **Agent passport** — the presented credential: a delegation plus the
  provider's signature and the agent's co-signature (NHID-Auth v2 reference
  object).
- **Per-interaction binding** — binding a delegation to a specific call
  (its `call_sid`), so a valid credential replayed from a different
  interaction fails verification. Requires a `call_sid` in the delegation
  *and* one supplied by the verifier; the `nonce` field is derived from
  the delegation's own signed fields and is not what provides this.
- **Proof of possession** — answering a verifier-issued challenge with the
  delegated agent key (`PresentationProof`), which is what distinguishes
  the party holding the key from a party holding captured credential bytes.
  The passport's own agent co-signature covers static data and cannot.
- **Call Authorization Score (CAS)** — **withdrawn.** A per-interaction
  composite score bucketed into "Verified Trust" / "Conditional Trust" tiers.
  Removed in the v1.3 scope corrections: it blended unlike denominators, nothing
  in the repository produced its inputs, and the tier names asserted a rating
  this project does not issue. **There is no successor score under any name.**
  Do not reintroduce the term except to say it is withdrawn.
- **Conformance / conformance testing** — evaluation of an interaction
  against the controls by a deterministic engine (same inputs → identical
  outputs), which is what makes a conformance claim checkable rather than
  attested.
- **Disclosure** — a non-human actor stating, before protected data is
  exchanged, that it is an automated/AI system.

## Control identifiers (governance layer)

| ID | Name | Requirement (one line) |
| :-- | :-- | :-- |
| **IDG-01** | Identity Disclosure Gate | Disclose non-human identity before any PHI exchange. A disclosure counts only if it was heard; one cut off by the counterparty before the identity statement played must be repeated. |
| **PDX-01** | Pre-Data Exchange Gate | No protected data until identity is disclosed. |
| **DBC-01** | Deceptive Behavior Check | No claim of human status or licensed-professional standing. Evaluated on the agent's own identity assertion text. Acoustic-artifact detection was withdrawn in v1.3.2 — it read a field the agent supplied about itself. |
| **EIT-01** | Escalation Implementation Test | A clear human-handoff path, honored on request. |
| **ATR-01** | Audit Trail | Every interaction produces a machine-readable trace. |

## Category words — quick reference

- **Correct umbrella:** operational AI governance framework.
- **Correct for the lower layer (security audience):** non-human-actor
  identity and delegated-authorization protocol / delegation scheme.
- **Correct for the repository:** reference architecture (applies to the
  repo, not to the playbook, which is an implementation guide).
- **Correct current standing:** a voluntary open proposal with standards-oriented artifacts; input to a potential work item. Not a standard, not a standards candidate in the sense of an opened standards-body process (`claim-boundaries.md`).
- **Refuse:** autonomous · emerging standard · universal/general identity
  layer · control plane · trust infrastructure · general healthcare AI
  governance · compliant/certified (unless an actual certification exists).

---

CC BY 4.0 · Brianna Baynard · NIST-2025-0035-0026 — a public comment, not a
NIST endorsement, adoption, or certification.

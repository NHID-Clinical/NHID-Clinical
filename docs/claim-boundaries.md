# NHID-Clinical — Claim Boundaries

**Status:** claim-discipline reference · **Added:** 2026-07-18 · CC BY 4.0

> What NHID-Clinical may and may not claim about itself, so every artifact —
> spec, playbook, site, deck, comment letter — stays inside the same
> defensible line. Pairs with [positioning.md](positioning.md) and
> [terminology.md](terminology.md). Modeled on the discipline already applied
> in the manuscript consistency audit and the
> [scope boundary](scope-boundary-fairness-clinical.md).

---

## Stage

NHID-Clinical's stage is stated, never implied, and moves only on the evidence listed.
Recorded in `docs/MASTER-KNOWLEDGE-ARCHIVE.md` §19.25.

| Stage | Evidence required to claim it | May say | Must not say |
| :-- | :-- | :-- | :-- |
| **Research** *(current)* | The open reference implementation and its tests | "independent research project and reference implementation"; "pre-launch"; "a Tier 0 shadow pilot is available"; "an open reference implementation with a commercial product in development" | anything below this row |
| **Pilot-ready** | A pilot offer, the offline Tier 0 kit with `--share-safe`, and the security baseline (#443–#446) in place, reviewed by counsel for the HIPAA framing | "pilot-ready"; "running a pilot takes no data off your machine" (true of the Tier 0 kit only) | that any organization is piloting |
| **Piloting** | A named organization's written consent to be named | "piloting with <organization>" (only with that consent), or "piloting with a payer" without the name | adoption, deployment, results beyond what the pilot measured |
| **Deployed** | Production use, with evidence on file | "deployed at <organization>" (with consent) | anything listed under [Claims to make / claims to avoid](#claims-to-make--claims-to-avoid) without evidence |

Moving up a stage changes what may be said about adoption and use. It never relaxes the
"claims to avoid" list below, and a performance figure always names the corpus it was
measured on.

## In scope / out of scope

**In scope — what NHID-Clinical governs.**

- AI-caller / non-human-actor **disclosure** on the interaction (IDG-01,
  DBC-01).
- **Sequencing** of protected-data exchange behind disclosure (PDX-01).
- **Delegated authority**: verifiable, NPI-anchored, scoped, expiring,
  revocable authorization to represent a provider organization (NHID-Auth
  v2), evaluated in the policy path by **DLG-01** when a deployment opts in.
  With `require_call_verification`, DLG-01 also requires a VER-01 `pass` for the
  presented delegation, produced by the payer's own verifier. The verifier
  (`src/call_verification.py`) is a prototype with no telephony or API route.
- **Scope enforcement** via monotonic narrowing across delegation hops,
  checked by the verifier at evaluation time (application-layer enforcement,
  not a cryptographic guarantee on its own). A verified scope additionally
  constrains PDX-01: a delegation for eligibility does not authorize
  requesting a claim number.
- **Escalation** to a human (EIT-01).
- **Accountability and audit evidence** (ATR-01, FHIR AuditEvent).
- **Conformance testing** of the above (deterministic engine + CTS).

**What DLG-01 does and does not establish.** State all four of these together
or none of them:

1. It is **opt-in**. Without a `DelegationContext` the control is not
   evaluated and the engine behaves exactly as it did before. Do not describe
   delegated authority as verified "by default", "always", or "on every call".
2. It verifies a delegation against a **trust anchor the deploying
   organization configured itself**. There is no directory, registry, or
   discovery service. NHID-Clinical does not vouch for any provider key; it
   checks signatures against keys the deployer already chose to trust.
   An NPI with no configured anchor is refused, not accepted.
3. The NPI is **format-validated and cryptographically bound** to the
   delegation. It is **not verified against NPPES** or any external source.
   A well-formed NPI in a delegation signed by a trusted key means that key's
   holder asserted it — nothing more.
4. Enforcement covers **what the agent asked for on the interaction**, drawn
   from speech patterns and declared `phi_accessed` fields. It is not a
   database-layer or API-layer authorization control, and it does not prevent
   an agent from obtaining data by some path the interaction does not reveal.

**What the `nhid-agent` authorization extension object does and does not
establish.** State all four of these together or none of them.

`src/udap_agent_extension.py` builds a sibling object to HL7 UDAP's
`hl7-b2b`, for the gap where UDAP names a non-human requestor but gives it no
identifier, no role and no evidence of delegated authority.

1. It is a **carrier, not a control**. It transports a delegation claim into
   an OAuth token request so the receiving side has something to check. Point
   4 above still holds without qualification: NHID is **not** a
   database-layer or API-layer authorization control, and nothing about this
   object makes it one. A payer's authorization decision stays the payer's.
2. It is **not trusted on its own**, by construction. `verify_extension`
   verifies the signed `AgentPassport` first and then requires every field of
   the object to agree with it; a field that disagrees is a failure, never a
   fallback. Every field is derived from the delegation, so no field escapes
   that comparison.
3. It carries **no UDAP, HL7 or trust-community standing**. UDAP's own text
   permits additional authorization extension objects, and this uses that
   permission. It has not been balloted, reviewed, registered or accepted by
   HL7, UDAP.org, any trust community or any payer. Do not write
   "UDAP-conformant", "HL7-aligned", "UDAP extension" without "proposed", or
   anything implying registration.
4. It has **no adopters, evaluations or pilots**. CMS-0057-F's 1 January 2027
   Prior Authorization API deadline is a fact about the regulation and may be
   cited as one. It is not evidence that anyone is looking at this object, and
   the two must never appear in a sentence that lets a reader infer they are
   connected.

**Out of scope — what NHID-Clinical does not govern.**

- The **AI model** itself: accuracy, bias, drift, training data.
- **Clinical safety** or validity of the agent's answers.
- **Model quality** or output correctness of any kind.
- **Fairness, equity**, or adverse-event surveillance.
- **Patient identity** (that is MPI territory) and **data-exchange
  standardization** (that is FHIR territory).

The line: NHID-Clinical scores **observable conduct at the interaction
boundary**, never model internals and never model outputs.

**Deployment caveat — audit artifacts may carry regulated data.** ATR-01
traces can contain PHI or other regulated healthcare context depending on
implementation. The framework does not define how that record is protected;
deployments must set retention, access-control, encryption, and privacy
obligations per organizational policy and applicable regulation, and route
business-associate and data-flow questions to counsel. State this proactively
— it signals maturity to a healthcare security reviewer, who expects the
question.

## Claims to make / claims to avoid

| Make (defensible) | Avoid (overclaim) |
| :-- | :-- |
| "A proposed authorization extension object for the slot UDAP leaves open for additional objects." | "A UDAP extension" / "UDAP-conformant" / "HL7-aligned" (implies standing nobody granted) |
| "UDAP's `hl7-b2b` omits `subject_id` for non-human requestors — quoting the IG." | "UDAP has no AI governance" (a broader claim than the quote supports) |
| "CMS-0057-F requires a Prior Authorization API by 1 Jan 2027." | Any phrasing where that date reads as a deadline *for adopting this* |
| "An operational AI governance framework for disclosed non-human actors under delegated authority across healthcare organizational boundaries." | "A healthcare AI governance framework." (implies model/bias/clinical governance) |
| "Governs the moment a non-human actor crosses an organizational boundary." | "Governs healthcare AI." / "Governs autonomous AI." |
| "A non-human-actor identity and delegated-authorization protocol (reference implementation)." | "A universal identity layer." / "Trust infrastructure." / "A control plane." |
| "A healthcare-specific delegation scheme aligned with emerging authenticated-delegation approaches, composable with SPIFFE/OAuth-style stacks." | "A profile of authenticated delegation" (implies an adopted base standard) · "We invented delegated authority / agent identity / scope attenuation." |
| "Mapped to NIST AI RMF and ISO/IEC 42001; designed to support the disclosure obligation described in EU AI Act Article 50(1)." | "Compliant with / certified against" any of them. |
| "A voluntary open proposal with standards-oriented artifacts." | "An emerging standard." / "The standard for AI agents in healthcare." / "A standards candidate" (implies a formal standards process has started). |
| "Reference implementation; revocation is durable **within a deployment** but does not propagate across organizations; key custody, rotation and federation are documented but not built." | "Production-ready." / "Enterprise infrastructure." |
| "Impersonation Latency is measured on recorded traffic; the framework does not detect covert agents." | "Detects unauthorized/rogue AI callers." |
| "Delegation makes compromise scoped and revocable rather than unbounded." | "Prevents impersonation / fraud." |
| "The controls evaluate what an agent says about **itself** and **when** it exchanges data; they do not verify that any result the agent reports is true." | "Detects AI agents that lie." / "Catches hallucinated or fabricated results." |

## Maturity boundaries

State the layer's maturity honestly wherever it is discussed. Snapshots as of
this writing; adopt by version from current materials.

| Element | Standing |
| :-- | :-- |
| Governance-layer controls (IDG/PDX/DBC/EIT/ATR-01) + CTS | Reference implementation; deterministic engine with a passing test suite. Checkable today from recorded interactions. |
| ATR-01 tamper-evidence | **Detects modification and removal; is not cryptographically bound against an attacker with write access to the store.** The HMAC chain binds each event to its predecessor, so altering a payload, a timestamp or the ordering breaks it, and a *mid-chain* deletion breaks the link. A deletion from the **end** does not — the survivors still agree and nothing points at what is gone — so `verify_chain` compares against `audit_sessions.event_count`, a counter `write_event` maintains. That counter lives in the same SQLite file as the events, so two coordinated edits defeat it: **tampering costs more, it is not prevented.** A deployment needing a real guarantee must anchor the count outside the file — append-only or WORM storage, a signed periodic checkpoint, or replication to a system the calling agent cannot write to. Asserted in `tests/test_audit_store.py::test_the_anchor_shares_a_file_with_what_it_describes`. **Optional external anchor (added 2026-11-01):** `AuditStore(anchor=FileAuditAnchor(...))` appends a signed, hash-chained checkpoint to a separate file after every write, and `verify_chain` checks the database against it (`tests/test_audit_anchor.py`). Tampering then needs write access to two places **and** the anchor key. It is still not a guarantee: whoever holds the anchor key and can rewrite the anchor file can forge it, and truncating the anchor and the database consistently is not detected unless the anchor is on append-only storage or its `head()` is witnessed elsewhere. Both are deployment work, not implemented here. The `/v1/audit/*` routes require the anchor in staging and production. |
| ATR-01 under infrastructure failure | **An unreadable store is a verification failure, not a pass.** `verify_chain` previously returned `(True, None)` when it could not read the database at all, so deleting the audit log — the cleanest attack on one — produced a passing integrity check indistinguishable from an empty session. Reads now raise `AuditStoreUnavailable` and verification reports `ERR_AUDIT_STORE_UNREADABLE`. |
| Audit signing key | **An ephemeral key makes a correct trail read as tampered.** Events are HMAC-signed; `src/config.py` requires `AUDIT_SECRET_KEY_B64` in production but generates a per-process key otherwise, so in any other mode a restart invalidates every signature already on disk and `verify_chain` reports failures that look exactly like an attack. Both sites now log a warning naming that consequence. |
| Call Authorization Score | **Withdrawn.** The module, the badge generator and their tests are deleted. No successor score under any name. See below. |
| `IL₀` notation | **Notation, not a metric and not a certification.** `IL₀ :⟺ IL(turns) = 0` is shorthand for the conformant target this project already publishes; it renames nothing and adds no quantity. Its one property, `IL₀ ⟹ E = 0`, follows from the definitions of the turn form and Pre-Disclosure PHI Exposure and is verified against the implementation, including the two edges that bound it: it holds at turn granularity only, and an interrupted turn-0 disclosure does not satisfy it. Priority over the identifiability limit `p_max` is **not** claimed — no literature survey was done. |
| NHID-Auth v2 (delegation, scope, passports, per-call binding) | Working reference *primitive*, not deployed *infrastructure*. Demonstrable end-to-end today: Ed25519 keypairs, an `AgentPassport` carrying a **dual-signed** delegation (provider signature *and* agent signature, both verified), NPI-bound authority on the root delegation, scope with monotonic narrowing across hops, TTL expiry, per-hop `call_sid` binding, `kid` for key rotation, and an optional `PresentationProof` proving possession at presentation — `python examples/issue_and_verify.py` runs the issue-and-verify path, and `tests/test_dlg01_delegated_authority.py` holds it to **48 test functions, which pytest collects as 51 cases** (parametrization makes the two differ, so both are stated rather than leaving a bare number for a reader to interpret) covering forged signatures, expiry, revocation, unknown NPI, wrong call binding, scope widening, empty-scope narrowing and possession failures. `experiments/call_bind/` runs the same ground as a 14-case receiver-side matrix. **Three documented properties were not implemented until 2026-10-21** — chain call binding, durable revocation reaching DLG-01, and possession at presentation — each found by audit and each now pinned by a test that failed before the fix. |
| Revocation | **Durable within a deployment, not across organizations.** `POST /v1/identity/revoke-passport` writes to a persistent SQLite `revoked_delegations` table (`nhid_event_store.record_revocation`), and `POST /v1/identity/verify-passport` checks it (`nhid_event_store.is_delegation_revoked`), so a revocation survives restarts and stateless invocations. Three limits are load-bearing and must be stated with it: (a) the **policy engine performs no I/O**, so `evaluate_dlg01` consults a `DelegationContext.revocation_checker` the deployment injects — typically `nhid_event_store.is_delegation_revoked`; a deployment that injects none gets only whatever in-memory state its manager holds, **which on the manager DLG-01 constructs itself is none**; (b) the hosted **v1** verify path **falls back to the library-only check** if the store is unreachable, while `/v2/identity/verify-passport` returns 503 instead, because an unreachable store means the question cannot be answered; (c) **no cross-organizational propagation** — that needs a counterparty, not code. Not production-grade. **Corrected 2026-10-21:** limit (a) previously read "an embedding deployment wires the durable store in itself" and named no mechanism, because none existed — DLG-01 honoured no revocation at all on its default path. |
| Synthetic evaluation corpora and the figures replayed from them | **Research component**, not a product capability and not operational performance. The Fabricate and Tonic corpora are authored, not observed; a detection rate measured over them says what the engine does to those files, not how any deployment behaves. Report them with the corpus named and the denominator attached. |
| Key custody / per-tenant isolation | Documented production path; not built. No key persistence, no PEM serialization, no KMS or HSM integration anywhere in `src/` or `functions/` — keys exist only as in-process objects. *(This row is about custody of signing keys. Tenant scoping of the reference API's own data is the "API tenant scoping and key rotation" row below; it changes nothing here.)* |
| Key rotation | **Expressible, not operable.** `Delegation.kid` names which provider key signed a delegation and `StaticTrustAnchorResolver` resolves `(npi, kid)`, so a provider can be mid-rotation with both keys registered — which is what makes a rotated key distinguishable from a forgery. What does not exist is any way to *distribute* a rotated key: there is no JWKS endpoint, no registry, no `.well-known` discovery. Anchors are exchanged out of band and configured by hand. |
| API tenant scoping and key rotation (reference API) | **Implemented in the reference API; not a key-custody system.** Each API key authenticates as one tenant (`NHID_API_KEYS`, stored as SHA-256 hashes), and audit export and verification (`/v1/audit/*`), attestation lookup (`/v1/attest/verify`) and payer screening (`/v1/payer/screen`) see only the caller's tenant; another tenant's reference reads as not found. A tenant may hold up to four API keys at once, so a key can be rotated without downtime, and the audit event and anchor signing keys rotate by keeping retired keys for verification only (`AUDIT_SECRET_KEYS_RETIRED_B64`, `AUDIT_ANCHOR_KEYS_RETIRED_B64`); each event and checkpoint records which key signed it. Staging and production refuse to start with any of these settings missing (`src/preflight.py`). Keys still live in environment variables: no KMS or HSM, no automatic rotation schedule, and the **provider delegation key** row above is unchanged. Asserted in `tests/test_tenant_scope_rotation_preflight.py`. |
| Purpose and neighbouring products (`docs/positioning.md`, `docs/validation/competitive-landscape.md`) | **May say:** "built around one decision a payer makes on every AI call: may this agent receive this patient's information?", "knowing a patient's details isn't permission to hear them", "complements caller detection", and name a product only with its own announcement linked and its figures labelled vendor-reported. Say "when the provider has issued a signed delegation" wherever authority checking is described, because DLG-01 is opt-in. **Must not say** that NHID-Clinical "replaces", "beats" or "is better than" a named product, that it is "the only" answer, or that any named company has evaluated, partnered with or uses it. |
| Rules for AI callers to payers (`docs/validation/ai-caller-rules.md`) | **May say:** "we found no federal rule, state law or industry standard written specifically for AI agents that call payers about patients (checked December 2026); HIPAA's general verification requirement, 45 CFR 164.514(h), still applies", and quote a payer's own public AI-caller policy with its link. **Must not say** "unregulated", "no rules apply", "the FCC requires AI callers to disclose" (FCC 24-84 is a proposal), or anything implying a named payer uses, has evaluated or endorses NHID-Clinical. |
| Audit retention and legal holds (`src/audit_retention.py`) | **May say:** "keeps audit evidence six years by default, with legal holds", "refuses to run in production without an explicit retention period", "the gate keeps every turn, refused ones included, when an audit store is configured" (`tests/test_audit_retention.py`). **Must not say** "HIPAA-compliant retention", "meets all retention requirements", or that six years is what HIPAA requires: HIPAA sets no period for raw audit logs; six years tracks 45 CFR 164.316(b)(2) documentation and the 45 CFR 160.414 enforcement window, and the covered entity sets its own schedule. |
| Record references in the audit trail (`src/record_ref.py`) | **May say:** "each call's audit evidence records which member, claim or authorization record was asked about or released, as a keyed reference the payer can look up, never the identifier itself" (`PHI_ACCESS_ATTEMPT` events, FHIR AuditEvent entities, `scripts/record_lookup.py`, `tests/test_record_ref.py`). Only for records the reference agent or an integrator names to the gate, and only with a key configured. **Must not say** "de-identified" or "anonymized" (a keyed hash of an identifier is pseudonymous and is PHI), "HIPAA-compliant audit trail", or that NHID records every record a payer's own systems access: it records what reaches the gate. Transcripts and text snippets in traces still carry what was said, identifiers included. |
| Tier 0 share-safe pack (`nhid pilot --share-safe`) | **May say:** "the share-safe pack carries no transcript text and no raw call identifiers, checked by a scan before it is released." Calls are named by keyed pseudonyms, the key and lookup table stay in a separate local directory, and the pack is released only if every text file passes a scan for transcript overlap, identifiers from the input, and SSN, date, phone and email patterns (`src/pilot_share_safe.py`, `tests/test_pilot_share_safe.py`). **Must not say** "de-identified", "HIPAA-compliant" or "contains no PHI, guaranteed": it is a pattern-and-overlap check that cannot recognise a name or an identifier matching no pattern, and the payer reviews `manifest.json` before sending. |
| Phone-audio robustness (`nhid audio-robustness`) | **Tooling exists; not yet measured with real speech engines.** It speaks the voice-stress corpus with a TTS engine, passes it through a simulated 300–3400 Hz, 8 kHz, μ-law phone channel, transcribes it, and reports detection next to the authored-text figures (`docs/validation/phone-audio-robustness.md`). Once run, a result is a tier-3 research measurement for one synthetic voice and one transcriber: never a headline rate, never evidence about real callers or a payer's phone system. Third-party fraud statistics may be quoted only as worded in `docs/validation/voice-fraud-statistics.md`, as context, never as a measurement of NHID-Clinical. |
| NPI validation | **Format, not identity.** `_validate_npi` checks ten digits. A Luhn check digit is available (`npi_check_digit_valid`, opt-in via `DelegationContext.require_npi_check_digit`) and is **off by default** — it catches transcription errors and invented identifiers, and is **not a security control**, since anyone can generate a Luhn-valid NPI. The only real check is the registry, and `src/npi_registry_validator.py` exists but is **wired to nothing**: no verification path calls it. A delegation naming a valid-looking NPI is evidence of nothing about who holds it; the trust anchor is what carries that weight. |
| Agent credential transport over a live call | **Not built, and the largest open question.** No adapter, HTTP handler or webhook carries a passport: `grep -rn 'passport' adapters/ app.py` returns nothing, and there is no SIP integration of any kind. `experiments/call_bind/` demonstrates the receiver-side mechanism on synthetic credentials over the existing webhook seam; the SIP-header arm is untested and blocked on a carrier path. **No payer or vendor has agreed to receive a credential at call setup**, so this layer currently solves a problem no counterparty has committed to accepting. |
| Trust-anchor resolution (NPI → public key) | **Local static resolution exists**: `src/trust_anchor.py` ships the `TrustAnchorResolver` Protocol and `StaticTrustAnchorResolver`, an in-memory mapping the deploying organization populates itself; an unresolvable NPI returns `None` and the caller must treat that as a verification failure. The engine makes **no network calls**, by design. |
| Registry / dynamic trust-anchor discovery | Future work; **does not exist**. No JWKS-backed or discovery resolver is implemented, and a shared registry would require a neutral operator. Static local resolution (row above) is not a registry and must not be described as one. |
| Federation / multi-hop authorization propagation automation | Open problem; documented direction, not a shipped capability. |
| Second independent implementation | Does not exist. This is the gating deficiency for standards-track credibility. |
| Large-scale production validation | Limited public evidence. The recommended first step remains a shadow pilot on the adopter's own traffic. |

## Standards posture

- NHID-Clinical is a **voluntary, open proposal** (CC BY 4.0), submitted as a
  **public comment** to a NIST RFI docket (**NIST-2025-0035-0026**). A public
  comment is **not** a NIST endorsement, adoption, or certification.
- Current honest label: **a voluntary open proposal with standards-oriented
  artifacts / input to a potential work item** — not an emerging standard, and
  not a "standards candidate" in the sense of an opened standards-body process.
- The `nhid-agent` authorization extension object (§3.3 of
  [nhid-auth-pki-and-oauth2-integration.md](nhid-auth-pki-and-oauth2-integration.md))
  sits one rung **below** that label: it is a proposal written against a
  documented extension point in a published IG, with a reference
  implementation and tests, and with no submission, ballot, registration or
  reviewer anywhere. Describe it as "a proposal", never as an extension
  *of* UDAP.
- On citing Internet-Drafts: a `draft-<surname>-` prefix means an
  **individual submission**, not a working-group document, and the IETF's own
  boilerplate says to cite a draft only as "work in progress". A draft that
  happens to agree with our architecture is corroboration from an independent
  party; it is not adoption, endorsement, or a standard.

- Gating step to strengthen the standards argument: a **second, independent
  implementation passing the conformance test suite**, plus published
  designs for registry/trust-resolution, revocation and key lifecycle, and
  federation composability.

## Audience-specific framing (same claims, different emphasis)

- **NIST / governance reviewers:** lead with the governance layer, the named
  risk (impersonation latency), the measurement methodology (shadow pilot),
  and the mappings. Strongest on RMF Map and Measure; be candid that
  institutional Govern (an accountable body behind the framework) is not yet
  in place.
- **Healthcare architecture boards:** lead with "sits beside FHIR / OAuth /
  IAM, replaces nothing," and the separately-adoptable layers (behavioral
  layer is near-zero-risk and checkable from call records; cryptographic
  layer is immature and deferrable).
- **Security engineers:** lead with the delegation *protocol*, acknowledge
  SPIFFE-delegation and general authenticated-delegation work as prior/
  parallel art, and disclose the gaps first (revocation durable per deployment
  but with no cross-organizational propagation, static trust anchors with no
  discovery, no second implementation, key lifecycle unspecified). Disclosed
  immaturity is forgiven; immaturity dressed as "infrastructure" is not.

---

## Maintainer / Reviewer Claims Control (v1.x)

This is the **authoritative pre-publish gate** for external claims — the
operational form of the tables above. It is a project governance control, not an
informal checklist: it exists to prevent uncontrolled external assertions.

> **Reviewer test.** *Could this claim be independently verified from repository
> artifacts (code, tests, docs) or public records (the NIST filing)?* If not, it
> does not ship.

**How to use.** Before any artifact goes out — spec, site copy, deck, comment
letter, README, social post — every external claim it makes MUST map to an
allowed row below (or a close paraphrase). If a claim matches a prohibited row,
or matches nothing here, **cut it or rewrite it to the nearest allowed form.**
When unsure, default to the weaker claim.

### Not allowed — the composite score is withdrawn

There is no Call Authorization Score. `src/nhid_cas.py`, the badge generator and
their tests were **deleted**. Nothing in this repository ever produced the
inputs a meaningful score would need (`hallucination_risk`,
`deepfake_risk_score`, `sip_attestation`, `oig_exclusion_match`,
`entity_match_rate`), so no real call could be scored, and the tier names
"Verified Trust" and "Conditional Trust" asserted a trust rating this project
does not issue.

Do not present a CAS score, a tier, a `badge_eligible` value, a conformance
badge, or **any successor composite score under another name**, on any public
page, in any published artifact, or in procurement material. A per-control
result stands on its own evidence or it does not stand; blending controls with
unlike denominators into one number is the thing that was withdrawn, not the
label on it. `tests/test_v132_scope_corrections.py` scans `src/` and fails if
the tier strings reappear.

### Allowed — with verifiable basis

| Claim | Verifiable basis |
| :-- | :-- |
| "An open **policy-and-evidence layer** for healthcare administrative AI voice interactions." *(anchor claim)* | `src/nhid_policy_engine_v1.py` + CTS + adapters + `src/fhir_audit_emitter.py` + `scripts/export_evidence_pack.py` |
| "**Implements enforcement behavior at the interaction boundary.**" | `PolicyAction` + `evaluate_all()` emit the action; CTS asserts `expected_policy_action` |
| "Runs **receiver-side** on inbound calls **or sender-side** in a vendor's own call path." | The engine evaluates observable conduct and is orientation-neutral: `evaluate_all(session, event)` takes no party argument. Say "supported by the engine, adapters and evidence export"; do **not** say a packaged sender-side product exists, and do not imply any vendor has deployed it. |
| "**Separates identity disclosure, authorization evaluation, enforcement decision, and evidence capture into distinct control stages.**" | `PolicyDecision` flow (IDG/PDX → decision → Enforcement Profile → ATR-01 / FHIR); `docs/enforcement-profile.md`. This staged separation is a core strength — it is not "a disclosure banner." |
| "A **deterministic, testable conformance model** (same inputs → identical output)." | `conformance/nhid_conformance_test_suite_v1.yaml` + `src/cts_runner.py`; passing unit suite |
| "Five controls (IDG/PDX/DBC/EIT/ATR-01) plus a documented **Enforcement Profile — not a sixth control.**" | `docs/enforcement-profile.md`; `evaluate_all` ladder |
| "Emits **FHIR AuditEvent** evidence for the interaction." | `src/fhir_audit_emitter.py`, `nhid_audit_export.py` |
| "**Mapped to** NIST AI RMF and ISO/IEC 42001; **designed to support** the EU AI Act Art. 50(1) disclosure obligation." | `regulatory-alignment.html` — mapping only |
| "Addresses an **underserved operational gap** in cross-organizational healthcare AI voice workflows." | Narrow scope; conservative, hedged |
| "A **voluntary open proposal with standards-oriented artifacts**; submitted a **public comment** to NIST (NIST-2025-0035-0026)." | Public comment ≠ endorsement or an opened standards process |
| "Revocation is **checked at verification**, and is **durable within a deployment** — a revoked delegation stays revoked across restarts and stateless invocations." | `nhid_event_store.record_revocation` / `is_delegation_revoked` (SQLite `revoked_delegations`), wired to `POST /v1/identity/revoke-passport` and checked by `POST /v1/identity/verify-passport` in `functions/handler.py`. **Always pair with:** it does **not** propagate across organizations; the policy engine does no I/O, so `evaluate_dlg01` sees only the in-memory lists its caller supplies; and the hosted verify path degrades to the library-only check if the store is unreachable. |
| "The agent passport is **dual-signed** — the provider signs the delegation and the agent counter-signs it, and verification requires both." | `src/agent_identity.py` — `signature_b64` and `agent_signature_b64` are both verified over the same payload (`verify_passport`); `tests/test_dlg01_delegated_authority.py::test_invalid_provider_signature_denies` and `::test_invalid_agent_signature_denies`. This proves the holder possesses the agent key; it is **not** a claim that impersonation is prevented. |
| "**Delegated authority is verified in the policy path (DLG-01) when a deployment opts in**, and the verified scope constrains the data boundary." | `evaluate_dlg01` + `evaluate_pdx01` in `src/nhid_policy_engine_v1.py`; `tests/test_dlg01_delegated_authority.py`. Always pair with the four limits stated in the in-scope section above. |
| "The **evidence pack is reproducible** and marks anything it could not generate as unavailable." | `scripts/export_evidence_pack.py` + `tests/test_export_evidence_pack.py`. It is not an attestation, audit opinion, or assurance engagement. |
| "A **bot-to-bot disclosure gate** exists for agent-to-agent contexts." | `evaluate_bot_to_bot()` — disclosure only, not mutual authorization |
| "A **reference payer-side AI** shows how a payer's own agent can apply the gate: it releases a claim status only after the gate verifies the caller's delegation." | `src/agent_to_agent.py`, `tests/test_agent_to_agent.py`, `docs/agent-to-agent-calls.md`. **Always pair with:** offline and deterministic, not a deployed agent; no payer runs it; record-level access (ACC-01) is not wired into the gate. |

### Prohibited — and why

| Claim | Why prohibited |
| :-- | :-- |
| "NHID is **a standard / the standard / an emerging standard / a standards candidate.**" | No adoption body, no accreditation, no second implementation, no opened standards-body process. |
| "**Provides authentication of AI agents.**" | Conflates identity declaration, credential verification, authorization, and enforcement. **Use instead:** *"NHID evaluates declared identity, authorization context, and interaction policy. It does not replace an underlying identity provider or cryptographic identity infrastructure."* |
| "**Nobody** is solving receiver-side enforcement." | False — runtime enforcement is actively researched. Say *"no widely adopted, standardized receiver-side model exists."* |
| "**Solved agent identity** / **prevents impersonation or fraud.**" | Too broad; NHID makes compromise scoped and revocable, it does not prevent it. |
| "**Production-ready** / enterprise infrastructure / a trust or control plane." | Reference primitive. Revocation does not cross organizational boundaries, trust anchors are static with no discovery, there is no registry, no federation, no key lifecycle, and no second implementation. |
| "**Compliant with / certified against** NIST / ISO / EU AI Act." | Mapping ≠ compliance ≠ certification. |
| "**Detects** unauthorized / rogue / covert AI callers." | Measures disclosure on recorded traffic; does not detect covert agents. |
| "**Detects deceptive agents**" without qualification. | DBC-01 covers *identity* deception — claiming human or licensed-professional status. It does **not** cover **outcome** deception: an agent that discloses honestly and then says "that's verified, you're all set" when the verification failed, errored, or was worked around passes all five controls. 22 scenarios in the voice-stress corpus exercise exactly this; they are excluded from DBC-01's denominator (adapter note 4) because they are not identity claims. This is the strongest candidate for a sixth control and is **not** claimed as covered today. |
| "A **universal identity layer** / a **healthcare AI governance framework.**" | Implies the model/bias/clinical scope NHID explicitly excludes. |
| "**Adopted by** [any payer / provider / vendor]." | Zero production adoption today. |

**Standing decision (do not reopen):** enforcement is documented as an
Enforcement Profile over the five controls, **not** an `ENF-01` sixth control —
the implementation already produces enforcement outcomes, so a sixth control
would duplicate them. See `docs/enforcement-profile.md`.

---

CC BY 4.0 · Brianna Baynard · NIST-2025-0035-0026 — a public comment, not a
NIST endorsement, adoption, or certification.

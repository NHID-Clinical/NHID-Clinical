# What rules exist for an AI agent that calls a payer about a patient

**Status:** evidence note · **Checked:** 2026-12-04 · CC BY 4.0

The question this answers: when an AI agent phones a health plan and asks for a
patient's eligibility or claim status, which rules are written for that caller? Each row
was checked against its primary source, or the closest one found.

- **Confirmed:** read in the primary source; use exactly the wording given.
- **Secondary only:** the substance was found only in secondary sources. Say so when
  quoting it, or check the primary source first.
- **Absent, not proven:** searched for and not found. Say "we found none", never "none
  exists".

**The finding:** no federal rule, state law or industry standard written specifically for
an AI agent calling a payer about a patient was found as of 2026-12-04. **That is not the
same as "no rules apply".** HIPAA's verification requirement applies to every requester,
and payers are writing their own policies. Quote these only as context about the
landscape, never as evidence of what NHID-Clinical does
([`../claim-boundaries.md`](../claim-boundaries.md)).

| Rule or policy | Verdict | Use exactly this | Source |
| :-- | :-- | :-- | :-- |
| HIPAA verification | **Confirmed** | "Before a disclosure, HIPAA requires a covered entity to 'verify the identity of a person requesting protected health information and the authority of any such person' when either is not known to it (45 CFR 164.514(h)(1)(i)). The rule does not mention automated or AI callers." | [eCFR, 45 CFR 164.514(h)](https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-E/section-164.514), read 2026-12-04 |
| FCC on AI voices | **Confirmed** (already in the Playbook §7.1) | "In February 2024 the FCC ruled that AI-generated voices are 'artificial' under the TCPA, so such calls need prior express consent. It is about calls to consumers, and it creates no disclosure standard." | FCC 24-17, CG Docket 23-362 ([FCC release](https://www.fcc.gov/document/fcc-makes-ai-generated-voices-robocalls-illegal)) |
| FCC proposed AI-call disclosure | **Secondary only** for its status | "In August 2024 the FCC proposed defining AI-generated calls and requiring callers to disclose them (FCC 24-84). As of late 2026, secondary sources report no order adopting it." Do not write "the FCC requires AI callers to disclose". | Proposal: [Federal Register 2024-19028](https://www.federalregister.gov/documents/2024/09/10/2024-19028/implications-of-artificial-intelligence-technologies-on-protecting-consumers-from-unwanted-robocalls). Status: secondary sources citing the Fall 2025 Unified Agenda ("Next Action Undetermined"); confirm on the FCC docket before stating it more strongly |
| State AI disclosure laws in health care | **Secondary only** for scope | "Texas (HB 149, TRAIGA, effective 1 January 2026) and California (AB 3030) require disclosure of AI use by health care providers to patients. Neither is written for an agent calling a payer." | Texas enrolled bill [HB00149F](https://capitol.texas.gov/tlodocs/89R/billtext/html/HB00149F.htm); California summaries. Read the section text before quoting either more closely |
| Industry standard for AI-agent identity on voice calls | **Absent, not proven** | "We found no CAQH CORE, HL7 or WEDI specification for verifying an AI agent's identity on a payer voice call." | Searches, 2026-12-04 |
| A payer that refuses AI callers | **Confirmed** | "Fidelis Care's provider call center policy says it is 'unable to accept calls from Artificial Intelligence (AI) entities or other automated systems to verify claim status, obtain remittance information, or respond to any other inquiries,' and that its representatives 'may only engage with a live person to verify PHI.'" | [Fidelis Care provider news, posted 7/3/2024](https://fideliscare.org/Provider?id=948), read 2026-12-04 |
| A payer that disconnects unauthenticated bots | **Confirmed in a repost** | "In April 2026 Cigna told providers it was 'seeing an increase in unapproved bot calls' reaching its provider service advocates 'without proper authentication', and that callers unable to give a tax ID, a call reason or a member ID would be disconnected." | Cigna provider notice, [reposted by Southwestern Health Resources, 20 Apr 2026](https://www.southwesternhealth.org/news/2026/04/20/cigna-healthcare-update-our-interactive-voice-response-ivr-phone-system); Cigna's own copy was not found |

## What NHID-Clinical does with this

Nothing here adds a control, an outcome or a guarantee. It shows where the existing ones
sit.

- **HIPAA verification.** The draft mapping of the controls to 164.514(h), prepared for
  counsel review, is in [`../production-readiness.md`](../production-readiness.md) §5:
  - IDG-01: the agent disclosed what it is;
  - DLG-01 (opt-in): a signed delegation bound to the call, with its scope;
  - PDX-01: no protected data before the checks pass;
  - ATR-01: the record of what was relied on.

  It is a mapping, not a compliance claim.
- **A payer that refuses all automated callers.** That is a payer's policy to keep.
  NHID-Clinical does not ask anyone to drop it. What the evidence adds is a record of
  which callers were refused and which record each one asked about
  (`PHI_ACCESS_ATTEMPT`, keyed record references, kept six years by default).
- **A gate on what a caller knows.** A tax ID, an NPI and a member ID are facts, and an
  impersonator can know them. NPIs are public in NPPES, and member IDs travel on cards
  and claims. Knowing them establishes neither identity nor authority
  ([`../payer-brief.md`](../payer-brief.md), "What a representative can actually verify today"). In NHID-Clinical,
  authority comes from DLG-01 scope, and PDX-01 denies the fields outside it.
- **The disclosure proposal.** If FCC 24-84 is adopted, IDG-01 already evaluates
  whether and when an agent disclosed it is not human. That says nothing about whether
  NHID-Clinical would satisfy the rule; only the final text can settle that.

## Before using any of this externally

- Name a payer only by quoting its own public notice, with the link. Never imply that a
  named payer uses, has evaluated or endorses NHID-Clinical.
- Keep "written for AI callers" exact. HIPAA's verification rule applies to these calls.
- Re-check the FCC 24-84 status and the Cigna notice's original source before a
  publication that rests on them.

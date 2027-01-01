# NHID-Clinical — U.S. regulatory watch for healthcare voice agents

**Snapshot:** 2027-01-01 · **Stage:** research · **Not legal advice, not a compliance certification**

NHID-Clinical asks whether a healthcare payer may disclose a patient's information to an AI agent acting for a provider. New laws create adjacent obligations; they do not replace the receiver-side authorization decision.

## Newly effective / operative developments

### California AB 1979 — healthcare AI and CMIA (Jan. 1, 2027)
Covered health facilities, clinics, physician offices and group practices must preserve licensed providers' independent professional judgment when care is informed by AI clinical decision support. AI cannot independently perform licensed clinical functions or direct unlicensed staff to perform them. Businesses offering covered healthcare chatbots become providers for CMIA purposes. The law does not automatically prohibit routine administrative communication such as scheduling or payment processing. [California BBS fact sheet](https://bbs.ca.gov/pdf/ab_1979_fact_sheet.pdf).

**NHID relevance:** Distinguish administrative payer/provider calls from clinical decision support and clinical chatbot use. If a voice agent crosses into diagnosis, treatment recommendations or licensed clinical functions, the product/use-case classification changes. For PHI, separately assess CMIA/HIPAA roles and permissions.

### California SB 503 — clinical decision-support bias and documentation (Jan. 1, 2027)
Covered developers and deployers must make reasonable efforts to identify/mitigate known or reasonably foreseeable bias risks; developer documentation and deployer monitoring duties apply to covered clinical decision-support systems. [Legislative analysis](https://www.wsgr.com/en/insights/california-enacts-over-two-dozen-key-privacy-and-ai-bills-into-law-in-2026-legislative-session.html).

**NHID relevance:** Not a direct identity/authorization mandate. It matters if the agent or connected system supports clinical decisions or resource allocation within the law's scope. Do not map it to a routine administrative voice-agent workflow without that analysis.

### California AB 1609 — customer-service chatbot disclosure (Jan. 1, 2027)
A qualifying large private business (reported threshold: over $500M national annual gross revenue) must not misrepresent a covered customer-service chatbot as human, disclose its artificial identity where a reasonable person could be misled, and provide a human-agent route subject to statutory timing and exceptions. Special exclusions apply, including specified hospital communications; verify chaptered text before applying to a payer/provider workflow. [Bill summary/text](https://calmatters.digitaldemocracy.org/bills/ca_202520260ab1609).

**NHID relevance:** Useful comparator for disclosure and escalation design, but it does not establish that every provider-to-payer AI call is covered. NHID's disclosure-before-data rule remains a research control proposal, not proof of AB 1609 compliance.

### Pennsylvania Act 99 of 2026 — synthetic-content advertising disclosure
Effective 60 days after Oct. 22, 2026. Applies to specified deceptive advertisements using synthetic content; requires a clear and conspicuous same-medium disclosure, with defined exceptions. It is not a general rule for healthcare administrative voice calls. [Official statute](https://www.palegis.us/statutes/unconsolidated/law-information/view-statute?ActNum=0099&SessInd=0&SessYr=2026&txtType=PDF).

### Colorado SB 26-189 / HB 26-1263 and other state chatbot laws
Colorado's revised ADMT framework and chatbot safety law became effective Jan. 1, 2027. Oregon SB 1546, Washington HB 2225, Rhode Island HB 7350 and New York AB 10008 also contain relevant chatbot/companion-AI or crisis-safety provisions with Jan. 1, 2027 operative dates. These laws are product-, user- and jurisdiction-specific; several have exemptions or carve-outs relevant to healthcare. [Alston & Bird analysis](https://www.alston.com/en/insights/publications/2026/12/ai-automated-decision-making-chatbot-regulations) · [Manatt Health tracker](https://www.manatt.com/insights/newsletters/health-highlights/manatt-health-health-ai-policy-tracker).

## Existing federal requirements — not new 2027 AI laws

- HIPAA Privacy, Security and Breach Notification Rules continue to apply to covered entities and business associates handling PHI. Assess the agent provider's role, BAA, permitted use/disclosure, safeguards and incident response.
- TCPA/FCC artificial or prerecorded voice requirements may apply to AI-generated outbound calls. Consent, identification and opt-out depend on call type and statutory exceptions. Do not claim a universal federal AI-voice announcement rule; the FCC proposal is not a blanket adopted mandate. [FCC/TCPA analysis](https://www.privacylawnetwork.com/news/fcc-ai-generated-voice-tcpa-ruling.html).
- CMS-0057-F API requirements have 2027 compliance dates for specified payer programs. They are not AI-specific but matter to payer data flows and audit evidence. [CMS rule context](https://www.arnoldporter.com/en/perspectives/publications/2026/12/virtual-digital-health-digest).

## NHID control implications (research proposals, not statutory mappings)

| Question | Evidence to retain |
|---|---|
| Did the caller disclose its non-human identity before requesting PHI? | Transcript, disclosure event, timestamp, policy version |
| Who delegated authority, for which provider, patient, purpose and duration? | Signed delegation, issuer, scope, expiry, revocation status |
| Was this specific record within scope? | Patient-specific authorization decision, allow/deny reason |
| Could a human take over? | Handoff request, event, outcome and timing |
| Which vendor/model processed the interaction? | Supplier inventory, model/version, BAA and applicable safety documentation |
| Which law was assessed, and why does it apply? | Dated jurisdiction/use-case assessment, source version, reviewer, assumptions |

The central distinction remains: **disclosure ≠ verification ≠ authorization**. A disclosure obligation does not grant permission to receive PHI. A verified identity does not establish delegated authority. A valid delegation does not prove the requested patient record was within scope.

## Maintenance
For each deployment, verify the chaptered statute, covered actor, product definition, jurisdiction, exemptions, agency rules and court status. Update the legal register when the product's function, user group, call direction, data category or jurisdiction changes.


## Additional healthcare payer laws effective January 1, 2027

These are especially important for payer-facing and utilization-review workflows; they are not general requirements for every voice agent.

- **Colorado HB 26-1139 — AI in health-care utilization review.** Effective Jan. 1, 2027. Applies to carriers, PBMs, private utilization-review organizations, behavioral-health administrative services organizations and managed-care entities using AI for utilization review. Adverse medical-necessity denials cannot be issued solely from AI output; a licensed clinician, physician or other competent regulated professional must review. The system must account for the patient's individual clinical circumstances. The act also prohibits payment for psychotherapy services delivered directly by an AI system. [Colorado General Assembly bill page](https://www.leg.colorado.gov/bills/HB26-1139).
- **Georgia SB 444 (2026 Act 411) — clinical peer review for adverse utilization-review determinations.** Effective Jan. 1, 2027. AI may support utilization review, but it cannot issue an adverse determination until a qualifying natural person conducts the review with clinical-peer participation. [Signed bill PDF](https://gov.georgia.gov/document/2026-signed-legislation/sb-444/download).
- **Minnesota HF 4188 — human review and AI-use disclosure in utilization review.** The relevant provisions apply to health plans offered, sold, issued or renewed on or after Jan. 1, 2027; automated processing alone cannot make an adverse determination, and AI use in utilization review is subject to disclosure requirements. [Minnesota statutory text](https://www.revisor.mn.gov/statutes/2026/cite/62M/full).
- **Utah SB 319 — AI use in preauthorization.** Effective Jan. 1, 2027. Insurers using AI to review authorization requests must disclose that use to the Insurance Department, network providers and enrollees and post a public notice. Adverse clinical/medical-necessity determinations require an individual reviewer exercising independent medical judgment rather than relying solely on AI recommendations. [Bill summary and enrolled text](https://www.ontherecordutah.com/bills/SB0319).

**Why this matters:** payer governance must distinguish an AI agent that communicates with a payer from an AI system that participates in utilization review or makes/affects coverage determinations. These are different systems, actors, risk pathways and legal obligations. Do not map payer-denial laws onto administrative voice-agent controls unless the deployment actually performs or supports utilization review.

## Additional Utah provenance law effective January 1, 2027

- **Utah HB 276 — Digital Content Provenance Standards Act.** Effective Jan. 1, 2027. Creates provenance duties for covered providers of publicly accessible generative AI systems and large online platforms, including latent disclosures for certain generated or substantially modified image, video and audio content and platform handling of provenance data. A separate capture-device manufacturer duty begins Jan. 1, 2028. Thresholds, definitions and technical-feasibility conditions matter. [Official Utah Code, Chapter 72C](https://le.utah.gov/xcode/Title13/Chapter72C/C13-72c_2026050620270101.pdf).

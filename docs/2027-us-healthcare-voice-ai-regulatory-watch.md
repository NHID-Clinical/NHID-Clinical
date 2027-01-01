# Healthcare AI regulatory register — U.S. snapshot

**As of January 1, 2027** · Research reference · Not legal advice · Not a certification or compliance determination.

This register separates clinical AI, payer utilization review, patient-facing communications, mental-health therapy systems, healthcare data access and general-purpose voice agents. A law applying to a payer's utilization-review model does not automatically apply to an administrative AI caller. A rule about patient-facing clinical communications does not automatically govern provider-to-payer calls.

## 1. Clinical AI and clinical decision support

### California — AB 1979 (Chapter 854, Statutes of 2026; effective January 1, 2027)
Covered health facilities, clinics, physician offices and group-practice offices must take reasonable steps to ensure licensed providers retain independent professional judgment when patient care is informed by an AI clinical decision-support system. Covered entities may not use AI to independently perform clinical functions that legally require a license or to direct unlicensed personnel to perform those functions. The law also amends the Confidentiality of Medical Information Act (CMIA): businesses offering covered healthcare chatbots to consumers are treated as healthcare providers for CMIA purposes. Routine administrative functions such as appointment scheduling, reminders, payment processing and general information requests are not automatically prohibited.

**Design implication:** Classify whether the agent is doing administration, communicating patient clinical information, or influencing diagnosis/treatment. Do not label every healthcare voice bot a clinical decision-support system.

Sources: [California Board of Behavioral Sciences AB 1979 fact sheet](https://www.bbs.ca.gov/pdf/ab_1979_fact_sheet.pdf) · [Chaptered bill text](https://legiscan.com/CA/text/AB1979/id/3461144/California-2025-AB1979-Chaptered.html)

### California — SB 503 (Chapter 857, Statutes of 2026; effective January 1, 2027)
Developers and deployers of covered clinical decision-support systems must make reasonable efforts to identify known or reasonably foreseeable risks of biased impacts in health programs or activities and mitigate those risks. Developers must provide deployers with statements and supporting documentation about intended uses, known/foreseeable risks, training data and performance/bias evaluation, data governance, and recommended use and monitoring. Deployers must regularly monitor identified systems and take reasonable, proportionate steps to mitigate biased impacts. The statute includes additional reporting duties beginning January 1, 2027. Coverage turns on the statutory definition of clinical decision support and the developer/deployer roles.

**Design implication:** Keep the intended-use statement, validation and bias evidence, demographic/performance documentation, monitoring results, mitigation decisions, owner and version history. This is not a blanket audit requirement for all healthcare software.

Sources: [Chaptered SB 503 summary and text](https://calmatters.digitaldemocracy.org/bills/ca_202520260sb503) · [Chaptered text extract](https://research.californiacompute.org/raw/legislative/2026-11-19-sb-503-chaptered-text-chapter-857-of-2026/)

### Colorado — SB 26-189 (revised consequential-decision framework; effective January 1, 2027, subject to provision-specific dates)
Colorado revised its 2024 AI Act before its broad framework took effect. The new framework concerns covered automated decision-making technology materially influencing consequential decisions. Healthcare is not a simple blanket inclusion: the law contains exclusions for HIPAA covered entities and business associates for specified provisions, with an employment-related exception, and separate treatment for certain healthcare-provider notices. Assess the exact entity, decision and statutory subsection before applying it to a health plan or provider.

Source: [Colorado legislative bill and enacted text](https://leg.colorado.gov/bills/sb26-189)

## 2. Payer utilization review and prior authorization

### California — SB 1120 (Chapter 879, Statutes of 2024; effective January 1, 2025)
Health plans and disability insurers using AI, algorithms or other software for utilization review/management must base determinations on the enrollee's clinical history, individual circumstances and relevant clinical record; not solely on group datasets; apply tools fairly and equitably; and comply with applicable requirements. AI/software may not itself deny, delay or modify care based in whole or part on medical necessity: a competent licensed clinician must make the medical-necessity determination. The law also includes written disclosure requirements for members/subscribers and applies to prospective, concurrent and retrospective review.

Sources: [California Department of Insurance guidance](https://www.insurance.ca.gov/0250-insurers/0500-legal-info/0200-regulations/HealthGuidance/upload/SB-1120-1-Guidance-Use-of-Artificial-Intelligence-Algorithms-and-Other-Software-Tools-in-Utilization-Management.pdf) · [Chaptered SB 1120 text](https://legiscan.com/CA/text/SB1120/id/3023335)

### Colorado — HB 26-1139 (Chapter 325, effective January 1, 2027)
Applies to specified entities using AI for healthcare utilization review, including carriers, pharmacy benefit managers, private utilization-review organizations, behavioral-health administrative services organizations and managed-care entities. Systems must use individual medical/clinical history and circumstances rather than group data alone, be periodically reviewed for accuracy and reliability and appropriate data use, and be fairly/equitably applied. Covered entities must disclose to the applicable state agency the functions and process points where AI is used, human oversight for adverse determinations and audit-information maintenance. A carrier's medical-necessity denial may not be issued solely from AI output; it requires review by a qualified clinician or other competent regulated professional. The act also bars specified payers from covering psychotherapy services conducted directly by AI.

Source: [Colorado General Assembly — HB 26-1139](https://leg.colorado.gov/bills/HB26-1139)

### Georgia — SB 444 (Act 411; effective January 1, 2027)
Private review agents and utilization-review entities may use AI and other software, but an adverse determination may not issue until a qualifying natural person conducts the utilization review with clinical-peer participation. AI/software may not supersede the clinical peer's judgment.

Source: [Georgia signed SB 444](https://gov.georgia.gov/document/2026-signed-legislation/sb-444/download)

### Minnesota — HF 4188 / 2026 Chapter 124 (relevant provisions effective January 1, 2027)
For health plans offered, sold, issued or renewed on or after January 1, 2027, a utilization-review organization may not use automated processing alone to make an adverse determination without clinician review by an appropriate health professional under the statute. The text is framed around automated processing, not solely AI. The same 2026 legislation includes prior-authorization API requirements with a January 1, 2027 applicability date for specified plans.

Sources: [Minnesota Chapter 124, Laws of 2026](https://www.revisor.mn.gov/laws/2026/0/124/laws.1.36.0) · [Minnesota Statutes, Chapter 62M](https://www.revisor.mn.gov/statutes/cite/62M/full)

### Utah — SB 319 (2026; effective January 1, 2027)
Insurers must disclose on their public website, to the Insurance Department, to each in-network provider and to each enrollee whether AI is used in reviewing authorization requests. The law also requires public preauthorization requirements and statistics. A person reviewing an adverse preauthorization determination must exercise independent medical judgment and may not rely solely on recommendations from another source. Do not overstate this as a bespoke AI-only human-review clause: the independent-judgment requirement is phrased for the reviewer generally.

Source: [Utah enrolled SB 319](https://le.utah.gov/Session/2026/bills/enrolled/SB0319.pdf)

### Existing state rules that remain relevant
- **Alabama SB 63 (2026; effective October 1, 2026):** AI use in utilization review and enrollee disclosure/human-review rules. Verify policy type and statutory scope before applying.
- **Indiana HB 1271 (2026; effective July 1, 2026):** addresses AI use in utilization review and adverse medical-necessity decisions; verify the applicable insurer and review categories.
- **Iowa HF 2635 (2026):** adds requirements for AI use in utilization review, including limits on automated adverse determinations; verify effective-date and plan-scope provisions.
- **Washington SB 5395 (2025):** requirements concerning AI/algorithmic use in utilization review and medical-necessity determinations.
- **Nebraska LB 77 (2025), Maryland HB 820 (2025), Texas SB 815 (2025) and Wyoming legislation:** additional state-specific payer/claims-review rules; scope differs by state and product.

A useful national baseline map is [KFF's state AI laws on prior authorization and claims review](https://www.kff.org/other-health/health-policy-101-artificial-intelligence-and-health-policy/). This is a dated tracker, not a substitute for current statute text.

## 3. Patient-facing communications and healthcare voice agents

### California — AB 3030 (Chapter 848, Statutes of 2024; effective January 1, 2025)
A covered health facility, clinic, physician's office or group-practice office using generative AI to generate written or verbal patient communications about patient clinical information must disclose that the communication was generated by GenAI and provide clear instructions for contacting a human provider/employee/appropriate person. For audio, the disclosure must be spoken at the beginning and end of the interaction. For continuous online interactions, it must remain prominently displayed. The rule does not apply when the communication is read and reviewed by a licensed or certified human provider. Administrative matters such as scheduling and billing are outside the defined patient-clinical-information category.

**NHID relevance:** This is one of the most directly relevant state laws for patient-facing healthcare voice communications. It is not a general federal requirement for every provider-to-payer AI call. Determine whether the caller is communicating patient clinical information on behalf of a covered facility/practice and whether the human-review exception applies.

Sources: [Medical Board of California GenAI notification guidance](https://www.mbc.ca.gov/Resources/Medical-Resources/GenAI-Notification.aspx) · [California Health & Safety Code §1339.75](https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=HSC&sectionNum=1339.75)

### General customer-service chatbot laws
California AB 1609 and Colorado HB 26-1263 contain additional covered chatbot identity, human-access and safety duties. They are not substitutes for AB 3030's healthcare-specific clinical-communication rule. Confirm entity-size thresholds, covered service definitions, healthcare exclusions and call/chat direction before applying them to a healthcare voice agent.

## 4. Mental and behavioral healthcare

These laws matter where the AI agent itself engages in therapy or therapeutic communication, not merely because a healthcare organization uses a voice bot.

### Colorado — HB 26-1195 (effective August 12, 2026)
Regulated psychotherapy professionals may not allow AI to interact with clients in therapeutic communication without synchronous, real-time interaction between the professional, AI and client, or generate therapeutic recommendations/treatment plans without professional review and approval. AI may assist with administrative or supplementary support subject to professional responsibility. Recording/transcribing a session with AI requires advance written disclosure and informed consent. The act contains education, training, research and specified wellness-tool exceptions.

Source: [Colorado General Assembly — HB 26-1195](https://leg.colorado.gov/bills/HB26-1195)

### Maine — Public Law 2025, Chapter 687 (effective July 29, 2026)
Maine restricts offering therapy or psychotherapy services through internet-based AI unless services are provided by a licensed professional. Licensed professionals may use AI for administrative/supplementary support subject to responsibility, privacy and professional standards; supplementary use in recorded/transcribed sessions requires written notice of AI use, purpose and data handling, plus consent. AI may not independently make therapeutic decisions, directly interact with clients in therapeutic communication or generate treatment plans without professional review.

Sources: [Maine Title 10, §1500-EE](https://web.legis.maine.gov/statutes/10/title10sec1500-EE-2.html) · [Maine Title 32, §2600-G](https://www.mainelegislature.org/legis/statutes/32/title32sec2600-G.html)

### Rhode Island — Oversight of AI Technology in Mental Health Care Act (effective June 22, 2026)
AI may not provide therapy/psychotherapy to the public in place of a licensed professional. Covered AI use in recorded/transcribed therapy sessions requires written notice and consent. Professionals may not delegate independent therapeutic decisions, treatment recommendations or plans to AI; restrictions also govern direct therapeutic communication. The statute contains detailed definitions and permitted-use boundaries.

Source: [R.I. Gen. Laws §40.1-5.5-3](https://webserver.rilegislature.gov/statutes/title40.1/40.1-5.5/40.1-5.5-3.htm)

## 5. Federal healthcare requirements and 2027 milestones

### HIPAA Privacy Rule amendments — effective January 19, 2027; compliance by July 19, 2027
HHS's 2026 final rule changes individual access and care-coordination provisions, including reducing the general response time for access requests to no more than 15 calendar days (with one extension of no more than 30 days), clarifying electronic access and disclosures to personal health apps, and expanding certain care-coordination uses/disclosures. It also changes Notice of Privacy Practices requirements and certain administrative burdens. This is not an AI-specific rule, but it affects any AI-enabled PHI access, intake, navigation or records workflow. Assess business-associate agreements and data flows where relevant.

Source: [HHS final-rule fact sheet](https://www.hhs.gov/hipaa/for-professionals/privacy/changes-support-coordinated-care-individual-engagement-reduce-regulatory-burdens-final-rule.html) · [Federal Register final rule](https://www.govinfo.gov/content/pkg/FR-2026-11-19/pdf/2026-23429.pdf)

### CMS Interoperability and Prior Authorization Final Rule (CMS-0057-F)
For specified impacted payers, 2027 milestones include operational Provider Access, Payer-to-Payer and Prior Authorization APIs and inclusion of prior-authorization information in the Patient Access API. These are interoperability and payer-workflow requirements, not AI-specific mandates. The API obligations can nevertheless affect AI agents that retrieve, route or summarize authorization information.

Sources: [CMS Federal Interoperability milestones](https://www.cms.gov/priorities/key-initiatives/burden-reduction/interoperability/federal-interoperability) · [CMS Electronic Prior Authorization](https://www.cms.gov/priorities/electronic-prior-authorization/overview)

### HIPAA, TCPA and voice
HIPAA Privacy, Security and Breach Notification Rules continue to apply to covered entities and business associates handling PHI. Determine the agent vendor's role, BAA status, permitted purpose, minimum-necessary access where applicable, safeguards, retention and incident response. TCPA/FCC artificial or prerecorded voice rules may apply to outbound AI-generated calls; consent and opt-out duties depend on call purpose, technology, recipient and exceptions. Do not claim a universal federal rule requires every AI voice agent to announce that it is AI.

## 6. Governance translation for healthcare voice AI

| Risk area | Legal/regulatory question | Evidence worth retaining |
|---|---|---|
| AI identity disclosure | Is this a patient-facing clinical communication covered by AB 3030, or another chatbot disclosure rule? | Disclosure wording, channel, timestamp, transcript/audio event, human-review exception analysis |
| Identity and caller trust | Who is the agent, vendor and represented organization? | Agent identity, supplier/model version, calling organization, caller ID provenance |
| Delegated authority | Who authorized the agent to act for this provider and for what purpose? | Delegation issuer, scope, patient, purpose, effective period, expiry and revocation |
| PHI access | Is this disclosure permitted to this recipient for this purpose? | Covered-entity/business-associate analysis, BAA, authorization or other legal basis, minimum-necessary decision |
| Clinical function | Is the agent doing administration or influencing diagnosis/treatment? | Intended-use statement, workflow classification, clinical owner, human oversight |
| Utilization review | Does the system influence a coverage or medical-necessity decision? | Clinical inputs, model/version, human reviewer, clinical-peer participation, rationale, appeal/handoff, audit log |
| Bias and reliability | Is a clinical decision-support or payer review system covered by testing/monitoring duties? | Bias evaluation, subgroup performance, data provenance, periodic review, mitigation and change log |
| Mental health | Is the AI conducting therapeutic communication or recording/transcribing a session? | Written notice, consent, real-time professional presence, review/approval and retention settings |
| Patient rights | Does the workflow handle an access request, correction or care-coordination disclosure? | Request received/fulfilled timestamps, identity verification, disclosure recipient, exception rationale |
| Incident and audit | Can the organization reconstruct what the agent did and why? | Immutable event record, policy version, decision reason, escalation and incident evidence |

## 7. NHID-Clinical boundary

NHID's research question remains receiver-side: **may this agent receive this patient's information, under this provider's authority, for this purpose, at this time?**

The laws above do not establish NHID controls as statutory requirements, do not certify the project and do not prove that any deployment is compliant. NHID controls are voluntary research proposals that may help produce evidence relevant to legal obligations when mapped carefully.

Keep these concepts separate:

- **Disclosure** says what the agent is.
- **Verification** establishes whether the claimed identity can be trusted.
- **Authorization** establishes whether the agent has delegated authority for this provider, patient, purpose and time.
- **Audit evidence** records what was checked, what decision was made and what happened next.

## 8. Pennsylvania healthcare AI legislation — status check

**Pennsylvania HB 1925 (2025–2026) is not enacted law as of January 1, 2027.** The House passed an amended version on September 30, 2026; the bill was referred to the Senate Institutional Sustainability and Innovation Committee on October 14, 2026. The proposal would have established AI-use transparency and human-judgment requirements for healthcare facilities, insurers and MA/CHIP managed-care plans, plus regulator-facing duties. Those proposed requirements must not be presented as current Pennsylvania legal obligations.

Official status: [Pennsylvania General Assembly — HB 1925](https://www.palegis.us/legislation/bills/2025/HB1925).

A 2027–2028 Senate co-sponsorship memo (Memo 50789) describes a proposed framework but is expressly marked **“This document was not submitted for introduction.”** It is not an introduced bill or enacted law. Track the bill number and formal introduction before treating it as pending legislation.

Source: [Pennsylvania Senate co-sponsorship memo 50789](https://www.palegis.us/senate/co-sponsorship/memo?memoID=50789).

Pennsylvania Act 99 of 2026 concerns specified deceptive advertising using synthetic content. It is not a healthcare AI practice statute or a general requirement for administrative healthcare voice agents. Do not use it as the legal basis for NHID controls.


## Maintenance
Before relying on a mapping, confirm the current statutory text, implementing regulations, covered actor, product definition, jurisdiction, exceptions, effective date, litigation status and any agency guidance. Review quarterly and whenever the agent's purpose, channel, call direction, data access or decision-making role changes.

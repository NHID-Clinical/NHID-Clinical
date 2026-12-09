# Authority is issued, not recited: a provider enrollment registry for AI callers

**Status: design proposal. Nothing here is built.** No registry exists, and no operator
has been chosen or approached (`../claim-boundaries.md`, "Registry / dynamic
trust-anchor discovery"). This document belongs to open decision #459 in
[`../production-readiness.md`](../production-readiness.md) §2, which keeps a registry
"Future" because "it needs an operator, and that is a counterparty decision, not
code." It changes no control, outcome or baseline. It is research, not a pitch and not
legal advice.

---

## 1. The thesis

**An NPI or a tax ID identifies an organization. It does not authorize an agent.**
Authority has to be *issued by the organization* and be *checkable by the payer*.

Today a payer on the phone can only check what a caller knows: an NPI, a tax ID, a
member ID, a date of birth. All of these are public or easy to steal. NPIs are
published in NPPES. Tax IDs appear on every claim. Member identifiers and dates of birth
are what impersonation calls to patients collect
([`../validation/ai-caller-rules.md`](../validation/ai-caller-rules.md), "Harvest, then
impersonate"). A registry keyed on *knowing* an NPI would only move the same weakness
into a database.

So the proof must come from **the organization enrolling itself**, not from the caller
reciting identifiers.

## 2. How it would work

1. **The organization proves it is real.** An authorized official proves, through a
   trusted channel, that they may act for the organization. There is a model for this:
   CMS's Identity & Access Management system requires an organization's Authorized
   Official to be approved, with IRS documents verifying the tax ID and legal business
   name, before they can act for it in CMS systems. Reciting the number is not enough.
2. **The organization gets signing keys tied to its NPI or tax ID.** The registry
   records which keys an enrolled organization controls, in a form the payer can fetch:
   a provider-hosted key set, the direction #459 already recommends.
3. **The organization issues each agent a signed, scoped, expiring delegation.** This is
   **DLG-01, which exists today** (`src/agent_identity.py`): a delegation signed by the
   provider key, with a scope, an expiry and a key id, bound to the call.
4. **On the call, the payer checks the signature and a revocation list.** It does not
   check recited identifiers. The payer resolves the key (today
   `StaticTrustAnchorResolver`, an in-memory list the payer fills by hand) and checks
   revocation (#459 recommends a W3C Bitstring Status List).

The registry replaces only the hand-filled step: *which keys belong to which
organization*. Steps 3 and 4 already run in the reference implementation.

## 3. Precedents (cited as precedents, not as solved problems)

- **STIR/SHAKEN** (caller ID authentication). An industry governance authority (STI-GA,
  under ATIS) writes the policy. A policy administrator (STI-PA, operated by iconectiv
  under contract) vets each service provider before issuing a Service Provider Code
  token. The provider presents that token to an approved certification authority to get
  the certificate it signs calls with. The governance authority also sets revocation
  policy. It authenticates *the carrier that originated the call*, not who is speaking
  or what they may ask for. Sources: FCC, [Federal Register 2025-15809](https://www.federalregister.gov/documents/2025/08/19/2025-15809/call-authentication-trust-anchor);
  [STI-GA policy binder](https://cdn.atis.org/sti-ga.atis.org/2026/06/30120550/260624-STIGA-Board-Policy-Decision-Binder-v10-1.pdf).
- **DirectTrust** (Direct secure messaging in health care). It accredits the
  certificate authorities, registration authorities and HISPs in its network. It
  publishes a vetted Accredited Trust Anchor Bundle, so participants trust one bundle
  instead of making point-to-point agreements. Registration authorities identity-proof
  participants before certificates are issued. Source:
  [DirectTrust trust framework](https://directtrust.org/what-we-do/trust-framework).
- **CMS Identity & Access Management**: an organization's Authorized Official is verified
  with IRS documents before acting for the organization. Source:
  [PECOS help](https://pecos.cms.hhs.gov/pecos/help-main/useraccounts.jsp).

Each shows the same pattern: **a governed body vets the organization once, issues
credentials, and everyone else checks signatures instead of trusting what a caller
says.** None of them covers an AI agent's authority to receive a patient's
information.

## 4. The hard questions, stated up front

| Question | Why it is hard | Options to research |
| :-- | :-- | :-- |
| **Who operates it?** | It needs a neutral party that payers and providers both trust. #459 already names this as the blocker. | An existing health-data trust body; an industry consortium modelled on STI-GA; a federation of payer-run registries; no registry at all (provider-hosted keys only) |
| **Who is liable if it is wrong?** | A wrongly enrolled organization, or a stolen key, could lead to a disclosure the payer relied on in good faith. | Accreditation with audits (the DirectTrust model); payer reliance terms; incident and notice duties; what HIPAA's "reasonable reliance" on representations covers (counsel question, `../production-readiness.md` §5) |
| **How fast do revocations spread?** | A compromised key or a departed vendor must stop working everywhere, quickly. | A published status list with a short cache lifetime (#459); push notification to subscribed payers; fail-closed versus cached answer when the list is unreachable, recorded as a decision |
| How strong is enrollment proofing? | It must be stronger than reciting identifiers, or it adds nothing. | Reuse CMS I&A Authorized Official status; NIST SP 800-63 identity assurance levels; in-person or document review for high-volume callers |
| Who holds the keys: the practice or its calling vendor? | Small practices will not run key infrastructure. | The practice delegates to a vendor through a chained delegation with monotonic scope narrowing (`../nhid-auth-pki-and-oauth2-integration.md`); the vendor holds operational keys and cannot widen scope |
| Who pays, and who is left out? | A fee can shut out small and rural practices. | Free enrollment funded by payers; tiered by call volume |
| Does it hold PHI? | It should not. | Organizations, keys and status only. No patient data, so no BAA is needed for the registry itself |

## 5. What would move this forward

- **No code yet.** The reference implementation already has the seam: a
  `TrustAnchorResolver` that could read a registry instead of a static list.
- **Counterparty conversations:** one payer and one provider willing to discuss who
  would run, trust and pay for enrollment. This is decision #459's open item.
- **Evidence that would close it:** two separately deployed parties, one revocation
  enforced across them within the cache lifetime, and the failure behaviour tested.
  These are the same criteria #459 already lists.

## 6. What may be said now

- "NHID-Clinical's research proposes that an AI caller's authority be issued by the
  provider organization and checked by the payer, not inferred from identifiers the
  caller recites."
- "A registry is a design proposal; none exists."

Never say a registry exists, is operated, is endorsed or is planned with any named
organization.

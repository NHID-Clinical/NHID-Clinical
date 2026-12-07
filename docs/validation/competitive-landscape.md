# Next to NHID-Clinical: who answers which question about an AI caller

**Status:** evidence note · **Checked:** 2026-12-07 · CC BY 4.0

This note records which neighbouring products and efforts answer which question about
an AI agent that calls a payer. It is the basis for the purpose statement in
[`../positioning.md`](../positioning.md). Every product figure below is the vendor's
own, and none has been independently verified. Quote these only as context about the
landscape, never as evidence about NHID-Clinical
([`../claim-boundaries.md`](../claim-boundaries.md)).

**What follows from it:**
- Detection ("is it a bot, which bot") is being solved commercially.
- Vendor trust ("is it a vendor we know") is being solved one payer at a time.
- General agent identity ("which agent, who operates it") is being worked on for the web
  and enterprise.
- Nobody was found answering, for a voice call to a payer, *may this agent receive this
  patient's information, and on whose authority?*

That is the question NHID-Clinical is built around, and it is meant to sit beside the
others, not replace them.

| Who | Question it answers | Use exactly this | Source |
| :-- | :-- | :-- | :-- |
| Pindrop (Pulse, BotStopper) | Is the caller a machine, and is it a known AI voice? | "Pindrop says its BotStopper technology, launched in September 2026, detects AI voice agents in real time using a registry of more than 5,000 AI voices, and it reports a 94.3% reduction in bot activity at one healthcare organization (vendor-reported)." | [Pindrop announcement](https://www.pindrop.com/company-news/pindrop-launches-pindrop-botstopper-technology-to-detect-ai-voice-agents-for-the-enterprise); healthcare expansion, [GlobeNewswire, 26 Feb 2026](https://www.globenewswire.com/news-release/2026/02/26/3245758/0/en/Pindrop-Expands-AI-Powered-Deepfake-Detection-to-Healthcare.html) |
| Calling vendors (for example Infinitus) | Is this a vendor the payer knows? | "Infinitus says most large payers have phone lines or call centers dedicated to its AI agents (company blog)." | [Infinitus blog](https://www.infinitus.ai/blog/payors-are-blocking-ai-agent-calls-what-does-that-mean-for-infinitus/) |
| General agent identity: Visa Trusted Agent Protocol, Microsoft Entra Agent ID, Okta, "know your agent" frameworks | Which agent is this, and who operates it? Mostly web requests and enterprise directories | "Agent-identity work for web and enterprise systems (signed agent requests, agent directories) is under way. None found addresses an AI agent on a voice call to a payer." | Secondary sources; read each vendor's own documentation before quoting a detail |
| NIST NCCoE, *Software and AI Agent Identity and Authorization* | Can existing identity standards, extended or profiled, manage agent identity and authorization? | "NIST's NCCoE published a concept paper on AI agent identity and authorization on 5 February 2026, received over 600 comments, and plans an SP 1800 practice guide." | [NIST news, Feb 2026](https://www.nist.gov/news-events/news/2026/02/new-concept-paper-identity-and-authority-software-agents); [comment summary](https://pages.nist.gov/nccoe-ai-identity/summary-of-comments.html) |
| Payers' own policies | Block automated callers, or ask what the caller knows | See [`ai-caller-rules.md`](ai-caller-rules.md) for the exact wording | Same |

## How NHID-Clinical relates to each

- **Detection:** complementary. Detection can raise the flag that a caller is a machine,
  without the caller's cooperation. NHID-Clinical's IDG-01 records whether the agent
  disclosed itself, and its value is the next step: DLG-01 (opt-in) checks a delegation
  signed by the provider and bound to the call, and PDX-01 denies the fields outside it.
- **Vendor arrangements:** NHID-Clinical's delegation check works per call, for any
  vendor, rather than per vendor relationship.
- **General agent identity:** NHID-Clinical's agent passport and delegation are a
  healthcare-and-voice instance of the same idea. Whether they should become a profile
  of a broader standard is open; see the NIST public comment linked from the README.

## Before using any of this externally

- Name a vendor only with its own announcement linked, and label its figures
  vendor-reported.
- Never say NHID-Clinical "replaces", "beats" or "is better than" a named product, that
  it is "the only" answer, or that any named company has evaluated, partnered with or
  uses it.
- "Nobody was found answering" is a search result dated 2026-12-07, not proof of absence.

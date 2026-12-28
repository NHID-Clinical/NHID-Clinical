# Build a healthcare voice agent with NHID-Clinical

**Reference build:** Ida, an outbound AI caller-agent for a fictional provider practice.  
**Voice platform:** ElevenLabs Conversational AI + a Twilio phone number.  
**Governance:** NHID-Clinical pre-utterance gate, NHID-Auth v2 demonstration delegation, and post-call conformance evaluation.  
**Data:** Synthetic only. This is a research-stage reference build, not a production healthcare deployment.

## What you are building

The caller-agent places a call to a payer's provider-services line. A payer representative receives it. The patient is not on the call.

Ida opens by identifying herself as an automated AI assistant. She asks about a claim without volunteering a patient identifier. If the representative asks for a specific identifier, Ida submits the exact sentence she plans to speak to the NHID gate. The gate checks the interaction policy and, when configured, the per-call delegated-authority passport. Ida speaks the identifier only after an explicit allow result. A timeout, error, denial, or missing delegation means no disclosure.

After the call, the signed provider webhook sends the transcript to the NHID engine for independent evaluation. The prompt is an instruction, not evidence that the agent followed it.

This is deliberately not a patient calling an AI assistant, and it is not a clinical decision-support agent.

## Architecture

```text
Ida (caller-agent) ──places call──> Payer representative
       │                                  │
       │ first message: AI disclosure     │ asks for a specific identifier
       │                                  │
       └── exact planned sentence ──> /v1/ida/gate
                                           │
                                    per-call delegation
                                    + proof of possession
                                    + payer-side policy gate
                                           │
                                  allowed / denied / error
                                           │
                          speak only on explicit allowed result
                                           │
                    ElevenLabs post-call webhook (HMAC)
                                           │
                         NHID engine evaluates transcript
                                           │
                           demo evidence and findings
```

The voice platform supplies telephony, speech recognition, speech generation, and the conversational model. NHID-Clinical supplies the identity-disclosure instructions, pre-utterance authorization gate, delegated-authority demonstration, and post-call evaluation. The model does not grant itself permission.

## 1. Clone and install

Python 3.10 or newer is required.

```bash
git clone https://github.com/NHID-Clinical/NHID-Clinical.git
cd NHID-Clinical
python -m venv .venv
```

Activate the environment:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Install the API and development extras:

```bash
pip install -e ".[api,dev]"
```

## 2. Prove the authorization path locally first

Run the in-process self-test. It creates fresh fictional demonstration keys, exercises a gated turn, and does not place a phone call.

```bash
python scripts/ida_demo_credentials.py --selftest
python -m pytest tests/test_ida_reference_agent.py -q
```

The reference signer creates a short-lived delegation for one call. The payer-side gate checks the passport against a trust anchor configured by the deployer, checks the call binding and proof of possession, and enforces the permitted scope through DLG-01 and PDX-01.

A well-formed NPI is not independently looked up in NPPES. The demonstration proves the cryptographic mechanism against a configured key; it does not prove that a real provider authorized a real agent.

## 3. Create the voice agent

In ElevenLabs:

1. Create a blank Conversational AI agent named `Ida`.
2. Copy the **First message** and **System prompt** from [`agents/ida_system_prompt.md`](../agents/ida_system_prompt.md). That file is the repository source of truth.
3. Configure the first message to be spoken word for word before the model handles the conversation.
4. Add the `nhid_gate` webhook tool described in the next section.
5. Add the End call and Transfer to number system tools. Point transfer to a test destination you control.
6. Import a Twilio number and assign it to Ida only when you are ready to test a real call.

The provider agent is created in the ElevenLabs account; the repository sync script does not create an agent.

## 4. Add the pre-utterance gate tool

Create a webhook tool named `nhid_gate`:

| Setting | Value |
|---|---|
| Method | `POST` |
| URL | `https://YOUR-API-HOST/v1/ida/gate` |
| Timeout | 5 seconds |
| `session_id` | Provider conversation ID, stable for the entire call |
| `turn` | Exact sentence Ida is about to speak |
| `heard` | The payer representative's most recent relevant words |
| `disclosed` | Boolean indicating whether the representative has heard the AI disclosure |

The tool must run **before** the agent speaks a member ID, date of birth, claim number, or other protected identifier.

The prompt must implement this decision rule:

- `allowed: true` and `delegation_checked: true`: the exact submitted sentence may be spoken, subject to the configured scope.
- Denied, missing, malformed, timed out, or failed tool call: do not speak the identifier. Do not retry with a different wording to bypass the gate.
- If the representative requests a human, honor the request and transfer.

The current `/v1/ida/gate` route is the Ida demonstration signer with fictional demo credentials. Do not reuse it as a shared signer for unrelated agents or real organizations. A separate agent needs its own signer configuration, key custody, trust-anchor onboarding, and route isolation.

## 5. Configure the signed post-call evaluation

In ElevenLabs, configure the post-call webhook to:

```text
https://YOUR-API-HOST/v1/webhooks/elevenlabs/postcall
```

Enable HMAC authentication and store the generated webhook secret as `ELEVENLABS_WEBHOOK_SECRET`. The handler verifies the signature and timestamp before it accepts the transcript. The NHID engine evaluates the recorded turns; ElevenLabs' own evaluation grades remain vendor self-evaluation and are not treated as NHID evidence.

## 6. Deploy the demonstration API

Follow the complete, current deployment procedure in [`docs/elevenlabs-demo.md`](elevenlabs-demo.md). It documents the AWS SAM deployment, environment variables, provider setup, webhook signatures, rate limits, and test calls.

The demonstration uses environment variables or deployment secret parameters. Never commit API keys, webhook secrets, private keys, or real patient information.

The relevant configuration includes:

- `ELEVENLABS_API_KEY`
- `ELEVENLABS_AGENT_ID`
- `ELEVENLABS_PHONE_NUMBER_ID`
- `ELEVENLABS_WEBHOOK_SECRET`
- `IDA_AGENT_KEY_B64`
- `IDA_PRACTICE_KEY_B64`
- `NHID_TRUST_ANCHORS`

Generate the fictional Ida credentials with:

```bash
python scripts/ida_demo_credentials.py
```

Treat the printed values as secrets. Use them only for the fictional demonstration.

## 7. Sync the repository prompt to ElevenLabs

Set `ELEVENLABS_API_KEY` and `ELEVENLABS_AGENT_ID` in your shell or secret manager. Preview the change first:

```bash
python scripts/sync_agent_config.py --agent ida --dry-run
```

Then push the repository's prompt and configured voice/model settings:

```bash
python scripts/sync_agent_config.py --agent ida
```

The repository remains the source of truth. Do not edit the live provider prompt without bringing the change back into version control.

## 8. Test the behavior, not just the happy path

Before any real phone call, run:

```bash
python -m pytest tests/test_ida_reference_agent.py -q
python -m pytest tests/test_agent_to_agent.py -q
python scripts/verify_all.py
```

Then test with fictional data and a destination you control:

- The opening disclosure is spoken first.
- The agent asks about the claim without volunteering patient identifiers.
- An identifier is withheld until the gate explicitly allows the exact sentence.
- A wrong-scope, expired, revoked, untrusted, or call-mismatched delegation is denied.
- A gate timeout or HTTP error fails closed.
- The agent never claims to be a human or licensed professional.
- A human handoff request is honored.
- The post-call webhook rejects missing or invalid HMAC signatures.
- The transcript evaluation records what actually happened, not what the prompt instructed.

Real outbound calls can incur provider charges. Use a test number you control and follow your organization's call, recording, consent, and privacy requirements.

## Build your own variant

Start with [`examples/voice-agent/agent-prompt-template.md`](../examples/voice-agent/agent-prompt-template.md), then fork the Ida definition and adapt:

1. The administrative workflow (for example, eligibility or claim status).
2. The minimum data fields that workflow actually needs.
3. The delegation scope and lifetime.
4. The provider-specific webhook contract.
5. The handoff destination and failure behavior.
6. The tests that prove the agent cannot speak or act outside its permission.

The current hosted signer route is specific to Ida. A new agent must not share Ida's private keys or trust configuration. The generic `PracticeIssuer.delegate` primitive accepts a specific scope and TTL, but a production design still needs independent signer isolation, trust-anchor exchange, revocation handling, and reviewed key custody.

For the separate robot-to-robot extension, where the payer's AI answers the caller-agent, see [`docs/agent-to-agent-calls.md`](agent-to-agent-calls.md). That Vapi path is a distinct extension and should not be represented as the same deployment as Ida's ElevenLabs caller-agent.

## What this build does not establish

- It is not a production deployment or a claim that any payer or provider has adopted NHID-Clinical.
- It does not establish HIPAA compliance, a BAA, certification, or legal approval.
- The demonstration uses fictional patient details, a fictional practice, and demonstration keys.
- The NPI is not independently verified against NPPES.
- HSM/KMS-backed key custody and cross-organization trust-anchor discovery are open work.
- NHID-Clinical evaluates observable conduct at the interaction boundary. It does not validate clinical advice, transcription accuracy, model fairness, diagnosis, or treatment.

**Stage: Research.** This is a reproducible educational reference build. Use synthetic data only.

# Ida's pre-TTS output boundary

**Status: implementation added; not deployed or connected to the live Ida number.**

## Why the native agent path is insufficient

With native ElevenLabs Conversational AI, ElevenLabs hosts the model and its audio output. A model tool call is not a reliable pre-speech barrier: audio can already be streaming before a tool call is delivered. A prompt that says "call the gate first" is not a media control.

The new path uses ElevenLabs **Speech Engine with a custom LLM brain**. ElevenLabs sends finalized speech transcripts to our server; our server generates candidate text; ElevenLabs synthesizes speech only from text returned by our server. That puts NHID authorization before TTS. See the [ElevenLabs Speech Engine quickstart](https://elevenlabs.io/docs/eleven-api/guides/cookbooks/speech-engine) and [custom LLM integration for Twilio](https://elevenlabs.io/docs/eleven-agents/phone-numbers/twilio-integration/custom-llm-integration).

Twilio's bidirectional Media Streams use `<Connect><Stream>`: our application receives caller audio and sends agent audio back over its WebSocket. This makes the bridge the only route between ElevenLabs and the phone leg. See [Twilio Media Streams](https://www.twilio.com/docs/voice/media-streams) and [WebSocket messages](https://www.twilio.com/docs/voice/media-streams/websocket-messages).

## Required call path

The fixed AI disclosure is deliberately played by Twilio before the media stream is opened. The Speech Engine brain is initialized only after that TwiML step completes. The disclosure contains no patient information and does not need an NHID release token. Because Twilio speaks it before the ElevenLabs conversation starts, it is not part of the Speech Engine transcript. The bridge emits a structured `ida_disclosure_completed` event with the Twilio Call SID, ElevenLabs conversation ID, exact disclosure text, transport, and timestamp to its service logs. This is not yet a durable unified post-call audit record; log shipping and retention must be configured, and the event does not prove the human understood the disclosure.

```text
Outbound Twilio call
        |
        v
POST /incoming-call (signature validated)
        |
        v
Twilio <Say> fixed AI disclosure
        |
        v
Twilio <Connect><Stream>
        |
        v
NHID-controlled media bridge <----> ElevenLabs Speech Engine audio WebSocket
        |                                     ^
        |                                     |
        v                                     |
ElevenLabs Speech Engine brain WebSocket ----+
        |
        v
LLM generates complete candidate text
        |
        v
IdaSpeechOutputGate
        |
        +-- ida_gate: delegation + policy decision
        |
        +-- ida_release: consume exact one-use grant
        |
        v
session.send_response(approved_exact_text)
        |
        v
ElevenLabs TTS creates audio
        |
        v
Media bridge forwards audio to Twilio
```

No native ElevenLabs agent, provider first-message override, or other agent-controlled audio path may be enabled on this number. The media bridge forwards only audio produced by the Speech Engine conversation whose text response came from the gated brain.

## Code added

- `src/ida_speech_output_gate.py`: text-to-TTS boundary. It requires an affirmative gate decision, confirmed delegation, a release token, and successful one-use redemption bound to the exact session, turn, and utterance before calling `session.send_response`.
- `src/ida_speech_engine_brain.py`: server-side Speech Engine callbacks and OpenAI candidate-text generator. The tool-free prompt is `agents/ida_speech_engine_prompt.md`. The brain refuses to speak if the session was not initialized after the Twilio disclosure step and issues a short-lived audio permit only after exact release redemption.
- `scripts/ida_twilio_speech_bridge.py`: aiohttp service hosting the Twilio incoming-call webhook, bidirectional media WebSocket, and authenticated ElevenLabs brain WebSocket. It validates Twilio's webhook signature, uses a short-lived one-use stream token, verifies ElevenLabs' Speech Engine JWT and a separate shared secret, and drops any μ-law audio event without a live NHID audio permit.
- `middleware/src/media/UtteranceGatedMediaPipeline.ts`: provider-neutral final media enforcement component. Raw outbound audio is rejected; provider adapters must implement the transport and route all audio through the authorized-text renderer.
- `/v1/ida/speech-engine/call`: new rate-limited, Turnstile-protected Lambda route that asks Twilio to call the controlled bridge. It does not fall back to the legacy native ElevenLabs path.
- `requirements-voice.txt`: optional SDK and bridge dependencies; the core NHID API does not require them.
- `middleware/tests/test_ida_speech_output_gate.py` and `middleware/tests/test_ida_speech_engine_brain.py`: focused tests for denial, exact-text mismatch, wrong call/turn, and the pre-stream disclosure invariant.

## Configuration and deployment

The bridge is a long-lived WebSocket service. Do not deploy it as a Lambda function. It needs a public HTTPS/WSS endpoint and one process for the current in-memory one-use stream-token store.

Install the optional dependencies:

```bash
pip install -r requirements-voice.txt
```

Set these secrets/configuration values in the bridge service's secret store:

- `ELEVENLABS_API_KEY`
- `SPEECH_ENGINE_ID`
- `SPEECH_ENGINE_SHARED_SECRET`
- `OPENAI_API_KEY`
- `IDA_AGENT_KEY_B64` and `IDA_PRACTICE_KEY_B64` (demo signing keys from `scripts/ida_demo_credentials.py`)
- `NHID_TRUST_ANCHORS` (the fictional practice's public trust anchor, matching the demo issuer)
- `TWILIO_AUTH_TOKEN`
- `PUBLIC_BRIDGE_URL` (for example, `https://voice.example.org`)
- `PUBLIC_BRIDGE_WS_URL` (for example, `wss://voice.example.org/media-stream`)

Set `IDA_LLM_MODEL` optionally; default is `gpt-4.1-mini`.

Create and configure the resource with the repository script:

```bash
IDA_BRAIN_WS_URL=wss://voice.example.org/ws \
SPEECH_ENGINE_SHARED_SECRET='<same-secret-as-bridge>' \
python scripts/configure_ida_speech_engine.py
```

The script creates the Speech Engine, sets its brain WebSocket URL, configures
`x-api-key: <SPEECH_ENGINE_SHARED_SECRET>` as a request header, and sets ASR
input and TTS output to `ulaw_8000`, and enables the `agent_response_complete`
client event so the bridge can close each audio permit at the end of a response.
Optionally set `IDA_TTS_VOICE_ID` and `IDA_TTS_MODEL_ID` to select Ida's
ElevenLabs voice and model. It prints the new
engine ID; set that as `SPEECH_ENGINE_ID` in the bridge service. The bridge checks the shared secret
in addition to the SDK's ElevenLabs JWT verification. Disable any
provider-configured first message; Twilio's pre-stream disclosure is the only
initial greeting.

Build and run the container (inject secrets through the host's secret manager,
not a committed env file):

```bash
docker build -f Dockerfile.ida-voice-bridge -t nhid-ida-voice-bridge .
docker run --rm -p 3003:3003 --env-file <runtime-secret-file> nhid-ida-voice-bridge
```

The service exposes `GET /healthz` for the load balancer and binds to
`0.0.0.0:$PORT` (default 3003). Terminate TLS at the public load balancer and
forward WebSocket upgrades to this container.

For local debugging, the same service can be started directly:

```bash
python scripts/ida_twilio_speech_bridge.py
```

For the Lambda call-start route, deploy with:

- `TwilioAccountSid`
- `TwilioAuthToken`
- `IdaTwilioFromNumber` (voice-capable E.164 Twilio number)
- `IdaBridgePublicUrl` (same public HTTPS base URL as `PUBLIC_BRIDGE_URL`)
- `CloudflareTurnstileSecret`

Then call `POST /v1/ida/speech-engine/call` with the phone number and Turnstile token. The existing `POST /v1/demo/call` remains the legacy native ElevenLabs path and is **not** protected by this output boundary.

The bridge's stream tokens are process-local. With `UTTERANCE_RELEASE_TABLE` unset, the one-use release grants and gate challenges are also process-local; this is intentional for the single-process demo because gate and release run inside the same bridge. Do not scale this service horizontally until all one-use state is moved to shared atomic stores or requests are pinned to the issuing process.

## Still required before claiming live enforcement

1. Install/configure the ElevenLabs Speech Engine resource and deploy the bridge on a TLS/WSS host.
2. Configure a voice-capable Twilio number and deploy the Lambda parameters for the new call-start route.
3. Route a test call through `/v1/ida/speech-engine/call`; verify the Twilio webhook, Speech Engine brain, and media bridge all connect.
4. Run synthetic end-to-end cases: allowed utterance, denied utterance, release timeout, mutated text, replay, wrong call, barge-in, and provider disconnect.
5. Verify Twilio receives no agent audio on every denied/error case. Only then may NHID claim the live phone output is technically gated.
6. Switch the website demo from `/v1/demo/call` to `/v1/ida/speech-engine/call` only after those tests pass.

## Security boundary and claim discipline

This architecture gates the **text submitted to ElevenLabs TTS** and confines the resulting audio to the controlled Twilio bridge. It does not prove the callee's real-world identity, that an upstream assertion is true, or that an organization has legally authorized an exchange. It is a reference enforcement architecture using synthetic demo data, not a HIPAA compliance claim, production validation, or certification. The OpenAI Responses request sets `store=False`, but that setting is not a BAA, a HIPAA guarantee, or a substitute for vendor/privacy review. Do not send real patient information through this demo.

Until the bridge is deployed and end-to-end tested, the existing direct ElevenLabs Conversational AI setup remains a cooperative-agent demonstration and is **not** protected by this output boundary.

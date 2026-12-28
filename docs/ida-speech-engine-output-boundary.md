# Ida's pre-TTS output boundary

**Status: reference implementation in progress. Not deployed or connected to the live Ida number.**

## Why the native agent path is insufficient

With the native ElevenLabs Conversational AI setup, ElevenLabs hosts the model and its audio output. A tool call made by the model is not a reliable pre-speech barrier: audio can already be streaming before the tool call is delivered. A prompt that says "call the gate first" is not a media control.

The supported migration path is ElevenLabs **Speech Engine with a custom LLM brain**. ElevenLabs sends finalized speech transcripts to the application; the application generates the candidate text; ElevenLabs synthesizes speech from text returned by the application. That puts the application in control of the text before TTS. See the [ElevenLabs Speech Engine quickstart](https://elevenlabs.io/docs/eleven-api/guides/cookbooks/speech-engine) and [custom LLM integration for Twilio](https://elevenlabs.io/docs/eleven-agents/phone-numbers/twilio-integration/custom-llm-integration).

Twilio's bidirectional Media Streams use `<Connect><Stream>`: the application receives caller audio and sends agent audio back over its WebSocket. This makes the bridge the only route between ElevenLabs and the phone leg. See [Twilio Media Streams](https://www.twilio.com/docs/voice/media-streams) and [WebSocket messages](https://www.twilio.com/docs/voice/media-streams/websocket-messages).

## Required call path

```text
Payer representative
        |
        v
Twilio Programmable Voice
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
LLM generates candidate text
        |
        v
IdaSpeechOutputGate
        |
        +-- POST /v1/ida/gate (delegation + policy)
        |
        +-- POST /v1/ida/release (consume exact one-use grant)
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

No agent-controlled or provider-direct audio path may bypass the bridge. The brain sends no text to ElevenLabs TTS unless the exact text has passed both the gate and release redemption.

## Code added

- `src/ida_speech_output_gate.py`: the text-to-TTS boundary. It requires an affirmative gate decision, a confirmed delegation check, a release token, and a successful one-use redemption bound to the exact session, turn, and utterance before calling `session.send_response`.
- `src/ida_speech_engine_brain.py`: Speech Engine callbacks. It sends the fixed first disclosure through the same gate, waits for the media bridge to confirm playback, and refuses to answer while disclosure is pending or interrupted.
- `middleware/src/media/UtteranceGatedMediaPipeline.ts`: provider-neutral final media enforcement component. Raw outbound audio is rejected; provider adapters must implement the transport and route all audio through the authorized-text renderer.
- `middleware/tests/test_ida_speech_output_gate.py` and `middleware/tests/test_ida_speech_engine_brain.py`: tests for denial, exact-text mismatch, wrong call/turn, and disclosure playback acknowledgement.

The disclosure callback contract is deliberate: the media bridge calls `mark_disclosure_heard(conversation_id)` only after Twilio confirms playback with a mark acknowledgement. On barge-in or interrupted playback it calls `mark_disclosure_interrupted(conversation_id)`. A transcript arriving before the acknowledgement cannot make the system assume the disclosure was heard.

## Speech Engine brain callback wiring

The repo's brain is constructed from environment-backed services:

```python
from src.ida_speech_engine_brain import from_environment

brain = from_environment()

# Bind these callbacks to the ElevenLabs Speech Engine server:
# on_init(conversation_id, session) -> schedule brain.on_init(conversation_id, session)
# on_transcript(transcript, session) -> await brain.on_transcript(transcript, session)
# on_close(session) -> brain.on_close(session)
```

The default candidate-text generator uses the OpenAI Responses API with
`OPENAI_API_KEY` and `IDA_LLM_MODEL` (default `gpt-4.1-mini`). It reads
`agents/ida_speech_engine_prompt.md`, which intentionally contains no model-callable
gate/release tools: authorization is performed by the server-side controller, not
delegated to the model. The ElevenLabs Speech Engine's first-message override must
be disabled; the server sends the fixed disclosure through the same gate instead.

The disclosure acknowledgement callback must be wired to the Twilio bridge.
If the bridge and brain are separate processes, use an authenticated internal
callback or shared state; do not assume their in-memory state is shared.

## Still required before claiming live enforcement

1. Implement and deploy the Twilio WebSocket bridge and ElevenLabs Speech Engine brain server. The bridge must validate Twilio's `X-Twilio-Signature`, authenticate the ElevenLabs brain WebSocket, and handle media, interruption, mark, and stop events.
2. Create/configure an ElevenLabs Speech Engine resource for Ida, with 8 kHz μ-law input/output for the Twilio Media Streams path.
3. Change the Twilio number's voice webhook to the controlled `/incoming-call` endpoint. Remove the native direct-to-agent routing so there is no parallel audio path.
4. Configure the LLM provider and secrets in the server's secret store. No credentials belong in Git or chat.
5. Run end-to-end tests with synthetic data: allowed utterance, denied utterance, release timeout, mutated text, replay, wrong call, interrupted disclosure, barge-in, and provider disconnect.
6. Verify that Twilio receives no agent audio on every denied/error case. Only then may the project claim the live phone output is technically gated.

## Security boundary and claim discipline

This design gates the **text submitted to ElevenLabs TTS** and the resulting audio stream that the controlled bridge relays. It does not prove that the callee is who they claim to be, that an upstream assertion is true, or that a real organization has legally authorized the exchange. It is a reference enforcement architecture using synthetic demo data, not a HIPAA compliance claim, production validation, or certification.

The current direct ElevenLabs Conversational AI setup remains a cooperative-agent demonstration and is **not** protected by this output boundary until the migration above is deployed and tested.

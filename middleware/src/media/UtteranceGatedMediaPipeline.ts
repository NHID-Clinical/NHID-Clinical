import { createHash } from 'crypto';
import { MediaPacket } from '../types/index.js';
import { ComplianceStateMachine } from '../state/ComplianceStateMachine.js';
import { DisclosureHandler } from './DisclosureHandler.js';
import { MediaPipelineHandler } from './MediaPipelineHandler.js';
import { PHIGateway } from '../telemetry/PHIGateway.js';

/**
 * A redeemed release is the only source of text this media boundary may speak.
 * The redeemer must call POST /v1/ida/release; do not implement it as a local
 * boolean check or trust a model/tool response that was not verified server-side.
 */
export interface IdaReleaseRequest {
  release_token: string;
  session_id: string;
  turn_id: string;
  utterance: string;
}

export interface IdaReleaseResponse {
  released: boolean;
  utterance?: string;
  session_id?: string;
  turn_id?: string;
}

export type IdaReleaseRedeemer = (
  request: IdaReleaseRequest,
) => Promise<IdaReleaseResponse>;

/**
 * Trusted server-side TTS adapter. It must synthesize only the supplied
 * approved text and must not forward model/provider audio received elsewhere.
 * Returned buffers are the only audio this pipeline will transmit.
 */
export type ApprovedTextRenderer = (input: {
  utterance: string;
  session_uuid: string;
  turn_id: string;
}) => AsyncIterable<Buffer>;

export interface SpeakAuthorizedInput extends IdaReleaseRequest {
  /** Must identify the same middleware call that owns this media transport. */
  session_uuid: string;
}

export interface SpeakAuthorizedResult {
  frames_sent: number;
  utterance_sha256: string;
}

/**
 * Provider-neutral outbound audio policy-enforcement point.
 *
 * Unlike a prompt/tool convention, this class owns the final transmit() call:
 * arbitrary outbound packets are rejected, and approved speech is rendered
 * server-side only after the one-use release endpoint returns the exact
 * session, turn, and text. A Twilio/SIP/WebRTC adapter must route EVERY
 * outbound audio frame through this class and must not expose a parallel
 * provider-to-phone audio path.
 *
 * This class is not itself an ElevenLabs/Twilio adapter. Connecting it to a
 * live provider requires a transport adapter and a trusted TTS renderer.
 */
export abstract class UtteranceGatedMediaPipelineHandler extends MediaPipelineHandler {
  private speaking = false;

  constructor(
    stateMachine: ComplianceStateMachine,
    disclosureHandler: DisclosureHandler,
    phiGateway: PHIGateway,
    private readonly redeemRelease: IdaReleaseRedeemer,
    private readonly renderApprovedText: ApprovedTextRenderer,
  ) {
    super(stateMachine, disclosureHandler, phiGateway);
  }

  /** Raw provider/model audio has no release binding and is always rejected. */
  sendMedia(_packet: MediaPacket): void {
    throw new Error(
      'Unbound outbound audio is blocked. Use speakAuthorized() so NHID can redeem and bind the exact utterance first.',
    );
  }

  /**
   * Redeem the one-use grant, then synthesize and transmit only its exact text.
   * Any mismatch, denial, timeout, renderer failure, or state change fails
   * closed. Only one utterance may be active on a call at a time.
   */
  async speakAuthorized(input: SpeakAuthorizedInput): Promise<SpeakAuthorizedResult> {
    if (this.speaking) {
      throw new Error('An outbound utterance is already active for this call');
    }
    const session = this.stateMachine.getSession();
    this.stateMachine.requireTrusted('speakAuthorized');
    if (!input.session_uuid || input.session_uuid !== session.session_uuid) {
      throw new Error('Media session does not match the trusted call');
    }
    if (!input.release_token || !input.session_id || !input.turn_id ||
        typeof input.utterance !== 'string' || !input.utterance) {
      throw new Error('Release token, session, turn, and exact utterance are required');
    }

    this.speaking = true;
    try {
      const release = await this.redeemRelease({
        release_token: input.release_token,
        session_id: input.session_id,
        turn_id: input.turn_id,
        utterance: input.utterance,
      });
      if (
        release?.released !== true ||
        release.utterance !== input.utterance ||
        release.session_id !== input.session_id ||
        String(release.turn_id) !== String(input.turn_id)
      ) {
        throw new Error('NHID release was denied or did not match the exact utterance, call, and turn');
      }

      const digest = createHash('sha256').update(release.utterance, 'utf8').digest('hex');
      let framesSent = 0;
      for await (const payload of this.renderApprovedText({
        utterance: release.utterance,
        session_uuid: session.session_uuid,
        turn_id: input.turn_id,
      })) {
        this.stateMachine.requireTrusted('transmitAuthorizedSpeech');
        if (this.stateMachine.getSession().session_uuid !== input.session_uuid) {
          throw new Error('Call changed while authorized speech was being rendered');
        }
        if (!Buffer.isBuffer(payload) || payload.length === 0) {
          throw new Error('TTS renderer returned an invalid audio frame');
        }
        this.transmit({
          session_uuid: input.session_uuid,
          timestamp: Date.now(),
          payload,
          direction: 'outbound',
          turn_id: input.turn_id,
        });
        framesSent += 1;
      }
      if (framesSent === 0) {
        throw new Error('TTS renderer returned no audio frames');
      }
      return { frames_sent: framesSent, utterance_sha256: digest };
    } finally {
      this.speaking = false;
    }
  }
}

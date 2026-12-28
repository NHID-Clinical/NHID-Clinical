import {
  ApprovedTextRenderer,
  IdaReleaseRedeemer,
  UtteranceGatedMediaPipelineHandler,
} from '../src/media/UtteranceGatedMediaPipeline';
import { ComplianceStateMachine } from '../src/state/ComplianceStateMachine';
import { DisclosureHandler } from '../src/media/DisclosureHandler';
import { PHIGateway } from '../src/telemetry/PHIGateway';
import { CallerType, MediaPacket, NHIDMiddlewareConfig } from '../src/types';

const CONFIG: NHIDMiddlewareConfig = {
  nhid_uuid: 'NHID-TEST-AUDIO',
  agent_name: 'Ida',
  entity_name: 'Demo Practice',
  verification_timeout_ms: 5_000,
  acknowledgement_timeout_ms: 5_000,
};

class RecordingPipeline extends UtteranceGatedMediaPipelineHandler {
  readonly frames: MediaPacket[] = [];

  protected transmit(packet: MediaPacket): void {
    this.frames.push(packet);
  }
}

function makePipeline(
  redeemRelease: IdaReleaseRedeemer,
  renderApprovedText: ApprovedTextRenderer,
) {
  const state = new ComplianceStateMachine(CONFIG);
  state.identifyCaller('payer-rep', CallerType.AI_AGENT);
  state.markDisclosureComplete();
  state.trustCaller();
  const disclosure = new DisclosureHandler(CONFIG, state);
  const pipeline = new RecordingPipeline(
    state, disclosure, new PHIGateway(), redeemRelease, renderApprovedText,
  );
  return { state, pipeline };
}

const REQUEST = {
  release_token: 'one-time-token',
  session_id: 'elevenlabs-conversation-123',
  turn_id: '7',
  utterance: 'The claim was received on December 12.',
};

const approved = async (request: typeof REQUEST) => ({
  released: true,
  utterance: request.utterance,
  session_id: request.session_id,
  turn_id: request.turn_id,
});

const render: ApprovedTextRenderer = async function* ({ utterance }) {
  expect(utterance).toBe(REQUEST.utterance);
  yield Buffer.from([1, 2, 3]);
  yield Buffer.from([4, 5, 6]);
};

describe('UtteranceGatedMediaPipelineHandler', () => {
  test('redeems exact release before transmitting TTS frames', async () => {
    const redeem = jest.fn(approved);
    const { state, pipeline } = makePipeline(redeem, render);

    const result = await pipeline.speakAuthorized({
      ...REQUEST,
      session_uuid: state.getSession().session_uuid,
    });

    expect(redeem).toHaveBeenCalledWith(REQUEST);
    expect(result.frames_sent).toBe(2);
    expect(result.utterance_sha256).toMatch(/^[a-f0-9]{64}$/);
    expect(pipeline.frames).toHaveLength(2);
    expect(pipeline.frames.every((frame) =>
      frame.direction === 'outbound' && frame.turn_id === REQUEST.turn_id
    )).toBe(true);
  });

  test('blocks raw provider/model audio without a release', () => {
    const { state, pipeline } = makePipeline(approved, render);
    expect(() => pipeline.sendMedia({
      session_uuid: state.getSession().session_uuid,
      timestamp: Date.now(),
      payload: Buffer.from([1]),
      direction: 'outbound',
    })).toThrow(/Unbound outbound audio is blocked/);
    expect(pipeline.frames).toHaveLength(0);
  });

  test('fails closed when release is denied', async () => {
    const { state, pipeline } = makePipeline(
      async () => ({ released: false }),
      render,
    );
    await expect(pipeline.speakAuthorized({
      ...REQUEST, session_uuid: state.getSession().session_uuid,
    })).rejects.toThrow(/release was denied/);
    expect(pipeline.frames).toHaveLength(0);
  });

  test('fails closed when the redeemed sentence differs', async () => {
    const { state, pipeline } = makePipeline(
      async (request) => ({ ...await approved(request), utterance: 'A different sentence.' }),
      render,
    );
    await expect(pipeline.speakAuthorized({
      ...REQUEST, session_uuid: state.getSession().session_uuid,
    })).rejects.toThrow(/release was denied/);
    expect(pipeline.frames).toHaveLength(0);
  });

  test('fails closed when call or turn binding differs', async () => {
    const { state, pipeline } = makePipeline(
      async (request) => ({ ...await approved(request), turn_id: '8' }),
      render,
    );
    await expect(pipeline.speakAuthorized({
      ...REQUEST, session_uuid: state.getSession().session_uuid,
    })).rejects.toThrow(/release was denied/);
    expect(pipeline.frames).toHaveLength(0);
  });

  test('rejects a media session from another call before redemption', async () => {
    const redeem = jest.fn(approved);
    const { pipeline } = makePipeline(redeem, render);
    await expect(pipeline.speakAuthorized({
      ...REQUEST, session_uuid: 'different-call',
    })).rejects.toThrow(/does not match the trusted call/);
    expect(redeem).not.toHaveBeenCalled();
    expect(pipeline.frames).toHaveLength(0);
  });

  test('does not transmit when the call is not trusted', async () => {
    const redeem = jest.fn(approved);
    const state = new ComplianceStateMachine(CONFIG);
    const disclosure = new DisclosureHandler(CONFIG, state);
    const pipeline = new RecordingPipeline(state, disclosure, new PHIGateway(), redeem, render);
    await expect(pipeline.speakAuthorized({
      ...REQUEST, session_uuid: state.getSession().session_uuid,
    })).rejects.toThrow();
    expect(redeem).not.toHaveBeenCalled();
    expect(pipeline.frames).toHaveLength(0);
  });

  test('fails closed if the renderer produces no frames', async () => {
    const emptyRenderer: ApprovedTextRenderer = async function* () {};
    const { state, pipeline } = makePipeline(approved, emptyRenderer);
    await expect(pipeline.speakAuthorized({
      ...REQUEST, session_uuid: state.getSession().session_uuid,
    })).rejects.toThrow(/no audio frames/);
    expect(pipeline.frames).toHaveLength(0);
  });
});

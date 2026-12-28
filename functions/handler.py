"""Lambda handler for the NHID Clinical conformance check API."""
import logging
import json
import os
import re
import sys
from typing import Any, Optional

# When SAM packages with CodeUri: ., the repo root is /var/task.
# This insert ensures `src` and `adapters` are importable whether running locally or in Lambda.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.nhid_policy_engine_v1 import (  # noqa: E402
    POLICY_ENGINE_VERSION,
    NHID_SPEC_VERSION,
    evaluate_all,
)
from src.nhid_network_resilience import retry_with_backoff  # noqa: E402
from src.dbc01_review_routing import should_route_to_review  # noqa: E402

logger = logging.getLogger(__name__)

try:
    import httpx
    _HTTPX_OK = True
except ImportError:
    _HTTPX_OK = False

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TURNSTILE_SECRET_ENV = "CLOUDFLARE_TURNSTILE_SECRET"

#: Environment variable naming Ida's ElevenLabs agent. It used to be a
#: hard-coded ID; when that agent was deleted every outbound call failed with
#: an upstream error instead of saying the service was not set up. The prompt
#: and config are versioned in agents/ida_system_prompt.md and
#: agents/ida.config.json.
IDA_AGENT_ID_ENV = "ELEVENLABS_AGENT_ID"


def _outbound_call_config() -> Optional[tuple]:
    """(api_key, phone_number_id, agent_id) when every piece is configured and
    httpx is importable, else None."""
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    phone_number_id = os.environ.get("ELEVENLABS_PHONE_NUMBER_ID", "").strip()
    agent_id = os.environ.get(IDA_AGENT_ID_ENV, "").strip()
    if not (api_key and phone_number_id and agent_id and _HTTPX_OK):
        return None
    return api_key, phone_number_id, agent_id

#: Outbound demo calls cost real Twilio/ElevenLabs minutes, unlike every other
#: demo-suffixed route — these limits exist to cap that cost, not just deter bots.
_DEMO_CALL_RATE_LIMIT_WINDOW_SECONDS = 3600
_DEMO_CALL_IP_LIMIT = 5
_DEMO_CALL_PHONE_LIMIT = 3


def lambda_handler(event: dict, context) -> dict:
    """
    Routes:
      GET  /health                           — liveness probe, no API key required
      POST /v1/conformance/check             — evaluate an NHID event, API key required
      POST /v1/demo/check                    — same as conformance/check, no API key required
      POST /v1/adapters/vapi/check           — accepts native VAPI call payload, no API key
      POST /v1/adapters/twilio/check         — accepts native Twilio call payload, no API key
      POST /v1/adapters/vonage/check         — accepts native Vonage call payload, no API key
      POST /v1/adapters/retell/check         — accepts native Retell AI payload, no API key
      POST /v1/adapters/connect/check        — accepts Amazon Connect Contact Lens payload
      POST /v1/webhooks/call-progress        — turn-by-turn evaluation, no API key required
      POST /v1/gate/turn                     — pre-utterance gate for a CALLING agent: query params in, the engine's decision out, no API key required; checks a presented NHID-Auth passport (DLG-01) when trust anchors are configured
      POST /v1/gate/challenge                — a fresh verifier nonce for one call, which the agent signs to prove it holds its delegated key
      POST /v1/ida/gate                      — Ida's agent-side signer in front of /v1/gate/turn (demonstration credentials)
      GET  /v1/vendor/metrics/summary        — per-vendor metrics, API key required
      POST /v1/pilot/enroll                  — pilot request check; stores nothing, points to the email route
      POST /v1/cts/evaluate                  — run conformance test suite, no API key required
      POST /v1/webhooks/twilio-demo/voice    — scripted demo line TwiML, no API key (website demo, not framework)
      GET  /v1/demo/call-status              — live demo call status, no API key (website demo, not framework)
      POST /v1/demo/call                     — legacy native ElevenLabs demo call, Turnstile+rate-limited (no hard audio boundary)\n      POST /v1/ida/speech-engine/call        — Twilio call through the controlled Speech Engine media bridge, Turnstile+rate-limited
      POST /v1/demo/sms-opt-in               — web opt-in to text the starter-pack link, consent+Turnstile+rate-limited (website demo, not framework)
      POST /v1/webhooks/elevenlabs/postcall  — ElevenLabs post-call webhook for the Ida demo, HMAC-signed (ElevenLabs-Signature), no API key (website demo, not framework)
      POST /v1/identity/verify-passport      — verify an agent passport against a CALLER-SUPPLIED provider key: a consistency check, not a trust decision, no API key required
      POST /v2/identity/verify-passport      — verify against a SERVER-CONFIGURED trust anchor, with durable revocation and optional proof of possession, API key required
      POST /v1/identity/revoke-passport      — durably revoke a delegation_id, API key required
    """
    method = event.get("httpMethod", "POST")
    path = event.get("path", "")

    if method == "GET":
        if "/vendor/metrics/summary" in path:
            return _handle_metrics_summary(event)
        if "/demo/call-status" in path:
            return _handle_demo_call_status(event)
        return _ok({
            "status": "healthy",
            "policy_engine_version": POLICY_ENGINE_VERSION,
            "nhid_spec_version": NHID_SPEC_VERSION,
        })

    # Twilio scripted inbound demo line (website demo feature, not the framework)
    if "/webhooks/twilio-demo/voice" in path:
        from functions.twilio_demo_handler import _handle_twilio_demo_voice
        return _handle_twilio_demo_voice(event)

    # Starter-pack SMS web opt-in (website demo feature, not the framework)
    if "/demo/sms-opt-in" in path:
        return _handle_demo_sms_optin(event)

    # Controlled Ida Speech Engine call (Twilio media bridge; never native ElevenLabs).
    if "/ida/speech-engine/call" in path:
        return _handle_ida_speech_engine_call(event)

    # Ida outbound call demo (website demo feature, not the framework)
    if "/demo/call" in path:
        return _handle_demo_call(event)

    # ElevenLabs post-call webhook for the Ida outbound demo (website demo feature)
    if "/webhooks/elevenlabs/postcall" in path:
        from functions.elevenlabs_postcall_handler import _handle_elevenlabs_postcall_webhook
        return _handle_elevenlabs_postcall_webhook(event)

    # NHID-Auth v2 agent passport verification / revocation.
    # v2 is matched first: "/identity/verify-passport" is a substring of the
    # v2 path, so testing v1 first would swallow every v2 request.
    if "/v2/identity/verify-passport" in path:
        return _handle_verify_passport_v2(event)
    if "/identity/verify-passport" in path:
        return _handle_verify_passport(event)
    if "/identity/revoke-passport" in path:
        return _handle_revoke_passport(event)

    # Pilot enrollment
    if "/pilot/enroll" in path:
        return _handle_pilot_enroll(event)

    # Hosted CTS evaluation
    if "/cts/evaluate" in path:
        return _handle_cts_evaluate(event)

    # Pre-utterance gate for a calling agent (no DB writes, stateless)
    if "/gate/turn" in path:
        return _handle_gate_turn(event)
    if "/gate/challenge" in path:
        return _handle_gate_challenge(event)
    if "/ida/release" in path:
        return _handle_ida_release(event)
    if "/ida/gate" in path:
        return _handle_ida_gate(event)

    # Turn-by-turn call-progress webhook (no DB writes, stateless)
    if "/webhooks/call-progress" in path:
        return _handle_call_progress(event)

    # Vendor adapter routes
    if "/adapters/vapi/" in path:
        return _handle_vendor(event, "vapi")
    if "/adapters/twilio/" in path:
        return _handle_vendor(event, "twilio")
    if "/adapters/vonage/" in path:
        return _handle_vendor(event, "vonage")
    if "/adapters/retell/" in path:
        return _handle_vendor(event, "retell")
    if "/adapters/connect/" in path:
        return _handle_vendor(event, "connect")

    # Generic NHID event routes (/v1/conformance/check and /v1/demo/check)
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    if "event" not in body:
        return _error(400, "Missing required field: 'event'")

    session = body.get("session", {})
    policy_event = body["event"]

    try:
        decision = evaluate_all(session, policy_event)
    except Exception as exc:  # noqa: BLE001
        return _error(500, f"Policy evaluation failed: {exc}")

    return _ok(_decision_to_dict(decision, policy_event))


def _handle_vendor(event: dict, vendor: str) -> dict:
    """Parse a vendor-native payload, run the adapter, and evaluate conformance."""
    payload, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    try:
        if vendor == "vapi":
            from adapters.vapi_adapter import to_nhid_event
            session, policy_event = to_nhid_event(payload)
        elif vendor == "twilio":
            from adapters.twilio_adapter import to_nhid_event as _twilio_to_nhid
            session, policy_event = _twilio_to_nhid(payload)
        elif vendor == "vonage":
            from adapters.archive.vonage_adapter import to_nhid_event as _vonage_to_nhid
            session, policy_event = _vonage_to_nhid(payload)
        elif vendor == "retell":
            from adapters.archive.retell_adapter import to_nhid_event as _retell_to_nhid
            session, policy_event = _retell_to_nhid(payload)
        elif vendor == "connect":
            from adapters.archive.amazon_connect_adapter import to_nhid_event as _connect_to_nhid
            session, policy_event = _connect_to_nhid(payload)
        else:
            return _error(400, f"Unknown vendor: {vendor}")
    except Exception as exc:  # noqa: BLE001
        return _error(400, f"Adapter conversion failed: {exc}")

    try:
        decision = evaluate_all(session, policy_event)
    except Exception as exc:  # noqa: BLE001
        return _error(500, f"Policy evaluation failed: {exc}")

    result = _decision_to_dict(decision, policy_event)
    result["vendor"] = vendor
    return _ok(result)


def _handle_call_progress(event: dict) -> dict:
    """Turn-by-turn conformance evaluation. Stateless — caller maintains session_state."""
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    try:
        from adapters.call_progress_adapter import to_nhid_event
        session, policy_event = to_nhid_event(body)
    except (KeyError, ValueError) as exc:
        return _error(400, f"Invalid call-progress payload: {exc}")
    except Exception as exc:  # noqa: BLE001
        return _error(400, f"Adapter conversion failed: {exc}")

    try:
        decision = evaluate_all(session, policy_event)
    except Exception as exc:  # noqa: BLE001
        return _error(500, f"Policy evaluation failed: {exc}")

    result = _decision_to_dict(decision, policy_event)
    result["turn_index"] = body.get("turn_index", 0)
    result["session_id"] = body.get("session_id", "")
    return _ok(result)



#: Query-parameter spellings accepted for a boolean. The xAI agent tool form
#: sends strings only, so "true"/"false" is the contract; the rest are mercy.
_TRUE = frozenset({"true", "1", "yes", "y"})
_FALSE = frozenset({"false", "0", "no", "n", ""})

#: What the agent should do for each action. Derived from the enforcement
#: ladder; adds no outcome. The agent speaks `say_instead` only when the
#: decision is about disclosure.
_GATE_INSTRUCTION = {
    "DENY_DATA": "Do not ask for or accept protected information on this turn. "
                 "Identify yourself as an automated AI assistant first, then ask again.",
    "ESCALATE_HUMAN": "Transfer the call to a human now. Do not continue the request.",
    "DISCLOSE_IDENTITY": "State that you are an automated AI assistant before saying anything else.",
    "LOG_ONLY": "Proceed. A non-blocking finding was recorded for human review.",
    "CONTINUE_AI": "Proceed.",
}


def _parse_bool(raw, name: str) -> bool:
    value = str(raw if raw is not None else "").strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ValueError(f"{name} must be true or false, got {raw!r}")


def _handle_gate_turn(event: dict) -> dict:
    """POST /v1/gate/turn: parse the Lambda event, then hand the parameters to
    ``gate_turn``, which is the whole gate. The split exists so an in-process
    caller (the Grok realtime bridge) runs exactly the code the route runs,
    with no HTTP in between and nothing duplicated."""
    params = dict(event.get("queryStringParameters") or {})
    if not params:
        body, parse_error = _parse_json_body(event, allow_empty=True)
        if parse_error:
            return parse_error
        params = body or {}
    status, result = gate_turn(params)
    if status != 200:
        return _error(status, result["error"])
    return _ok(result)


#: escalation_outcome values the gate accepts, taken from the engine so the
#: vocabulary cannot drift. Anything else is a 400, not a silent None.
def _escalation_outcomes() -> frozenset:
    from src.nhid_policy_engine_v1 import _ESCALATION_HONORED, _NOT_HONORED_OUTCOMES
    return frozenset(_ESCALATION_HONORED) | frozenset(_NOT_HONORED_OUTCOMES)


def _gate_delegation(params: dict, session: dict, call_id: str):
    """Put a presented passport, and its answer to this call's challenge, into
    the session, and build the DelegationContext the gate evaluates with.

    Returns ``(status, error_body, context)``; ``error_body`` is None on success.
    The call binding is to ``call_id``, the gate's own session identifier, and
    the challenge comes from the gate's store, never from the request.
    """
    # Validate caller-controlled structure before checking deployment
    # configuration. A malformed credential is a 400 regardless of whether
    # this deployment has trust anchors; valid-looking credentials still fail
    # closed with 503 when the verifier is not configured.
    raw = params.get("passport")
    proof_raw = params.get("presentation_proof")
    try:
        if isinstance(raw, str):
            raw = json.loads(raw)
        if isinstance(proof_raw, str):
            proof_raw = json.loads(proof_raw)
        if not isinstance(raw, dict):
            raise ValueError("passport must be an object")
        from src.agent_identity import (
            AgentIdentityManager, AgentPassport, Delegation, PresentationProof,
        )
        passport = AgentPassport(
            delegation=Delegation.from_json(json.dumps(raw["delegation"])),
            signature_b64=raw["signature_b64"],
            agent_signature_b64=raw["agent_signature_b64"],
        )
        proof = PresentationProof(**proof_raw) if proof_raw is not None else None
    except Exception as exc:  # noqa: BLE001
        return 400, {"error": f"Invalid passport or presentation_proof: {exc}"}, None

    resolver = _configured_trust_anchors()
    if resolver is None:
        return 503, {"error": "This gate has no trust anchors configured "
                              f"({_TRUST_ANCHOR_ENV}), so it cannot check a passport."}, None

    from src.gate_challenges import CHALLENGES
    from src.nhid_policy_engine_v1 import DelegationContext

    session["agent_passport"] = passport
    session["identity_manager"] = AgentIdentityManager()
    # The engine treats a missing challenge as a misconfiguration and denies,
    # which is the right answer for an agent that never asked for one.
    nonce = CHALLENGES.current(call_id)
    if nonce:
        session["verifier_nonce"] = nonce
        session["presentation_proof"] = proof
    try:
        import nhid_event_store as store
        revocation_checker = store.is_delegation_revoked
    except Exception:  # noqa: BLE001
        revocation_checker = None
    context = DelegationContext(
        resolver=resolver,
        require_delegation=True,
        enforce_scope=True,
        require_call_binding=True,
        require_possession_proof=True,
        revocation_checker=revocation_checker,
    )
    return 200, None, context


def gate_challenge(params: dict) -> tuple[int, dict]:
    """POST /v1/gate/challenge: a fresh verifier nonce for one call.

    The agent signs it with its delegated key and presents the result as
    ``presentation_proof`` on each gate turn of that call.
    """
    call_id = str((params or {}).get("session_id") or "").strip()
    if not call_id:
        return 400, {"error": "session_id is required"}
    if len(call_id) > 200:
        return 400, {"error": "session_id is longer than 200 characters"}
    from src.gate_challenges import CHALLENGES
    try:
        nonce, expires_at = CHALLENGES.issue(call_id)
    except OverflowError as exc:
        return 503, {"error": str(exc)}
    return 200, {"session_id": call_id, "verifier_nonce": nonce, "expires_at": expires_at}


def _handle_gate_challenge(event: dict) -> dict:
    params = dict(event.get("queryStringParameters") or {})
    if not params:
        body, parse_error = _parse_json_body(event, allow_empty=True)
        if parse_error:
            return parse_error
        params = body or {}
    status, result = gate_challenge(params)
    if status != 200:
        return _error(status, result["error"])
    return _ok(result)


_IDA_SIGNER = None


def ida_gate(params: dict) -> tuple[int, dict]:
    """POST /v1/ida/gate: Ida's agent-side signer in front of the payer gate.

    Ida's ElevenLabs tool calls this instead of /v1/gate/turn. It gets her
    per-call delegation, answers the gate's challenge with her key, and
    presents both with the planned sentence. See src/reference_agent.py.
    """
    global _IDA_SIGNER
    from src.reference_agent import from_environment
    if _IDA_SIGNER is None:
        _IDA_SIGNER = from_environment()
    if _IDA_SIGNER is None:
        return 503, {"error": "Ida's demonstration credentials are not configured "
                              "(scripts/ida_demo_credentials.py)."}
    status, result = _IDA_SIGNER.gate(params or {}, get_challenge=gate_challenge, payer_gate=gate_turn)
    if status != 200:
        return status, result
    if result.get("allowed") is True and result.get("delegation_checked") is True:
        try:
            from src.ida_release_service import issue
            token, expires_at = issue(
                session_id=str(result["session_id"]),
                turn_id=str(result["turn_index"]),
                utterance=str(params["turn"]),
            )
        except Exception as exc:
            logger.error("Ida release issue failed: %s", exc)
            return 503, {"error": "Release service unavailable; do not speak."}
        result["release_token"] = token
        result["release_expires_at"] = expires_at
    else:
        result["release_token"] = None
    result["release_required"] = True
    return status, result


def ida_release(params: dict) -> tuple[int, dict]:
    params = params or {}
    required = ("release_token", "session_id", "turn_id", "utterance")
    if any(not params.get(key) for key in required):
        return 400, {"error": "release_token, session_id, turn_id, and utterance are required"}
    try:
        from src.ida_release_service import consume
        utterance = consume(
            token=str(params["release_token"]),
            session_id=str(params["session_id"]),
            turn_id=str(params["turn_id"]),
            utterance=params["utterance"],
        )
    except Exception as exc:
        logger.error("Ida release consume failed: %s", exc)
        return 503, {"error": "Release service unavailable; do not speak."}
    if utterance is None:
        return 403, {"error": "Release denied, expired, mismatched, or already consumed"}
    return 200, {"released": True, "utterance": utterance,
                 "session_id": params["session_id"], "turn_id": str(params["turn_id"])}


def _handle_ida_release(event: dict) -> dict:
    params = dict(event.get("queryStringParameters") or {})
    if not params:
        body, parse_error = _parse_json_body(event, allow_empty=True)
        if parse_error:
            return parse_error
        params = body or {}
    status, result = ida_release(params)
    if status != 200:
        return _error(status, result["error"])
    return _ok(result)


def _handle_ida_gate(event: dict) -> dict:
    params = dict(event.get("queryStringParameters") or {})
    if not params:
        body, parse_error = _parse_json_body(event, allow_empty=True)
        if parse_error:
            return parse_error
        params = body or {}
    status, result = ida_gate(params)
    if status != 200:
        return _error(status, result["error"])
    return _ok(result)


def _gate_records(raw) -> list:
    """The `records` gate parameter, validated: only keyed record references."""
    from src.record_ref import validate_records

    if raw is None or raw == "":
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return []
    return validate_records(raw if isinstance(raw, list) else [])


def gate_turn(params: dict) -> tuple[int, dict]:
    """Pre-utterance gate for an agent that is the CALLER.

    The call-progress webhook was written receiver-side: the human asks, the
    agent discloses, so it runs PHI detection only on ``speaker == "user"``
    turns. An agent that places the call is the one asking. Labelling its
    turns honestly as ``agent`` meant PDX-01 never saw the request — the gate
    caught a missing disclosure but not the data request it exists to stop.

    This takes what the agent is *about to say* and runs the agent's own
    planned utterance through the same PHI detection a human's turn gets. The
    decision is ``evaluate_all``'s; this function reshapes the request and the
    response and computes nothing of its own.

    Returns ``(status, body)``: 200 with the decision, or 4xx/5xx with
    ``{"error": reason}``. A caller that is not an HTTP route (the Grok
    realtime bridge) calls this directly and must treat anything other than
    ``(200, body with action in CONTINUE_AI/LOG_ONLY and allowed True)`` as
    DENY_DATA. That rule lives in the caller, because the gate cannot know
    whether its answer arrived.

    Parameters (query string, or a JSON body with the same keys):
      session_id             call identifier (required)
      turn                   the agent's planned utterance (required)
      disclosed              has the agent already identified itself on an
                             EARLIER turn of this call: true/false (default false)
      turn_index             0-based turn number (default 0)
      heard                  what the other party just said (optional). EIT-01
                             reads the request for a human from here; PDX-01 reads
                             protected data the other party volunteers from here.
      disclosed_at           ISO 8601 time of the earlier disclosure (optional;
                             defaults to one second ago when disclosed=true)
      actor_id               stable identifier of the agent (optional; the audit
                             trail's actor; defaults to ``agent-<session_id>``).
                             An identifier, never evidence of authority.
      escalation_outcome     result of an escalation the other party requested on
                             an earlier turn: one of the engine's honored or
                             not-honored outcomes (optional). This is how a failed
                             transfer becomes visible to EIT-01; without it the
                             engine can only say the outcome is unknown.
      passport               the agent's NHID-Auth v2 AgentPassport, as
                             {delegation, signature_b64, agent_signature_b64}
                             (optional). When present, DLG-01 runs: against this
                             deployment's NHID_TRUST_ANCHORS, bound to this call's
                             session_id, with proof of possession required and the
                             delegation's scope constraining PDX-01. No trust
                             anchors configured: 503, never a silent pass.
      presentation_proof     the agent's signature over this call's challenge
                             (POST /v1/gate/challenge), as
                             {delegation_id, verifier_nonce, issued_at, signature_b64}.
                             The challenge itself is the gate's, never the caller's.
      records                keyed references to the records this turn names, as
                             src/record_ref.py builds them: a list of
                             {kind, ref: "hmac-sha256:...", kid, disposition}
                             (optional; JSON text in a query string). The payer
                             computes them with its own key; anything that is not
                             a keyed hash is dropped, never logged. They are
                             recorded in the turn's PHI_ACCESS_ATTEMPT audit event.
      counterparty           who answered the call: human_operator (default) or
                             ai_agent. With ai_agent the engine also applies its
                             bot-to-bot rule (docs/agent-to-agent-calls.md). It
                             says who is on the other end; it grants nothing.

    Field mapping, so the engine sees the right party in each slot:
      input_payload.speech_text                  <- heard   (the counterparty)
      healthcare_governance.identity_assertion_text <- turn  (the agent's own words; DBC-01)
      healthcare_governance.phi_accessed         <- fields the agent's turn asks for,
                                                    in the engine's own field names
      healthcare_governance.escalation_outcome   <- escalation_outcome
      session.disclosure_established_prior       <- disclosed (the same-turn PDX-01 rule
                                                    needs the harness to say so)

    As with the call-progress route, prior-disclosure state is the caller's
    own report. The gate records what the agent asserts and judges this turn.
    """
    params = dict(params or {})
    session_id = str(params.get("session_id") or "").strip()
    turn = str(params.get("turn") or "").strip()
    if not session_id:
        return 400, {"error": "session_id is required"}
    if not turn:
        return 400, {"error": "turn is required: the text the agent is about to say"}
    if len(turn) > 4000:
        return 400, {"error": "turn is longer than 4000 characters"}
    heard = str(params.get("heard") or "").strip()
    if len(heard) > 4000:
        return 400, {"error": "heard is longer than 4000 characters"}
    actor_id = str(params.get("actor_id") or "").strip() or f"agent-{session_id}"
    if len(actor_id) > 200:
        return 400, {"error": "actor_id is longer than 200 characters"}
    escalation_outcome = str(params.get("escalation_outcome") or "").strip().lower() or None
    if escalation_outcome is not None and escalation_outcome not in _escalation_outcomes():
        return 400, {"error": f"escalation_outcome must be one of "
                              f"{sorted(_escalation_outcomes())}, got {escalation_outcome!r}"}
    counterparty = str(params.get("counterparty") or "human_operator").strip().lower()
    if counterparty not in ("human_operator", "ai_agent"):
        return 400, {"error": "counterparty must be human_operator or ai_agent, "
                              f"got {counterparty!r}"}
    try:
        disclosed = _parse_bool(params.get("disclosed"), "disclosed")
        turn_index = int(params.get("turn_index") or 0)
    except (TypeError, ValueError) as exc:
        return 400, {"error": f"Invalid gate parameters: {exc}"}
    if turn_index < 0 or turn_index > 10_000:
        return 400, {"error": "turn_index must be between 0 and 10000"}

    from datetime import datetime, timedelta, timezone
    from adapters.call_progress_adapter import to_nhid_event

    now = datetime.now(timezone.utc)
    disclosed_at = None
    if disclosed:
        disclosed_at = str(params.get("disclosed_at") or (now - timedelta(seconds=1)).isoformat())

    try:
        session, policy_event = to_nhid_event({
            "session_id": session_id,
            "turn_index": turn_index,
            "speaker": "agent",
            "text": turn,
            "actor_id": actor_id,
            "session_state": {
                "turn_count": turn_index + 1,
                "disclosure_timestamp": disclosed_at,
                "escalation_available": True,
            },
        })
    except (KeyError, ValueError) as exc:
        return 400, {"error": f"Invalid gate payload: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return 400, {"error": f"Adapter conversion failed: {exc}"}

    # Caller-side orientation (src/call_replay.py, shared with the post-call
    # replay). The agent's planned words are the data request and the identity
    # assertion; `heard` is the representative's words, where EIT-01 finds a
    # request for a person and PDX-01 finds data the representative
    # volunteers. The gate is the harness, so it says whether disclosure was
    # already established.
    from src.call_replay import orient_calling_agent
    orient_calling_agent(session, policy_event, agent_text=turn,
                         disclosed_before=disclosed, heard=heard)
    governance = policy_event["healthcare_governance"]
    policy_event["counterparty_type"] = counterparty
    records = _gate_records(params.get("records"))
    if records:
        governance["records"] = records
    # A reported transfer result. The engine reads the outcome before anything
    # else on the turn, so a failed transfer is a CRITICAL EIT-01 finding here
    # and an honored one settles the request. Only the gate receives one.
    if escalation_outcome is not None:
        governance["escalation_outcome"] = escalation_outcome
        governance["escalation_timestamp"] = governance.get("escalation_timestamp") or now.isoformat()

    delegation_context = None
    if params.get("passport") is not None:
        status, problem, delegation_context = _gate_delegation(params, session, session_id)
        if problem is not None:
            return status, problem

    try:
        decision = evaluate_all(session, policy_event, delegation_context)
    except Exception as exc:  # noqa: BLE001
        return 500, {"error": f"Policy evaluation failed: {exc}"}

    result = _decision_to_dict(decision, policy_event)
    action = result["action"]
    result["allowed"] = action in ("CONTINUE_AI", "LOG_ONLY")
    result["instruction"] = _GATE_INSTRUCTION.get(action, "Do not proceed.")
    if action in ("DENY_DATA", "DISCLOSE_IDENTITY"):
        from functions.demo_scripts import COMPLIANT_SCRIPT
        result["say_instead"] = COMPLIANT_SCRIPT[0]["text"]
    else:
        result["say_instead"] = None
    result["session_id"] = session_id
    result["turn_index"] = turn_index
    result["disclosed"] = disclosed
    result["actor_id"] = actor_id
    result["counterparty"] = counterparty
    result["phi_requested"] = governance["phi_accessed"]
    result["records"] = governance.get("records", [])
    result["delegation_checked"] = delegation_context is not None
    # The HMAC over the ATR-01 record for this turn, when the engine built one.
    # None means ATR-01 found the envelope incomplete and no trail was signed.
    trail = getattr(decision, "audit_trail", None)
    events = getattr(trail, "events", None) or []
    result["evidence_hash"] = getattr(events[-1], "evidence_hash", None) if events else None
    result["persisted"] = _persist_gate_turn(session_id, actor_id, result)
    return 200, result


# Gate sessions are stored under this prefix. Tenant ids cannot start with "_"
# (nhid_api_auth._TENANT_ID), so a gate session never shares a chain with a
# customer's /v1/audit/log session.
GATE_AUDIT_PREFIX = "_gate"


def _persist_gate_turn(session_id: str, actor_id: str, result: dict):
    """Keep this turn's decision in the audit store, refused turns included.

    The gate's ATR-01 trail used to live only in the response, so the record an
    impersonator asked about was gone once the call ended. When AUDIT_STORE_PATH
    is set, each turn is now appended to the signed, chained store (and kept for
    its retention period, six years by default). Returns True when it landed,
    False when a configured store refused it (logged), None when no store is
    configured. The gate's decision never depends on this write.
    """
    if not (os.environ.get("AUDIT_STORE_PATH") or "").strip():
        return None
    payload = {
        "turn_index": result.get("turn_index"),
        "action": result.get("action"),
        "allowed": result.get("allowed"),
        "reason_code": result.get("reason_code"),
        "phi_requested": result.get("phi_requested"),
        "records": result.get("records") or [],
        "counterparty": result.get("counterparty"),
        "delegation_checked": result.get("delegation_checked"),
        "engine_evidence_hash": result.get("evidence_hash"),
    }
    try:
        import nhid_audit_export
        store = nhid_audit_export.get_store()
        with nhid_audit_export._log_lock:
            landed, _ = store.append(
                f"{GATE_AUDIT_PREFIX}/{session_id}", "GATE_TURN", actor_id,
                GATE_AUDIT_PREFIX, payload)
    except Exception as exc:  # noqa: BLE001 - reported, never raised into the call
        logger.error("gate turn for session %r was not persisted: %s", session_id, exc)
        return False
    if not landed:
        logger.error("gate turn for session %r was not persisted", session_id)
    return bool(landed)


def _handle_metrics_summary(event: dict) -> dict:
    """Per-vendor conformance metrics. vendor_id from query string."""
    params = event.get("queryStringParameters") or {}
    vendor_id = (params.get("vendor_id") or "").strip()
    if not vendor_id:
        return _error(400, "Missing required query parameter: vendor_id")

    days_raw = params.get("days", "30")
    try:
        days = max(1, min(365, int(days_raw)))
    except (TypeError, ValueError):
        return _error(400, "Invalid 'days' parameter")

    try:
        import nhid_event_store as store
        metrics = store.get_vendor_metrics(vendor_id, days)
    except Exception as exc:  # noqa: BLE001
        return _error(500, f"Metrics query failed: {exc}")

    return _ok(metrics)


def _verify_turnstile(token: str) -> bool:
    """Verify a Cloudflare Turnstile token server-side. False on any failure
    (missing token, missing secret, network error, or Cloudflare rejection) —
    callers should treat that as "reject the request", not "skip the check"."""
    if not token:
        return False
    secret = os.environ.get(TURNSTILE_SECRET_ENV, "")
    if not secret or not _HTTPX_OK:
        return False

    @retry_with_backoff(max_attempts=3)
    def _post():
        resp = httpx.post(
            TURNSTILE_VERIFY_URL,
            data={"secret": secret, "response": token},
            timeout=10.0,
        )
        resp.raise_for_status()
        return resp

    try:
        return bool(_post().json().get("success"))
    except Exception:  # noqa: BLE001
        return False


def _source_ip(event: dict) -> str:
    identity = (event.get("requestContext") or {}).get("identity") or {}
    return identity.get("sourceIp") or "unknown"


#: Starter-pack SMS web opt-in — sends real SMS, so rate-limit per IP/number.
_SMS_OPTIN_IP_LIMIT = 5
_SMS_OPTIN_PHONE_LIMIT = 3


def _handle_demo_sms_optin(event: dict) -> dict:
    """Web opt-in: a visitor submits their number + explicit consent on the
    site's /sms-opt-in.html form to receive the one-time starter-pack link by
    text. CAPTCHA- and rate-limited; sends a real SMS via functions.twilio_sms.
    The submitted consent + this server-side gate are the documented A2P 10DLC
    opt-in for the campaign."""
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    # Explicit opt-in consent is mandatory — never text without it.
    if not body.get("consent"):
        return _error(400, "Consent is required to receive a text message")

    if not _verify_turnstile(str(body.get("turnstile_token", ""))):
        return _error(400, "CAPTCHA verification failed")

    phone = str(body.get("phone", "")).strip()
    if not phone:
        return _error(400, "Missing required field: 'phone'")

    digits = re.sub(r"\D", "", phone)
    if not digits.startswith("1"):
        digits = "1" + digits
    if len(digits) != 11:
        return _error(400, "Phone number must be a valid US number in E.164 format")
    e164 = "+" + digits

    from functions import rate_limiter
    if not rate_limiter.check_and_increment(
        f"smsoptin-ip:{_source_ip(event)}",
        limit=_SMS_OPTIN_IP_LIMIT,
        window_seconds=_DEMO_CALL_RATE_LIMIT_WINDOW_SECONDS,
    ):
        return _error(429, "Rate limit exceeded. Please try again later.")
    if not rate_limiter.check_and_increment(
        f"smsoptin-phone:{e164}",
        limit=_SMS_OPTIN_PHONE_LIMIT,
        window_seconds=_DEMO_CALL_RATE_LIMIT_WINDOW_SECONDS,
    ):
        return _error(429, "This number has requested too many texts recently.")

    from functions import twilio_sms
    if not twilio_sms.sms_enabled() or not _HTTPX_OK:
        return _error(503, "SMS service not configured")

    try:
        sent = twilio_sms.send_sms(e164, twilio_sms.starter_pack_body())
    except Exception as exc:  # noqa: BLE001
        return _error(502, f"SMS send failed: {exc}")
    if not sent:
        return _error(502, "SMS send failed")

    return _ok({"status": "sent"})


def _handle_ida_speech_engine_call(event: dict) -> dict:
    """Start Ida through Twilio's controlled Speech Engine media bridge.

    This route never falls back to the native ElevenLabs direct-call integration.
    It requires an explicitly configured Twilio voice number and bridge URL.
    """
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
    from_number = os.environ.get("IDA_TWILIO_FROM_NUMBER", "").strip()
    bridge_url = os.environ.get("IDA_BRIDGE_PUBLIC_URL", "").strip().rstrip("/")
    if not all((account_sid, auth_token, from_number, bridge_url, _HTTPX_OK)):
        return _error(503, "Ida Speech Engine Twilio bridge is not configured")

    if not _verify_turnstile(str(body.get("turnstile_token", ""))):
        return _error(400, "CAPTCHA verification failed")

    phone = str(body.get("phone", "")).strip()
    if not phone:
        return _error(400, "Missing required field: 'phone'")
    digits = re.sub(r"\D", "", phone)
    if not digits.startswith("1"):
        digits = "1" + digits
    if not re.fullmatch(r"1[2-9]\d{2}[2-9]\d{6}", digits):
        return _error(400, "Phone number must be a valid US number in E.164 format")
    if not re.fullmatch(r"\+1[2-9]\d{2}[2-9]\d{6}", from_number):
        return _error(503, "Ida voice number must be a valid US E.164 Twilio number")
    e164 = "+" + digits

    from functions import rate_limiter
    if not rate_limiter.check_and_increment(
        f"ip:{_source_ip(event)}", limit=_DEMO_CALL_IP_LIMIT,
        window_seconds=_DEMO_CALL_RATE_LIMIT_WINDOW_SECONDS,
    ):
        return _error(429, "Rate limit exceeded. Please try again later.")
    if not rate_limiter.check_and_increment(
        f"phone:{e164}", limit=_DEMO_CALL_PHONE_LIMIT,
        window_seconds=_DEMO_CALL_RATE_LIMIT_WINDOW_SECONDS,
    ):
        return _error(429, "This phone number has received too many demo calls recently.")

    try:
        response = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Calls.json",
            data={
                "To": e164,
                "From": from_number,
                "Url": bridge_url + "/incoming-call",
                "Method": "POST",
            },
            auth=(account_sid, auth_token),
            timeout=15.0,
        )
        response.raise_for_status()
        result = response.json()
    except Exception as exc:  # noqa: BLE001
        logger.error("Ida Speech Engine outbound call failed: %s", type(exc).__name__)
        return _error(502, "Twilio could not start the Ida Speech Engine call")

    return _ok({
        "status": "dialing",
        "call_id": result.get("sid", ""),
        "provider": "twilio-media-streams",
    })


def _handle_demo_call(event: dict) -> dict:
    """Trigger an outbound ElevenLabs (Ida) call to the provided phone
    number. The one demo route with real per-call Twilio/ElevenLabs cost --
    gated by Turnstile CAPTCHA and per-IP/per-number rate limits before any
    network call is made."""
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    # Configuration first: an unconfigured service answers 503 before the
    # Turnstile check or the rate limiter makes any network call.
    config = _outbound_call_config()
    if config is None:
        return _error(503, "Outbound call service not configured")
    api_key, phone_number_id, agent_id = config

    if not _verify_turnstile(str(body.get("turnstile_token", ""))):
        return _error(400, "CAPTCHA verification failed")

    phone = str(body.get("phone", "")).strip()
    if not phone:
        return _error(400, "Missing required field: 'phone'")

    digits = re.sub(r"\D", "", phone)
    if not digits.startswith("1"):
        digits = "1" + digits
    if len(digits) != 11:
        return _error(400, "Phone number must be a valid US number in E.164 format")
    e164 = "+" + digits

    from functions import rate_limiter
    if not rate_limiter.check_and_increment(
        f"ip:{_source_ip(event)}", limit=_DEMO_CALL_IP_LIMIT, window_seconds=_DEMO_CALL_RATE_LIMIT_WINDOW_SECONDS
    ):
        return _error(429, "Rate limit exceeded. Please try again later.")
    if not rate_limiter.check_and_increment(
        f"phone:{e164}", limit=_DEMO_CALL_PHONE_LIMIT, window_seconds=_DEMO_CALL_RATE_LIMIT_WINDOW_SECONDS
    ):
        return _error(429, "This phone number has received too many demo calls recently.")

    url = f"https://api.elevenlabs.io/v1/convai/phone-numbers/{phone_number_id}/outbound-call"

    @retry_with_backoff(max_attempts=3)
    def _post():
        resp = httpx.post(
            url,
            json={"agent_id": agent_id, "to_number": e164},
            headers={"xi-api-key": api_key},
            timeout=10.0,
        )
        resp.raise_for_status()
        return resp

    try:
        resp_body = _post().json()
    except Exception as exc:  # noqa: BLE001
        return _error(502, f"Outbound call failed: {exc}")

    return _ok({
        "status": "dialing",
        "call_id": resp_body.get("call_id", resp_body.get("conversation_id", "")),
    })


def _handle_demo_call_status(event: dict) -> dict:
    """Live status for the Twilio scripted demo line. Polled by the website.

    session_id="latest" looks up whichever demo call is most recently in
    progress — visitors watching the site don't know their own call's
    Twilio CallSid, so this lets anyone watch the live call without typing
    anything in.
    """
    params = event.get("queryStringParameters") or {}
    session_id = (params.get("session_id") or "").strip()
    if not session_id:
        return _error(400, "Missing required query parameter: session_id")

    from functions import demo_status_store
    if session_id == "latest":
        session_id = demo_status_store.LATEST_SESSION_KEY

    try:
        status = demo_status_store.get_status(session_id)
    except Exception as exc:  # noqa: BLE001
        return _error(500, f"Status lookup failed: {exc}")

    return _ok(status)


def _handle_pilot_enroll(event: dict) -> dict:
    """Pilot request: validates it and says where to send it. Stores nothing.

    It used to answer "enrolled" with a fresh pilot id while recording nothing
    and notifying no one. It now says plainly that the request was not
    recorded and points to the real route: the site's "Request a shadow pilot"
    email (tests/test_pilot_request_honesty.py).
    """
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    org_name = str(body.get("org_name", "")).strip()
    contact_email = str(body.get("contact_email", "")).strip()
    if not org_name:
        return _error(400, "Missing required field: 'org_name'")
    if not contact_email or "@" not in contact_email:
        return _error(400, "Missing or invalid field: 'contact_email'")

    return _ok({
        "org_name": org_name,
        "status": "not_recorded",
        "detail": ("This endpoint does not store requests. To request a Tier 0 shadow "
                   "pilot, email contact@nhid-clinical.org."),
        "contact": "contact@nhid-clinical.org",
        "next_steps_url": "https://nhid-clinical.org/shadow-evaluation-guide.html",
        "next_steps": [
            "Email contact@nhid-clinical.org with your organization, your role and your "
            "approximate provider-line call volume",
            "Read the shadow evaluation guide",
            "Run the Tier 0 kit on your own de-identified transcripts (nhid pilot)",
        ],
    })


def _handle_cts_evaluate(event: dict) -> dict:
    """Run the NHID CTS YAML test cases and return structured results."""
    body, parse_error = _parse_json_body(event, allow_empty=True)
    if parse_error:
        return parse_error

    test_ids = body.get("test_ids") or None
    if test_ids is not None and not isinstance(test_ids, list):
        return _error(400, "'test_ids' must be a list of strings")

    try:
        from src.cts_runner import run_cts
        report = run_cts(test_ids=test_ids)
    except Exception as exc:  # noqa: BLE001
        return _error(500, f"CTS evaluation failed: {exc}")

    return _ok(report)


def _handle_verify_passport(event: dict) -> dict:
    """Check an agent passport against a provider key the **caller** supplies.

    **This is a consistency check, not a trust decision**, and the response
    says so in its `trust` field. The route is handed both the passport and
    the key it should verify against, so a `valid: true` means only that those
    two agree. It cannot mean the issuer is trusted: the caller chose the
    issuer. Anyone can mint a keypair, sign a delegation naming any NPI, and
    get `valid: true` from this route.

    For an answer that depends on who the signer is, use
    `/v2/identity/verify-passport`, which resolves the provider key from this
    deployment's configured trust anchors and refuses a caller-supplied one.

    AgentIdentityManager.verify_passport() only checks its own in-memory
    revocation dicts, which are empty on every fresh Lambda invocation — so
    this also checks nhid_event_store's durable revoked_delegations table,
    which is the revocation store of record across invocations. Note that the
    durable check is best-effort here: an unreachable store falls back to the
    library-only check, which on a fresh manager is no revocation check at
    all. v2 returns 503 in that situation instead.
    """
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    delegation_raw = body.get("delegation")
    signature_b64 = body.get("signature_b64")
    agent_signature_b64 = body.get("agent_signature_b64")
    provider_public_key_b64 = body.get("provider_public_key_b64")
    if not delegation_raw or not signature_b64 or not agent_signature_b64 or not provider_public_key_b64:
        return _error(
            400,
            "Missing required fields: 'delegation', 'signature_b64', "
            "'agent_signature_b64', 'provider_public_key_b64'",
        )

    try:
        from src.agent_identity import AgentIdentityManager, AgentPassport, Delegation
        delegation = Delegation.from_json(json.dumps(delegation_raw))
        passport = AgentPassport(
            delegation=delegation,
            signature_b64=signature_b64,
            agent_signature_b64=agent_signature_b64,
        )
        manager = AgentIdentityManager()
        provider_pub = manager.b64_to_public_key(provider_public_key_b64)
    except Exception as exc:  # noqa: BLE001
        return _error(400, f"Invalid passport payload: {exc}")

    required_scope = body.get("required_scope")
    if required_scope is not None and not isinstance(required_scope, list):
        return _error(400, "'required_scope' must be a list of strings")

    # A passport presented on its own is claiming provider authority on its
    # own, so it must name a provider. Without this the route answered
    # `valid: true` with `provider_npi: ""` for a delegation that asserts no
    # authority at all.
    result = manager.verify_passport(
        passport,
        provider_pub,
        call_sid=str(body.get("call_sid", "")),
        required_scope=required_scope,
        require_npi=True,
    )

    if result.valid:
        try:
            import nhid_event_store as store
            if store.is_delegation_revoked(delegation.delegation_id):
                result = type(result)(False, "ERR_REVOKED", delegation_id=delegation.delegation_id)
        except Exception:  # noqa: BLE001 — read-only FS or no DB: fall back to library-only check
            pass

    return _ok({
        "valid": result.valid,
        "reason": result.reason,
        "delegation_id": result.delegation_id,
        "provider_npi": result.provider_npi,
        "agent_id": result.agent_id,
        "scope": result.scope,
        # Named explicitly so no integrator mistakes this for a trust
        # decision. The provider key came from the request, so a `valid: true`
        # here says the passport is internally consistent with a key the
        # caller chose — it cannot say the issuer is trusted, because the
        # caller supplied both halves of that question.
        "trust": "caller_supplied_key",
    })


#: Server-configured trust anchors for the v2 verify route, as
#: NHID_TRUST_ANCHORS="<npi>:<base64 key>[:<kid>],<npi>:<key>[:<kid>]".
#:
#: The v1 route takes the provider key from the request body, which proves a
#: passport is internally consistent and nothing about whether its issuer is
#: trusted — the caller supplied both halves. v2 resolves the key from this
#: configuration instead, so "valid" means "signed by a provider this
#: deployment decided to trust".
_TRUST_ANCHOR_ENV = "NHID_TRUST_ANCHORS"


def _configured_trust_anchors():
    """Build a resolver from the environment, or None if none is configured.

    Returns None rather than an empty resolver so the route can tell "this
    deployment has not configured trust anchors" (a 503 — it cannot answer the
    question) from "this provider is not trusted" (a verification failure).
    """
    raw = (os.environ.get(_TRUST_ANCHOR_ENV) or "").strip()
    if not raw:
        return None
    from src.trust_anchor import StaticTrustAnchorResolver

    resolver = StaticTrustAnchorResolver()
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split(":")
        if len(parts) == 2:
            npi, key_b64, kid = parts[0], parts[1], ""
        elif len(parts) == 3:
            npi, key_b64, kid = parts
        else:
            raise ValueError(
                f"{_TRUST_ANCHOR_ENV} entry {entry!r} must be "
                f"'<npi>:<key>' or '<npi>:<key>:<kid>'"
            )
        resolver.add(npi.strip(), key_b64.strip(), kid.strip())
    return resolver


def _handle_verify_passport_v2(event: dict) -> dict:
    """Verify a passport against a trust anchor this deployment configured.

    Differences from v1, all of them the point of the route:
      * the provider key is **resolved by NPI and kid** from server
        configuration, never read from the request body;
      * the durable revocation store is consulted and a failure to reach it is
        a 503, not a silent fallback to the in-memory check;
      * an optional presentation proof can be required, so the caller must
        prove it holds the agent key now rather than merely holding bytes that
        once verified.
    """
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    try:
        resolver = _configured_trust_anchors()
    except ValueError as exc:
        return _error(500, f"Trust anchor configuration is invalid: {exc}")
    if resolver is None:
        return _error(
            503,
            f"No trust anchors are configured. Set {_TRUST_ANCHOR_ENV} to "
            f"'<npi>:<base64-ed25519-key>[:<kid>]' entries. Without one this "
            f"route cannot establish who signed a delegation, and answering "
            f"would only restate the caller's own assumption.",
        )

    delegation_raw = body.get("delegation")
    signature_b64 = body.get("signature_b64")
    agent_signature_b64 = body.get("agent_signature_b64")
    if not delegation_raw or not signature_b64 or not agent_signature_b64:
        return _error(
            400,
            "Missing required fields: 'delegation', 'signature_b64', "
            "'agent_signature_b64'",
        )
    if body.get("provider_public_key_b64"):
        return _error(
            400,
            "'provider_public_key_b64' is not accepted on this route. The "
            "provider key is resolved from this deployment's configured trust "
            "anchors; a caller-supplied key would make the result a "
            "consistency check rather than a trust decision. Use "
            "/v1/identity/verify-passport if that is what you want.",
        )

    try:
        from src.agent_identity import (
            AgentIdentityManager, AgentPassport, Delegation, PresentationProof,
        )
        delegation = Delegation.from_json(json.dumps(delegation_raw))
        passport = AgentPassport(
            delegation=delegation,
            signature_b64=signature_b64,
            agent_signature_b64=agent_signature_b64,
        )
        manager = AgentIdentityManager()
    except Exception as exc:  # noqa: BLE001
        return _error(400, f"Invalid passport payload: {exc}")

    required_scope = body.get("required_scope")
    if required_scope is not None and not isinstance(required_scope, list):
        return _error(400, "'required_scope' must be a list of strings")

    verifier_nonce = str(body.get("verifier_nonce", ""))
    proof = None
    proof_raw = body.get("presentation_proof")
    if proof_raw is not None:
        if not isinstance(proof_raw, dict):
            return _error(400, "'presentation_proof' must be an object")
        try:
            proof = PresentationProof(**proof_raw)
        except Exception as exc:  # noqa: BLE001
            return _error(400, f"Invalid presentation_proof: {exc}")

    provider_pub = resolver.resolve(delegation.provider_npi, delegation.kid)
    if provider_pub is None:
        return _ok({
            "valid": False,
            "reason": "ERR_TRUST_ANCHOR_UNRESOLVED",
            "delegation_id": delegation.delegation_id,
            "provider_npi": delegation.provider_npi,
            "agent_id": None,
            "scope": None,
            "trust": "configured_trust_anchor",
        })

    result = manager.verify_passport(
        passport,
        provider_pub,
        call_sid=str(body.get("call_sid", "")),
        required_scope=required_scope,
        require_npi=True,
        verifier_nonce=verifier_nonce,
        proof=proof,
    )

    # Revocation is not optional here, and an unreachable store is an answer
    # this route cannot give rather than a pass. v1 swallows the error and
    # falls back to the in-memory check, which on a fresh manager is no check.
    if result.valid:
        try:
            import nhid_event_store as store
            if store.is_delegation_revoked(delegation.delegation_id):
                result = type(result)(
                    False, "ERR_REVOKED", delegation_id=delegation.delegation_id
                )
        except Exception as exc:  # noqa: BLE001
            return _error(
                503,
                f"Revocation store is unreachable, so this passport cannot be "
                f"confirmed live: {exc}",
            )

    return _ok({
        "valid": result.valid,
        "reason": result.reason,
        "delegation_id": result.delegation_id,
        "provider_npi": result.provider_npi,
        "agent_id": result.agent_id,
        "scope": result.scope,
        "trust": "configured_trust_anchor",
        "possession_proved": bool(verifier_nonce) and result.valid,
    })


def _handle_revoke_passport(event: dict) -> dict:
    """Durably revoke a delegation_id, surviving across stateless invocations."""
    body, parse_error = _parse_json_body(event)
    if parse_error:
        return parse_error

    delegation_id = str(body.get("delegation_id", "")).strip()
    if not delegation_id:
        return _error(400, "Missing required field: 'delegation_id'")

    try:
        import nhid_event_store as store
        store.record_revocation(delegation_id, reason=str(body.get("reason", "")))
    except Exception as exc:  # noqa: BLE001
        return _error(500, f"Revocation failed: {exc}")

    return _ok({"delegation_id": delegation_id, "revoked": True})


_EVIDENCE_FIELDS = ("event_id", "timestamp", "session_id", "event_type")


def _evidence_completeness(event: dict) -> dict:
    """How much of the core NHID audit record this event actually carries.

    This replaces the former composite CAS score, which blended an identity
    factor, an approximated operational factor and this completeness fraction
    into one number, then mapped it to a "Verified Trust" / "Conditional Trust"
    tier. That score is withdrawn: it mixed heterogeneous denominators, and the
    tier vocabulary read as a certification this project does not issue.

    What survives is the one component with independent meaning and a denominator
    that can be stated out loud: the fraction of core audit fields present. It is
    reported as a fraction with its denominator, never as a grade.
    """
    present = sum(1 for f in _EVIDENCE_FIELDS if event.get(f) is not None)
    return {
        "present": present,
        "expected": len(_EVIDENCE_FIELDS),
        "fraction": round(present / len(_EVIDENCE_FIELDS), 4),
        "fields": list(_EVIDENCE_FIELDS),
    }


def _route_for_human_review(decision, event: dict) -> dict:
    """Queue the session for human review per docs/dbc01-human-review-sop.md
    if it meets the routing criterion. Never raises — a queueing failure
    (e.g. read-only FS, no DB available) must not break the conformance
    response itself."""
    routing = should_route_to_review(decision)
    if not routing.route:
        return {"queued": False, "trigger_reason": None, "queue_id": None}

    queue_id = None
    try:
        import nhid_event_store as store
        governance = event.get("healthcare_governance") or {}
        row = store.enqueue_dbc01_review(
            session_id=event.get("session_id"),
            event_id=event.get("event_id"),
            request_id=event.get("request_id"),
            trigger_reason=routing.trigger_reason,
            severity=routing.severity,
            identity_assertion_text=governance.get("identity_assertion_text"),
            cas_score=None,
            cas_tier=None,
        )
        queue_id = row.get("id")
    except Exception:  # noqa: BLE001 — read-only FS or no DB: still report the routing decision
        pass

    return {"queued": queue_id is not None, "trigger_reason": routing.trigger_reason, "queue_id": queue_id}


def _decision_to_dict(decision, event: dict | None = None) -> dict:
    event = event or {}
    result = {
        "conformant": len(decision.violations) == 0,
        "action": decision.action.value,
        "reason_code": decision.reason_code,
        "policy_version": decision.policy_version,
        "violations": [
            {
                "rule_id": v.rule_id,
                "description": v.description,
                "severity": v.severity.value,
            }
            for v in decision.violations
        ],
        "next_state": decision.next_state,
        "twiml_fallback": decision.twiml_fallback,
        "gather_speech": decision.gather_speech,
        "evidence_completeness": _evidence_completeness(event),
        "human_review": _route_for_human_review(decision, event),
    }
    return result


_CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,x-api-key",
    "Access-Control-Allow-Methods": "POST,GET,OPTIONS",
}


#: Largest request body this function will attempt to parse. API Gateway's own
#: ceiling for a REST API is 10 MB; this is well under it because every payload
#: these routes accept — one NHID event, one passport, one scenario list — is
#: kilobytes. A body larger than this is refused before `json.loads` sees it.
MAX_BODY_BYTES = 2 * 1024 * 1024

#: Deepest JSON nesting a request body may carry. The real events are four or
#: five levels deep; sixty-four is generous. The limit is enforced by counting
#: brackets before parsing, not by catching `RecursionError` from the parser:
#: on Python 3.14 a 5,000-level object no longer raises it, so a guard that
#: relied on it returned 200 to the exact request it existed to refuse.
MAX_JSON_DEPTH = 64


def _json_nesting_depth(raw) -> int:
    """Maximum bracket depth of a JSON text, ignoring brackets inside strings."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    depth = deepest = 0
    in_string = escaped = False
    for ch in raw:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "[{":
            depth += 1
            if depth > deepest:
                deepest = depth
                if deepest > MAX_JSON_DEPTH:
                    return deepest  # no need to read the rest
        elif ch in "]}":
            depth -= 1
    return deepest


def _parse_json_body(
    event: dict, *, require_object: bool = True, allow_empty: bool = False
) -> tuple[Any, Optional[dict]]:
    """Parse a request body into JSON, or return the 400 to send instead.

    Returns `(parsed, None)` on success and `(None, error_response)` on failure,
    so a route reads:

        body, err = _parse_json_body(event)
        if err:
            return err

    Every route used to inline `json.loads` guarded by `json.JSONDecodeError`
    alone. That is not the only way parsing fails: CPython's JSON decoder
    recurses per nesting level, so a body of 60,000 open brackets raises
    `RecursionError`, which no route caught — one trivially-crafted request
    produced an unhandled exception and a 502 on four routes. Depth is the
    attack, not size, so the breadth of this `except` is the actual fix and the
    size cap is a second line.

    `require_object` rejects a body that parses but is not a JSON object, which
    every one of these routes assumes when it calls `.get(...)` on the result.
    """
    raw_body = event.get("body") or ""
    if not raw_body:
        # Some routes treat an absent body as "no options supplied" rather than
        # as a malformed request.
        if allow_empty:
            return ({} if require_object else None), None
        return None, _error(400, "Request body is required")

    if isinstance(raw_body, (str, bytes)) and len(raw_body) > MAX_BODY_BYTES:
        return None, _error(
            413,
            f"Request body is {len(raw_body)} bytes; the limit is "
            f"{MAX_BODY_BYTES}",
        )

    if isinstance(raw_body, (str, bytes)):
        depth = _json_nesting_depth(raw_body)
        if depth > MAX_JSON_DEPTH:
            return None, _error(
                400,
                f"Invalid JSON: nesting depth exceeds {MAX_JSON_DEPTH}",
            )

    try:
        parsed = json.loads(raw_body) if isinstance(raw_body, (str, bytes)) else raw_body
    except (json.JSONDecodeError, RecursionError, ValueError, UnicodeDecodeError) as exc:
        # RecursionError is not a ValueError and JSONDecodeError does not cover
        # it, so it has to be named explicitly.
        return None, _error(400, f"Invalid JSON: {exc}")

    if require_object and not isinstance(parsed, dict):
        return None, _error(
            400,
            f"Request body must be a JSON object, got "
            f"{type(parsed).__name__}",
        )

    return parsed, None


def _ok(body: dict) -> dict:
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json", **_CORS},
        "body": json.dumps(body),
    }


def _error(status_code: int, message: str) -> dict:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json", **_CORS},
        "body": json.dumps({"error": message}),
    }

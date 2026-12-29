import json

from functions import handler


def _event(body):
    return {
        "httpMethod": "POST",
        "path": "/v1/ida/speech-engine/call",
        "body": json.dumps(body),
        "headers": {"X-Forwarded-For": "192.0.2.10"},
    }


def test_speech_engine_call_fails_closed_when_bridge_config_is_missing(monkeypatch):
    for name in (
        "TWILIO_ACCOUNT_SID",
        "TWILIO_AUTH_TOKEN",
        "IDA_TWILIO_FROM_NUMBER",
        "IDA_BRIDGE_PUBLIC_URL",
    ):
        monkeypatch.delenv(name, raising=False)

    response = handler.lambda_handler(
        _event({"phone": "+12125550123", "turnstile_token": "unused"}),
        None,
    )

    assert response["statusCode"] == 503
    assert "Speech Engine Twilio bridge is not configured" in response["body"]


def test_speech_engine_call_uses_twilio_bridge_not_native_elevenlabs(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC" + "1" * 32)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "test-auth-token")
    monkeypatch.setenv("IDA_TWILIO_FROM_NUMBER", "+12125550100")
    monkeypatch.setenv("IDA_BRIDGE_PUBLIC_URL", "https://voice.example.test")
    monkeypatch.setattr(handler, "_verify_turnstile", lambda token: token == "valid")
    monkeypatch.setattr(handler, "_source_ip", lambda event: "192.0.2.10")

    from functions import rate_limiter
    monkeypatch.setattr(rate_limiter, "check_and_increment", lambda *args, **kwargs: True)

    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"sid": "CA" + "2" * 32}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(handler.httpx, "post", fake_post)

    response = handler.lambda_handler(
        _event({"phone": "(212) 555-0123", "turnstile_token": "valid"}),
        None,
    )
    payload = json.loads(response["body"])

    assert response["statusCode"] == 200
    assert payload["provider"] == "twilio-media-streams"
    assert payload["call_id"] == "CA" + "2" * 32
    assert captured["url"] == "https://api.twilio.com/2010-04-01/Accounts/" + "AC" + "1" * 32 + "/Calls.json"
    assert captured["data"]["To"] == "+12125550123"
    assert captured["data"]["From"] == "+12125550100"
    assert captured["data"]["Url"] == "https://voice.example.test/incoming-call"
    assert captured["auth"] == ("AC" + "1" * 32, "test-auth-token")

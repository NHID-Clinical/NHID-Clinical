"""Durable one-use exact-utterance release capabilities for Ida.

DynamoDB is the shared store in Lambda. The in-memory authority is retained
only for local tests. A successful consume deletes the grant atomically.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import time


def _table():
    name = (os.environ.get("UTTERANCE_RELEASE_TABLE") or "").strip()
    if not name:
        if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
            raise RuntimeError("UTTERANCE_RELEASE_TABLE is required in Lambda")
        return None
    import boto3
    return boto3.resource("dynamodb").Table(name)


def issue(*, session_id: str, turn_id: str, utterance: str, ttl_seconds: int = 15):
    if not session_id or not turn_id or not isinstance(utterance, str) or not utterance:
        raise ValueError("session_id, turn_id, and utterance are required")
    token = secrets.token_urlsafe(32)
    expires_at = int(time.time()) + ttl_seconds
    table = _table()
    if table is None:
        from src.utterance_release import RELEASE_AUTHORITY
        token = RELEASE_AUTHORITY.issue(allowed=True, session_id=session_id,
                                        turn_id=turn_id, utterance=utterance)
    else:
        table.put_item(Item={
            "token_hash": hashlib.sha256(token.encode()).hexdigest(),
            "session_id": session_id, "turn_id": turn_id,
            "utterance_sha256": hashlib.sha256(utterance.encode("utf-8")).hexdigest(),\n            "expires_at": expires_at,
        })
    return token, expires_at


def consume(*, token: str, session_id: str, turn_id: str, utterance: str):
    if not token or not session_id or not turn_id or not isinstance(utterance, str) or not utterance:
        return None
    table = _table()
    if table is None:
        from src.utterance_release import RELEASE_AUTHORITY
        if RELEASE_AUTHORITY.consume(token=token, session_id=session_id,
                                     turn_id=turn_id, utterance=utterance):
            return utterance
        return None
    try:
        response = table.delete_item(
            Key={"token_hash": hashlib.sha256(token.encode()).hexdigest()},
            ConditionExpression="expires_at > :now AND session_id = :sid AND turn_id = :tid AND utterance_sha256 = :digest",
            ExpressionAttributeValues={
                ":now": int(time.time()), ":sid": session_id,
                ":tid": turn_id,\n                ":digest": hashlib.sha256(utterance.encode("utf-8")).hexdigest(),
            },
            ReturnValues="ALL_OLD",
        )
        item = response.get("Attributes")
        return utterance if item else None
    except Exception as exc:
        if exc.__class__.__name__ == "ConditionalCheckFailedException":
            return None
        raise

"""One-time, exact-text release capabilities for pre-utterance enforcement.

A gate's boolean decision is not bound to the bytes an agent later emits.
This module supplies the missing reference-implementation primitive: a caller
may release only the exact UTF-8 utterance approved for one session/turn, once,
before expiry. Tokens are opaque, random, in-memory capabilities.

This is process-local reference code. Multi-worker deployments must replace
the store with an atomic shared store; do not treat this as production-ready.
"""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class _Grant:
    session_id: str
    turn_id: str
    utterance_sha256: str
    expires_at: float


class UtteranceReleaseAuthority:
    def __init__(self, *, ttl_seconds: int = 15,
                 clock: Callable[[], float] = time.time) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self._ttl = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._grants: dict[str, _Grant] = {}

    @staticmethod
    def _digest(utterance: str) -> str:
        if not isinstance(utterance, str) or not utterance:
            raise ValueError("utterance must be a non-empty string")
        return hashlib.sha256(utterance.encode("utf-8")).hexdigest()

    def issue(self, *, allowed: bool, session_id: str, turn_id: str,
              utterance: str) -> str:
        """Issue an opaque, single-use grant only after an affirmative gate decision."""
        if allowed is not True:
            raise PermissionError("release grant requires allowed=True")
        if not session_id or not turn_id:
            raise ValueError("session_id and turn_id are required")
        digest = self._digest(utterance)
        token = secrets.token_urlsafe(32)
        grant = _Grant(session_id, turn_id, digest, self._clock() + self._ttl)
        with self._lock:
            self._purge_expired()
            self._grants[token] = grant
        return token

    def consume(self, *, token: str, session_id: str, turn_id: str,
                utterance: str) -> bool:
        """Atomically consume a grant if every bound value and the expiry match."""
        if not token or not session_id or not turn_id:
            return False
        try:
            digest = self._digest(utterance)
        except (TypeError, ValueError):
            return False
        with self._lock:
            grant = self._grants.pop(token, None)
            if grant is None:
                return False
            return (
                grant.expires_at > self._clock()
                and secrets.compare_digest(grant.session_id, session_id)
                and secrets.compare_digest(grant.turn_id, turn_id)
                and secrets.compare_digest(grant.utterance_sha256, digest)
            )

    def _purge_expired(self) -> None:
        now = self._clock()
        for token in [key for key, grant in self._grants.items()
                      if grant.expires_at <= now]:
            del self._grants[token]


# Reference-process singleton. Deployments with multiple workers need shared,
# atomic storage with the same consume-once semantics.
RELEASE_AUTHORITY = UtteranceReleaseAuthority()

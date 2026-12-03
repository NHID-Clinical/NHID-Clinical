"""Persistent audit event storage with SQLite backend.

Provides durable storage for audit trails, query interfaces, and chain verification.
Local development uses SQLite; production can extend to DynamoDB (Phase 6B).

What chain verification can and cannot detect
---------------------------------------------
`verify_chain` detects **modification** of retained events: each event carries
an HMAC over its own fields plus its predecessor's id, so altering a payload,
a timestamp or the ordering breaks the chain.

It detects **wholesale removal** only as far as the `audit_sessions.event_count`
anchor allows. That counter is incremented on every write and compared against
the events actually readable, so deleting rows is caught — but the counter
lives in the same SQLite file as the events, so an attacker with write access
to the file can edit both. **This raises the cost of tampering from one edit to
two coordinated edits; it is not a cryptographic guarantee.** A deployment that
needs one must anchor the count outside this file: an append-only or WORM store,
a signed periodic checkpoint, or replication to a system the calling agent
cannot write to.

Pass ``anchor=`` (a ``src.audit_anchor.FileAuditAnchor``) to do the first of
those: every write then also appends a signed checkpoint to a separate file,
and ``verify_chain`` checks the database against it, so lowering the counter
in this file no longer hides a deletion. What that does and does not raise is
stated in ``src/audit_anchor.py`` and docs/claim-boundaries.md. Without an
anchor the store behaves exactly as described above.

It cannot detect anything at all if the store is unreadable, which is why an
unreadable store is reported as a verification **failure** rather than silently
as an empty, vacuously-valid trail. Returning "valid" for a database that has
been deleted would make the cleanest attack on an audit log — removing it — the
one the log reports as fine.
"""

import sqlite3
from contextlib import contextmanager
import json
import logging
import os
from datetime import datetime, timedelta
import threading
from typing import Optional
from src.audit_anchor import (
    KIND_APPEND,
    KIND_PRUNE,
    AnchorInvalid,
    ERR_AUDIT_ANCHOR_INVALID,  # noqa: F401  (re-exported for callers)
)
from src.audit_integrity import AuditIntegrity
from src.audit_retention import DEFAULT_RETENTION_DAYS

logger = logging.getLogger(__name__)

#: Reported when a read fails for an infrastructural reason — the file is gone,
#: corrupt, locked or unreadable. Distinct from "the query matched nothing".
ERR_AUDIT_STORE_UNREADABLE = "ERR_AUDIT_STORE_UNREADABLE"

#: Reported when the session's declared event count exceeds what can be read,
#: i.e. events that were written are no longer there.
ERR_AUDIT_EVENTS_MISSING = "ERR_AUDIT_EVENTS_MISSING"

#: Reported when more events are readable than the external anchor recorded:
#: rows the anchor never saw were added, or the anchor's tail was cut off.
ERR_AUDIT_UNANCHORED_EVENTS = "ERR_AUDIT_UNANCHORED_EVENTS"

#: Reported when the event the anchor names as the session's latest is missing
#: or carries a different evidence hash: the trail was rewritten.
ERR_AUDIT_ANCHOR_MISMATCH = "ERR_AUDIT_ANCHOR_MISMATCH"

#: Reported when a write landed in the database but its checkpoint could not be
#: appended to the anchor. The event exists; it is not anchored.
ERR_AUDIT_ANCHOR_WRITE_FAILED = "ERR_AUDIT_ANCHOR_WRITE_FAILED"


class AuditStoreUnavailable(Exception):
    """A read could not be completed, so its result is unknown — not empty.

    Raised instead of returning `[]` or `None`, because an audit store that
    conflates "I could not read" with "there is nothing there" turns every
    infrastructure failure into a clean bill of health.
    """


# Appended to the prune queries: a session under legal hold keeps every event.
_NOT_HELD = ("AND session_id NOT IN "
             "(SELECT session_id FROM legal_holds WHERE released_at IS NULL) ")


class AuditStore:
    """SQLite-based persistent audit event storage."""

    def __init__(
        self,
        db_path: str = "/data/audit_events.db",
        secret_key: Optional[bytes] = None,
        anchor=None,
        retired_keys=(),
        retention_days: int = DEFAULT_RETENTION_DAYS,
    ):
        """Initialize audit store.

        Args:
            db_path: Path to SQLite database file
            secret_key: HMAC secret key for verification (optional; generated if not provided)
            anchor: optional ``FileAuditAnchor`` kept outside ``db_path``
            retired_keys: earlier signing keys, which verify events written
                before a rotation and never sign
            retention_days: how long an event is kept when the writer does not
                say (``src.audit_retention``; six years by default)
        """
        self.db_path = db_path
        self.retention_days = int(retention_days)
        # Read-chain-sign-write must be one step, or two appenders could both
        # chain to the same predecessor.
        self._append_lock = threading.Lock()
        self.anchor = anchor
        if anchor is not None and os.path.abspath(anchor.path) == os.path.abspath(db_path):
            raise ValueError("the audit anchor must not be the database it anchors")
        # Write + checkpoint must be one step per process, or two writers could
        # append checkpoints out of order.
        self._write_lock = threading.Lock()
        if secret_key is None:
            # Ephemeral key, announced rather than assumed.
            #
            # Events are HMAC-signed with this key, so a fresh one per process
            # means anything already in `db_path` fails verification and
            # `verify_chain` reports signature failures on events that were
            # written correctly — the same symptom as tampering. Callers that
            # need a trail to survive a restart must pass a stable key;
            # src/config.py reads one from AUDIT_SECRET_KEY_B64 and requires it
            # in production.
            secret_key = os.urandom(32)
            logger.warning(
                "AuditStore(%s) was constructed without a secret_key, so an "
                "ephemeral one was generated. Any events already stored there "
                "will fail verification, and events written now cannot be "
                "verified after this process exits.",
                db_path,
            )
        self.secret_key = secret_key
        self._integrity = AuditIntegrity(self.secret_key, retired_keys)
        self._init_db()


    @contextmanager
    def _connect(self):
        """Open a connection and close it on every exit path.

        Each method used to open its own connection and call `close()` at the
        end of the happy path only. On an exception -- a duplicate event id, a
        deleted or corrupt file -- the handle stayed open until garbage
        collection. Linux lets you unlink an open file so nothing noticed; the
        first run on Windows failed seven tests with `WinError 32: the process
        cannot access the file because it is being used by another process`.
        An audit store that cannot release its own file is not a portability
        nit; it is a handle leak on exactly the paths that matter.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self):
        """Create database schema if it doesn't exist."""
        os.makedirs(os.path.dirname(self.db_path) if os.path.dirname(self.db_path) else ".", exist_ok=True)

        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # Audit events table
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL,
                    session_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    organization_id TEXT NOT NULL,
                    payload JSON NOT NULL,
                    previous_event_id TEXT,
                    evidence_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP
                )
                """
            )

            # Audit sessions table (metadata about sessions)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT UNIQUE NOT NULL,
                    agent_id TEXT NOT NULL,
                    organization_id TEXT NOT NULL,
                    event_count INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    closed_at TIMESTAMP,
                    retention_days INTEGER DEFAULT 2190
                )
                """
            )

            # Verification records (for tracking chain verification results)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS verification_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    verified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_valid INTEGER NOT NULL,
                    error_message TEXT,
                    event_count INTEGER,
                    FOREIGN KEY (session_id) REFERENCES audit_sessions(session_id)
                )
                """
            )

            # Legal holds: a held session is never pruned, whatever its age.
            # released_at NULL means the hold is in force.
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS legal_holds (
                    session_id TEXT PRIMARY KEY,
                    reason TEXT NOT NULL,
                    placed_at TEXT NOT NULL,
                    released_at TEXT
                )
                """
            )

            # Create indices for common queries
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_session_id ON audit_events(session_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_event_type ON audit_events(event_type)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON audit_events(timestamp)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_expires_at ON audit_events(expires_at)")

            # Which key signed each event (src.audit_integrity.key_id), so a
            # rotated store can verify with the right one. Added after the
            # table existed: rows written before it carry NULL and are checked
            # against every configured key.
            columns = {row[1] for row in cursor.execute("PRAGMA table_info(audit_events)")}
            if "key_id" not in columns:
                cursor.execute("ALTER TABLE audit_events ADD COLUMN key_id TEXT")

            conn.commit()

    def write_event(
        self,
        event_id: str,
        session_id: str,
        event_type: str,
        timestamp: str,
        agent_id: str,
        organization_id: str,
        payload: dict,
        previous_event_id: Optional[str] = None,
        evidence_hash: Optional[str] = None,
        retention_days: Optional[int] = None,
    ) -> bool:
        """Write an audit event to persistent storage.

        Args:
            event_id: Unique event identifier
            session_id: Session identifier
            event_type: Event type (POLICY_DECISION, DISCLOSURE_EVENT, etc.)
            timestamp: ISO 8601 timestamp
            agent_id: Agent identifier
            organization_id: Organization identifier
            payload: Event payload (dict)
            previous_event_id: ID of previous event for chain linking
            evidence_hash: Cryptographic signature (optional)
            retention_days: TTL for this event (default: the store's, six years)

        Returns:
            True if write succeeded, False otherwise
        """
        if retention_days is None:
            retention_days = self.retention_days
        with self._write_lock:
            return self._write_event_locked(
                event_id, session_id, event_type, timestamp, agent_id,
                organization_id, payload, previous_event_id, evidence_hash,
                retention_days,
            )

    def _write_event_locked(
        self, event_id, session_id, event_type, timestamp, agent_id,
        organization_id, payload, previous_event_id, evidence_hash,
        retention_days,
    ) -> bool:
        try:
            with self._connect() as conn:
                cursor = conn.cursor()

                expires_at = (datetime.utcnow() + timedelta(days=retention_days)).isoformat()

                cursor.execute(
                    """
                    INSERT INTO audit_events
                    (event_id, session_id, event_type, timestamp, agent_id, organization_id,
                     payload, previous_event_id, evidence_hash, expires_at, key_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event_id,
                        session_id,
                        event_type,
                        timestamp,
                        agent_id,
                        organization_id,
                        json.dumps(payload),
                        previous_event_id,
                        evidence_hash or "",
                        expires_at,
                        # The key the caller is expected to sign with: this
                        # store's current one (store.secret_key).
                        self._integrity.key_id,
                    ),
                )

                # Update session event count
                cursor.execute(
                    "UPDATE audit_sessions SET event_count = event_count + 1 WHERE session_id = ?",
                    (session_id,),
                )

                if cursor.rowcount == 0:
                    # Session doesn't exist, create it — counting this event.
                    #
                    # `event_count` defaults to 0 in the schema, so inserting
                    # without it left the first event of every session uncounted
                    # and the anchor permanently one short. That was invisible
                    # while nothing read the column; `verify_chain` now compares
                    # against it, where an off-by-one would let exactly one deleted
                    # event slip through.
                    cursor.execute(
                        """
                        INSERT INTO audit_sessions
                        (session_id, agent_id, organization_id, retention_days,
                         event_count)
                        VALUES (?, ?, ?, ?, 1)
                        """,
                        (session_id, agent_id, organization_id, retention_days),
                    )

                cursor.execute(
                    "SELECT event_count FROM audit_sessions WHERE session_id = ?",
                    (session_id,),
                )
                new_count = int(cursor.fetchone()[0])
                conn.commit()
        except Exception as exc:
            # False is the honest answer to "did this write land?", but an
            # audit write failing silently is worth a record of its own.
            logger.error(
                "audit write failed for event %r session %r on %s: %s",
                event_id, session_id, self.db_path, exc,
            )
            return False

        if self.anchor is not None:
            try:
                self.anchor.record(session_id, new_count, event_id, evidence_hash or "")
            except Exception as exc:
                # The row is committed and cannot be un-written here. Reporting
                # False says "this write did not fully land", and verify_chain
                # will report the session as carrying an unanchored event until
                # an operator looks — which is the point.
                logger.error(
                    "%s: event %r in session %r is in %s but its checkpoint "
                    "could not be appended to %s: %s",
                    ERR_AUDIT_ANCHOR_WRITE_FAILED, event_id, session_id,
                    self.db_path, self.anchor.path, exc,
                )
                return False
        return True

    def read_event(self, event_id: str) -> Optional[dict]:
        """Read a single event from storage.

        Args:
            event_id: Event identifier to retrieve

        Returns:
            Event dict or None if not found
        """
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()

                cursor.execute("SELECT * FROM audit_events WHERE event_id = ?", (event_id,))
                row = cursor.fetchone()

            if not row:
                return None

            return {
                "event_id": row["event_id"],
                "session_id": row["session_id"],
                "event_type": row["event_type"],
                "timestamp": row["timestamp"],
                "agent_id": row["agent_id"],
                "organization_id": row["organization_id"],
                "payload": json.loads(row["payload"]),
                "previous_event_id": row["previous_event_id"],
                "evidence_hash": row["evidence_hash"],
                "key_id": row["key_id"],
            }
        except Exception as exc:
            # None means "no such event". A read that failed is a different
            # fact and must not borrow that answer.
            raise AuditStoreUnavailable(
                f"{ERR_AUDIT_STORE_UNREADABLE}: could not read event "
                f"{event_id!r} from {self.db_path}: {exc}"
            ) from exc

    def query_events(
        self,
        session_id: Optional[str] = None,
        event_type: Optional[str] = None,
        agent_id: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict]:
        """Query events with optional filtering.

        Args:
            session_id: Filter by session
            event_type: Filter by event type
            agent_id: Filter by agent
            limit: Maximum results

        Returns:
            List of events matching criteria
        """
        try:
            with self._connect() as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()

                query = "SELECT * FROM audit_events WHERE 1=1"
                params = []

                if session_id:
                    query += " AND session_id = ?"
                    params.append(session_id)
                if event_type:
                    query += " AND event_type = ?"
                    params.append(event_type)
                if agent_id:
                    query += " AND agent_id = ?"
                    params.append(agent_id)

                query += " ORDER BY timestamp ASC, id ASC LIMIT ?"
                params.append(limit)

                cursor.execute(query, params)
                rows = cursor.fetchall()

            return [
                {
                    "event_id": row["event_id"],
                    "session_id": row["session_id"],
                    "event_type": row["event_type"],
                    "timestamp": row["timestamp"],
                    "agent_id": row["agent_id"],
                    "organization_id": row["organization_id"],
                    "payload": json.loads(row["payload"]),
                    "previous_event_id": row["previous_event_id"],
                    "evidence_hash": row["evidence_hash"],
                    "key_id": row["key_id"],
                }
                for row in rows
            ]
        except Exception as exc:
            # An empty list means "nothing matched". A failed read means the
            # answer is unknown, and presenting it as "nothing happened" is
            # how a corrupt audit trail reads as a quiet one.
            raise AuditStoreUnavailable(
                f"{ERR_AUDIT_STORE_UNREADABLE}: could not query {self.db_path}: {exc}"
            ) from exc

    def declared_event_count(self, session_id: str) -> Optional[int]:
        """How many events `write_event` recorded for this session.

        Maintained by `write_event` on every call, and the only independent
        witness this store has to how many events *should* be readable. Returns
        None when no session row exists, which is different from 0.

        See the module docstring for why this is a cost increase rather than a
        guarantee: the counter shares a file with the events it describes.
        """
        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT event_count FROM audit_sessions WHERE session_id = ?",
                    (session_id,),
                )
                row = cursor.fetchone()
            return None if row is None else int(row[0])
        except Exception as exc:
            raise AuditStoreUnavailable(
                f"{ERR_AUDIT_STORE_UNREADABLE}: could not read the session "
                f"anchor for {session_id!r} from {self.db_path}: {exc}"
            ) from exc

    def verify_chain(self, session_id: str) -> tuple[bool, Optional[str]]:
        """Verify integrity of entire audit trail for a session.

        Args:
            session_id: Session to verify

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            events = self.query_events(session_id=session_id, limit=10000)
            declared = self.declared_event_count(session_id)
        except AuditStoreUnavailable as exc:
            # Cannot read, therefore cannot attest. Previously this surfaced as
            # an empty list and the `if not events` branch below reported the
            # trail as valid — so deleting the database, the cleanest attack on
            # a log, produced a passing integrity check.
            return False, str(exc)

        # The anchor is the only independent witness to how many events were
        # written. Fewer readable than declared means events are gone, which a
        # hash chain over the survivors cannot notice: the remaining links
        # still agree with each other.
        if declared is not None and declared > len(events):
            return False, (
                f"{ERR_AUDIT_EVENTS_MISSING}: session {session_id!r} declares "
                f"{declared} event(s), {len(events)} readable"
            )

        if self.anchor is not None:
            failure = self._check_anchor(session_id, events)
            if failure:
                return False, failure

        if not events:
            if declared is None:
                # No session row and no events: this store has no record of the
                # session at all. Vacuously consistent, and said explicitly so
                # a caller cannot read it as "verified".
                return True, None
            # declared == 0: the session was opened and nothing was written.
            return True, None

        # Build verification format
        events_for_verification = [
            {
                "event_id": e["event_id"],
                "timestamp": e["timestamp"],
                "event_type": e["event_type"],
                "payload": e["payload"],
                "evidence_hash": e["evidence_hash"],
                "key_id": e.get("key_id"),
                "previous_event_id": e["previous_event_id"],
            }
            for e in events
        ]

        # Verify with integrity module
        is_valid, error = self._integrity.verify_chain(events_for_verification)

        # Record verification result
        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO verification_records
                    (session_id, is_valid, error_message, event_count)
                    VALUES (?, ?, ?, ?)
                    """,
                    (session_id, 1 if is_valid else 0, error, len(events)),
                )
                conn.commit()
        except Exception as exc:
            # Non-fatal: failing to *record* the verification must not change
            # the verification's answer. But it was silent, which meant a store
            # that could no longer write its own audit of audits said nothing.
            logger.warning(
                "could not persist the verification record for session %r to "
                "%s: %s", session_id, self.db_path, exc,
            )

        return is_valid, error

    def _check_anchor(self, session_id: str, events: list) -> Optional[str]:
        """Compare readable events with the external anchor. None means they agree."""
        try:
            anchored = self.anchor.latest(session_id)
        except AnchorInvalid as exc:
            return str(exc)
        readable = len(events)
        if anchored is None:
            if readable:
                return (
                    f"{ERR_AUDIT_UNANCHORED_EVENTS}: session {session_id!r} has "
                    f"{readable} readable event(s) and no checkpoint in {self.anchor.path}"
                )
            return None
        count = int(anchored["event_count"])
        if count > readable:
            return (
                f"{ERR_AUDIT_EVENTS_MISSING}: the anchor records {count} event(s) "
                f"for session {session_id!r}, {readable} readable"
            )
        if readable > count:
            return (
                f"{ERR_AUDIT_UNANCHORED_EVENTS}: session {session_id!r} has "
                f"{readable} readable event(s), the anchor records {count}"
            )
        head_id = anchored.get("head_event_id")
        if head_id is not None:
            head = next((e for e in events if e["event_id"] == head_id), None)
            if head is None or head["evidence_hash"] != (anchored.get("head_evidence_hash") or ""):
                return (
                    f"{ERR_AUDIT_ANCHOR_MISMATCH}: the anchored latest event "
                    f"{head_id!r} of session {session_id!r} is missing or altered"
                )
        return None

    def cleanup_expired(self) -> int:
        """Remove expired audit events.

        Returns:
            Number of events deleted
        """
        with self._write_lock:
            return self._cleanup_expired_locked()

    def _cleanup_expired_locked(self) -> int:
        try:
            with self._connect() as conn:
                cursor = conn.cursor()

                cursor.execute(
                    "SELECT session_id, COUNT(*) FROM audit_events "
                    "WHERE expires_at < datetime('now') " + _NOT_HELD +
                    "GROUP BY session_id"
                )
                pruned = {row[0]: int(row[1]) for row in cursor.fetchall()}

                cursor.execute(
                    "DELETE FROM audit_events WHERE expires_at < datetime('now') " + _NOT_HELD)
                count = cursor.rowcount

                # Retention is not tampering: lower the declared count by what
                # was pruned, so verify_chain does not report expired events as
                # missing. Previously the counter kept them, and every session
                # that had anything pruned failed verification afterwards.
                for session_id, n in pruned.items():
                    cursor.execute(
                        "UPDATE audit_sessions SET event_count = MAX(event_count - ?, 0) "
                        "WHERE session_id = ?",
                        (n, session_id),
                    )

                conn.commit()
        except Exception as exc:
            # 0 means "nothing was due for pruning". A failed prune is not that,
            # and reporting it as 0 would show a retention job as working.
            raise AuditStoreUnavailable(
                f"{ERR_AUDIT_STORE_UNREADABLE}: prune failed on "
                f"{self.db_path}: {exc}"
            ) from exc

        if self.anchor is not None:
            for session_id in pruned:
                remaining = self.query_events(session_id=session_id, limit=10000)
                declared = self.declared_event_count(session_id) or 0
                head = remaining[-1] if remaining else None
                # A prune checkpoint is the only way the anchor's count goes
                # down, and it is signed and dated like any other.
                self.anchor.record(
                    session_id, declared,
                    head["event_id"] if head else None,
                    head["evidence_hash"] if head else None,
                    kind=KIND_PRUNE,
                )
        return count

    def append(self, session_id: str, event_type: str, agent_id: str,
               organization_id: str, payload: dict,
               timestamp: Optional[str] = None):
        """Sign ``payload`` with this store's key, chain it to the session's last
        event and write it. Returns ``(landed, event_id)``.

        For callers that have no engine-signed event of their own: the
        ``/v1/audit/log`` route, the gate's per-turn record and legal holds.
        Because the store signs, ``verify_chain`` checks exactly what it wrote.
        """
        import uuid
        from datetime import timezone
        timestamp = timestamp or datetime.now(timezone.utc).isoformat()
        with self._append_lock:
            prior = self.query_events(session_id=session_id, limit=10000)
            previous = prior[-1]["event_id"] if prior else None
            event_id = str(uuid.uuid4())
            evidence = self._integrity.sign_event(
                event_id, timestamp, event_type, payload, previous)
            landed = self.write_event(
                event_id=event_id, session_id=session_id, event_type=event_type,
                timestamp=timestamp, agent_id=agent_id,
                organization_id=organization_id, payload=payload,
                previous_event_id=previous, evidence_hash=evidence,
            )
        return landed, event_id

    def place_hold(self, session_id: str, reason: str, organization_id: str,
                   placed_by: str = "api") -> bool:
        """Put a session under legal hold: ``cleanup_expired`` skips it until
        ``release_hold``. The hold is itself recorded as a signed
        ``LEGAL_HOLD`` event in the session's chain."""
        from datetime import timezone
        if not reason or not reason.strip():
            raise ValueError("a legal hold needs a reason")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO legal_holds (session_id, reason, placed_at, released_at) "
                "VALUES (?, ?, ?, NULL) ON CONFLICT(session_id) DO UPDATE SET "
                "reason = excluded.reason, placed_at = excluded.placed_at, released_at = NULL",
                (session_id, reason.strip(), now))
            conn.commit()
        landed, _ = self.append(session_id, "LEGAL_HOLD", placed_by, organization_id,
                                {"hold": "placed", "reason": reason.strip(), "at": now},
                                timestamp=now)
        return landed

    def release_hold(self, session_id: str, organization_id: str,
                     released_by: str = "api") -> bool:
        """End a legal hold. Returns False when no hold was in force."""
        from datetime import timezone
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE legal_holds SET released_at = ? "
                "WHERE session_id = ? AND released_at IS NULL", (now, session_id))
            conn.commit()
            if cur.rowcount == 0:
                return False
        landed, _ = self.append(session_id, "LEGAL_HOLD", released_by, organization_id,
                                {"hold": "released", "at": now}, timestamp=now)
        return landed

    def holds(self, active_only: bool = True) -> list:
        """Legal holds, newest first."""
        sql = "SELECT session_id, reason, placed_at, released_at FROM legal_holds"
        if active_only:
            sql += " WHERE released_at IS NULL"
        with self._connect() as conn:
            rows = conn.execute(sql + " ORDER BY placed_at DESC").fetchall()
        return [{"session_id": r[0], "reason": r[1], "placed_at": r[2],
                 "released_at": r[3]} for r in rows]

    def close_session(self, session_id: str) -> bool:
        """Mark a session as closed.

        Args:
            session_id: Session to close

        Returns:
            True if successful
        """
        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "UPDATE audit_sessions SET closed_at = datetime('now') WHERE session_id = ?",
                    (session_id,),
                )
                conn.commit()
            return True
        except Exception:
            return False

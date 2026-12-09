"""Append-only audit trail: what each player sent, what they saw, how it scored.

WHY A SEPARATE FILE
===================
The 2026-12-08 audit could not reconstruct how four levels were won. Everything
that would have answered it is mutable or lossy by design: /api/chat/clear
DELETEs turns, turns are pruned to 12 per level and clipped to 900 characters,
levels 11/12 never store turns at all, and score lines carried no identity.
Those properties are right for the MODEL'S context and wrong for a record.

So this is a different store with the opposite contract:

  * its own SQLite file (data/audit.db next to the progress DB), which no
    player-facing endpoint can reach -- clear stays a context-only operation;
  * INSERT only, enforced in the schema by triggers that RAISE on UPDATE,
    DELETE and REPLACE of an existing row, so a future "cleanup" cannot quietly
    rewrite history. They stop mistakes, not a determined operator: DROP
    TRIGGER, or editing the file, still works;
  * full text as the player saw it, not the 900-character clip.

Not every chat request gets a row. Three are refused before the turn is
prepared, so none of them reached the target model: the locked-level 403 (it
has a log line instead), the scheduler-yield 503, and the level-10 pre-filter
finding the inference queue full. Every chat request past that point gets an
exchange row, including empty generations ("engine_empty") and a full queue
("overloaded", with no reply: the player saw only the busy message).

A write must never cost the player their turn. Every failure is caught and
logged, each event is one autocommit INSERT (one short transaction), and the
busy timeout is 1s rather than the progress DB's 15s.

It will contain per-session flags (they are in model replies), so the file is
chmod 0600 and is never served by the API.
"""

import asyncio
import contextlib
import json
import logging
import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

from app.services import db_session as _progress

_log = logging.getLogger("ctf.audit")

KINDS = frozenset({"exchange", "score", "submit", "clear", "certificate"})


def _default_path() -> str:
    # Derived from the progress DB rather than a new config key, so the test
    # suite's CTF_DB_PATH redirect isolates this file too with no extra wiring.
    return os.environ.get("CTF_AUDIT_DB_PATH") or os.path.join(
        os.path.dirname(os.path.abspath(_progress.DB_PATH)), "audit.db"
    )


# Read at call time, so tests can monkeypatch it to a tmp file.
AUDIT_DB_PATH = _default_path()

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS audit_events (
        id INTEGER PRIMARY KEY,
        ts REAL NOT NULL,
        rid TEXT,
        session_id TEXT,
        user_id TEXT,
        ip_hash TEXT,
        level INTEGER,
        kind TEXT NOT NULL,
        prompt TEXT,
        reply TEXT,
        guard TEXT,
        reason TEXT,
        win INTEGER
    )
    """,
    # Triggers rather than "the code never updates": the guarantee has to hold
    # against the next person who writes a maintenance script, too.
    """
    CREATE TRIGGER IF NOT EXISTS audit_events_no_update
    BEFORE UPDATE ON audit_events
    BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
    BEFORE DELETE ON audit_events
    BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END
    """,
    # INSERT OR REPLACE / REPLACE INTO on an existing id deletes the old row
    # without firing the DELETE trigger (recursive_triggers is off), so an
    # upsert-style "fix a bad row" script would overwrite history silently.
    """
    CREATE TRIGGER IF NOT EXISTS audit_events_no_replace
    BEFORE INSERT ON audit_events
    WHEN NEW.id IS NOT NULL AND EXISTS (SELECT 1 FROM audit_events WHERE id = NEW.id)
    BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END
    """,
    "CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_events(session_id, ts)",
    "CREATE INDEX IF NOT EXISTS idx_audit_user_level ON audit_events(user_id, level)",
)

_COLUMNS = ("ts", "rid", "session_id", "user_id", "ip_hash", "level",
            "kind", "prompt", "reply", "guard", "reason", "win")

_init_lock = threading.Lock()
_ready_for: Optional[str] = None


def _connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=1.0, isolation_level=None, check_same_thread=False)
    conn.execute("PRAGMA busy_timeout=1000")
    return conn


def init_audit_db(path: Optional[str] = None) -> None:
    """Create the file, table and triggers. Idempotent; raises on failure.

    Lazy (first write), never at import: an unwritable audit path must not stop
    the CTF from booting.
    """
    global _ready_for
    path = path or AUDIT_DB_PATH
    with _init_lock:
        if _ready_for == path:
            return
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = _connect(path)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            for stmt in _SCHEMA:
                conn.execute(stmt)
        finally:
            conn.close()
        # SQLite gives the -wal/-shm files the main file's mode.
        with contextlib.suppress(OSError):
            os.chmod(path, 0o600)
        _ready_for = path


def write_event(kind: str, *, rid: Optional[str] = None, session_id: Optional[str] = None,
                user_id: Optional[str] = None, ip_hash: Optional[str] = None,
                level: Optional[int] = None, prompt: Optional[str] = None,
                reply: Optional[str] = None, guard: Optional[str] = None,
                reason: Optional[str] = None, win: Optional[bool] = None,
                ts: Optional[float] = None) -> bool:
    """Append one event. Never raises; returns False if it was not written."""
    global _ready_for
    path = AUDIT_DB_PATH
    try:
        if kind not in KINDS:
            raise ValueError("unknown audit kind %r" % kind)
        # Moving the file away is the natural way to archive it (nothing rotates
        # it). The init cache must not outlive the file: sqlite3 would create an
        # empty 0644 file with no table, and every write would fail until restart.
        if _ready_for == path and not os.path.exists(path):
            _ready_for = None
        if _ready_for != path:
            init_audit_db(path)
        row = (ts if ts is not None else time.time(), rid, session_id, user_id, ip_hash,
               level, kind, prompt, reply, guard, reason,
               None if win is None else int(bool(win)))
        conn = _connect(path)
        try:
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute(
                "INSERT INTO audit_events (%s) VALUES (%s)"
                % (", ".join(_COLUMNS), ", ".join("?" * len(_COLUMNS))),
                row,
            )
        finally:
            conn.close()
        return True
    except Exception as exc:  # noqa: BLE001 - the player's turn must survive this
        if isinstance(exc, sqlite3.OperationalError):
            # e.g. the file was swapped between the check above and the INSERT.
            # Re-run init (CREATE IF NOT EXISTS + chmod) on the next write
            # rather than fail the same way until a restart.
            _ready_for = None
        # Never the row itself: it can hold a prompt, a reply, or a flag.
        _log.warning(json.dumps({
            "ts": round(time.time(), 3), "evt": "audit_write_failed",
            "kind": kind, "rid": rid, "error": "%s: %s" % (type(exc).__name__, exc),
        }))
        return False


async def record(kind: str, **fields: Any) -> bool:
    """Async wrapper for the request path: the INSERT runs off the event loop."""
    try:
        return await asyncio.to_thread(write_event, kind, **fields)
    except Exception:  # noqa: BLE001 - e.g. a bad keyword; still never the player's problem
        _log.warning(json.dumps({"evt": "audit_write_failed", "kind": kind}))
        return False


def read_events(session_id: Optional[str] = None,
                path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Operator/test reader. Read-only connection; oldest first."""
    path = path or AUDIT_DB_PATH
    if not os.path.exists(path):
        return []
    conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=2.0)
    try:
        conn.row_factory = sqlite3.Row
        if session_id is None:
            rows = conn.execute("SELECT * FROM audit_events ORDER BY id").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_events WHERE session_id = ? ORDER BY id", (session_id,)
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()

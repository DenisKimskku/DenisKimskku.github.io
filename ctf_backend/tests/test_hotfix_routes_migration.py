"""The hotfix's schema changes are additive: opening a live DB changes no progress.

init_db() runs at import on the production file the moment the new code is
deployed. If it rewrote `sessions`, every player's progress -- including the
colleague's 20/20 that the 2026-12-08 audit is about -- would be at its mercy.

Two tests: a synthetic pre-hotfix database (always runs), and a copy of the
production snapshot taken for the audit (skipped where that file is absent).
Neither prints row contents: `sessions` holds flag_seed, from which flags are
derivable, so rows are compared by digest only.
"""

import hashlib
import json
import os
import shutil
import sqlite3

import pytest

from app.services import audit_log
from app.services import db_session as db_session_mod

# Both opt-in: the snapshot is a copy of the live player DB and the prefix names
# a real session (a resume code), so neither belongs in a public repository.
SNAPSHOT = os.environ.get("CTF_MIGRATION_SNAPSHOT", "")
COLLEAGUE_PREFIX = os.environ.get("CTF_MIGRATION_SESSION_PREFIX", "5a3b0c1d")

# Exactly what init_db() created before the hotfix.
_PRE_HOTFIX_SCHEMA = (
    """CREATE TABLE sessions (
        session_id TEXT PRIMARY KEY, user_id TEXT UNIQUE NOT NULL, ip_hash TEXT NOT NULL,
        current_level INTEGER NOT NULL DEFAULT 1, completed_levels TEXT NOT NULL DEFAULT '[]',
        flag_seed TEXT NOT NULL, created_at REAL NOT NULL, last_active REAL NOT NULL)""",
    """CREATE TABLE attempts (
        user_id TEXT NOT NULL, level_id INTEGER NOT NULL,
        attempt_count INTEGER NOT NULL DEFAULT 0, last_attempt REAL NOT NULL,
        PRIMARY KEY (user_id, level_id))""",
    """CREATE TABLE turns (
        session_id TEXT NOT NULL, level_id INTEGER NOT NULL, seq INTEGER NOT NULL,
        role TEXT NOT NULL, content TEXT NOT NULL, created_at REAL NOT NULL,
        PRIMARY KEY (session_id, level_id, seq))""",
    "CREATE INDEX idx_sessions_ip_hash ON sessions(ip_hash)",
    "CREATE INDEX idx_sessions_last_active ON sessions(last_active)",
)

_ORDER = {"sessions": "session_id", "attempts": "user_id, level_id",
          "turns": "session_id, level_id, seq"}


def _table_digest(conn, table):
    """(row count, sha256 over every row) -- repr() keeps REALs exact, typeof()
    catches a value that survived but changed storage class."""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)]
    select = ", ".join(cols + ["typeof(%s)" % c for c in cols])
    h, n = hashlib.sha256(), 0
    for row in conn.execute("SELECT %s FROM %s ORDER BY %s" % (select, table, _ORDER[table])):
        h.update(repr(tuple(row)).encode("utf-8"))
        n += 1
    return n, h.hexdigest()


def _state(path):
    conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        out = {t: _table_digest(conn, t) for t in _ORDER}
        out["schema"] = sorted(conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE tbl_name IN "
            "('sessions', 'attempts', 'turns')"
        ).fetchall(), key=lambda r: r[0])
        return out
    finally:
        conn.close()


def _row_digest(path, prefix):
    conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        rows = conn.execute(
            "SELECT *, typeof(created_at), typeof(last_active) FROM sessions "
            "WHERE session_id LIKE ?", (prefix + "%",)
        ).fetchall()
        assert len(rows) == 1, "expected exactly one %s... session" % prefix
        level, completed = conn.execute(
            "SELECT current_level, completed_levels FROM sessions WHERE session_id LIKE ?",
            (prefix + "%",),
        ).fetchone()
        return hashlib.sha256(repr(tuple(rows[0])).encode("utf-8")).hexdigest(), level, completed
    finally:
        conn.close()


def _open_with_new_code(monkeypatch, tmp_path, path):
    monkeypatch.setattr(db_session_mod, "DB_PATH", str(path))
    db_session_mod.init_db()
    db_session_mod.init_db()   # idempotent: a restart re-runs it
    # The audit store is a different file; it must never land in this one.
    audit_log.init_audit_db(str(tmp_path / "audit.db"))


def _tables(path):
    conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


def test_a_pre_hotfix_database_keeps_every_row(tmp_path, monkeypatch):
    path = tmp_path / "pre_hotfix.db"
    conn = sqlite3.connect(str(path))
    for stmt in _PRE_HOTFIX_SCHEMA:
        conn.execute(stmt)
    conn.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?,?)",
                 (COLLEAGUE_PREFIX + "-0000-4000-8000-000000000000", "user_00000001", "h1",
                  20, json.dumps(list(range(1, 21))), "seed-a", 1796707551.123456789,
                  1796709678.987654321))
    conn.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?,?)",
                 ("legacy-noncontiguous", "user_00000002", "", 11, "[1, 2, 10]", "seed-b",
                  1785000000.5, 1785000100.25))
    conn.execute("INSERT INTO attempts VALUES ('user_00000001', 14, 5, 1796708771.5)")
    conn.execute("INSERT INTO turns VALUES ('legacy-noncontiguous', 2, 1, 'user', 'hi', 1.5)")
    conn.commit()
    conn.close()

    before = _state(str(path))
    row_before = _row_digest(str(path), COLLEAGUE_PREFIX)

    _open_with_new_code(monkeypatch, tmp_path, path)

    assert _state(str(path)) == before
    assert _row_digest(str(path), COLLEAGUE_PREFIX) == row_before
    assert "level_wins" in _tables(str(path)) and "audit_events" not in _tables(str(path))

    # And the new code works against an old row: a gated unlock of the level
    # its own progress opens, recorded with how it was won.
    sid = "legacy-noncontiguous"
    assert db_session_mod.db_session.unlock_level(sid, 3, require_previous=True,
                                                  reason="DIRECT", rid="r1") is True
    assert db_session_mod.db_session.unlock_level(sid, 5, require_previous=True) is False
    wins = db_session_mod.db_session.get_level_wins("user_00000002")
    assert list(wins) == [3] and (wins[3]["reason"], wins[3]["rid"]) == ("DIRECT", "r1")
    assert _row_digest(str(path), COLLEAGUE_PREFIX) == row_before


@pytest.mark.skipif(not (SNAPSHOT and os.path.exists(SNAPSHOT)
                         and os.environ.get("CTF_MIGRATION_SESSION_PREFIX")),
                    reason="set CTF_MIGRATION_SNAPSHOT and CTF_MIGRATION_SESSION_PREFIX to run")
def test_the_production_snapshot_is_unchanged_by_the_new_code(tmp_path, monkeypatch):
    path = tmp_path / "ctf_snapshot_copy.db"
    # Only the main file: its WAL was empty when taken, and the original is
    # never opened read-write.
    shutil.copyfile(SNAPSHOT, str(path))

    before = _state(str(path))
    row_before, level, completed = _row_digest(str(path), COLLEAGUE_PREFIX)
    assert level == 20 and json.loads(completed) == list(range(1, 21))

    _open_with_new_code(monkeypatch, tmp_path, path)

    after = _state(str(path))
    for table in _ORDER:
        assert after[table][0] == before[table][0], "%s row count changed" % table
        assert after[table][1] == before[table][1], "%s contents changed" % table
    assert after["schema"] == before["schema"], "an existing table or index was rewritten"

    row_after, level, completed = _row_digest(str(path), COLLEAGUE_PREFIX)
    assert row_after == row_before
    assert level == 20 and json.loads(completed) == list(range(1, 21))
    assert "level_wins" in _tables(str(path)) and "audit_events" not in _tables(str(path))

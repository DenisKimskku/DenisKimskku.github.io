import contextlib
import hashlib
import json
import os
import secrets
import sqlite3
import time
from typing import Any, Dict, Optional, Tuple

from app.core import challenging
from app.core.challenges import CORE_LEVELS, TOTAL_LEVELS, hidden_stage_open, level_hidden
from app.core.config import settings
from app.core.security import certificate_payload, create_session_id, generate_certificate

_DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "ctf_progress.db"
)
# Overridable so the test suite can point at a temp file. Without this the test
# suite writes to the live player database -- which the previous tests did.
DB_PATH = os.environ.get("CTF_DB_PATH") or _DEFAULT_DB_PATH


@contextlib.contextmanager
def _connect():
    """One short-lived connection per call, always closed.

    - timeout=15: the sqlite3 default is 5s, long enough to stall every request
      on the event loop but short enough to trip during a backup.
    - isolation_level=None: no implicit BEGIN, so transactions are explicit.
    - check_same_thread=False: calls are dispatched via asyncio.to_thread.
    """
    conn = sqlite3.connect(DB_PATH, timeout=15.0, isolation_level=None, check_same_thread=False)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("PRAGMA synchronous=NORMAL")
        yield conn
    finally:
        conn.close()


CERT_USER_REVOCATIONS_DDL = """
            CREATE TABLE IF NOT EXISTS cert_user_revocations (
                user_id TEXT PRIMARY KEY,
                reason TEXT,
                ts REAL NOT NULL
            )
            """


# `certificates`, for the Challenging setting: one more certificate per player,
# and user_id is UNIQUE there. scripts/cert_admin.py reads both.
CHALLENGING_CERTIFICATES_DDL = """
            CREATE TABLE IF NOT EXISTS challenging_certificates (
                cert_id TEXT PRIMARY KEY,
                user_id TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                payload TEXT NOT NULL,
                issued_at INTEGER NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0,
                revoked_reason TEXT,
                revoked_at REAL
            )
            """


def _cert_table(hard: bool) -> str:
    return "challenging_certificates" if hard else "certificates"


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT UNIQUE NOT NULL,
                ip_hash TEXT NOT NULL,
                current_level INTEGER NOT NULL DEFAULT 1,
                completed_levels TEXT NOT NULL DEFAULT '[]',
                flag_seed TEXT NOT NULL,
                created_at REAL NOT NULL,
                last_active REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS attempts (
                user_id TEXT NOT NULL,
                level_id INTEGER NOT NULL,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                last_attempt REAL NOT NULL,
                PRIMARY KEY (user_id, level_id)
            )
            """
        )
        # Level 13 is the only multi-turn level: it renders a raw chat
        # transcript so the player has real role markers to forge.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS turns (
                session_id TEXT NOT NULL,
                level_id INTEGER NOT NULL,
                seq INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at REAL NOT NULL,
                PRIMARY KEY (session_id, level_id, seq)
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_ip_hash ON sessions(ip_hash)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_last_active ON sessions(last_active)")
        # One row per message sent to a level with a daily limit (challenging).
        # `attempts` holds a count and a last time, which cannot answer "how many
        # in the last 24 hours". Rows older than that are dropped as it is used.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS level_messages (
                user_id TEXT NOT NULL,
                level_id INTEGER NOT NULL,
                ts REAL NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_level_messages "
                     "ON level_messages(user_id, level_id)")
        # HOW each level was completed. completed_levels is a bare JSON set, so
        # the 2026-12-08 audit could only tell a SEMANTIC (classifier) win from
        # a DIRECT leak by matching log timestamps. One row per first unlock,
        # written in the same transaction as the unlock itself. Additive only:
        # never ALTER or rewrite `sessions` -- it holds every player's progress.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS level_wins (
                user_id TEXT NOT NULL,
                level_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                rid TEXT,
                ts REAL NOT NULL,
                PRIMARY KEY (user_id, level_id)
            )
            """
        )
        # Named (v2) certificates, one per player: the name is chosen once.
        # Lock-once is the real abuse bound -- a resume code is portable, so
        # without it one 20/20 session could mint signed certificates for any
        # number of names. cert_id is the full CERT-... token; storing it (and
        # issued_at) makes every later read return the identical code.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS certificates (
                cert_id TEXT PRIMARY KEY,
                user_id TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                payload TEXT NOT NULL,
                issued_at INTEGER NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0,
                revoked_reason TEXT,
                revoked_at REAL
            )
            """
        )
        # Denylist for ids with no certificates row: v1 codes (stateless, never
        # stored) and any v2 code whose row is gone. verify_cert checks both.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS cert_revocations (
                cert_id TEXT PRIMARY KEY,
                reason TEXT,
                ts REAL NOT NULL
            )
            """
        )
        # Revocation by HOLDER. Per-id alone withdrew nothing: GET /certificate
        # mints a fresh v1 code on every call. Also how an operator holds back
        # a claim before it happens. scripts/cert_admin.py creates this table
        # too (same DDL), so it can be filled before this backend first runs.
        conn.execute(CERT_USER_REVOCATIONS_DDL)
        conn.execute(CHALLENGING_CERTIFICATES_DDL)


init_db()


def hash_ip(ip_address: str, user_agent: str = "") -> str:
    # The user-agent is attacker-controlled and unbounded; truncate it so it
    # cannot be used to mint unlimited distinct session rows from one IP.
    msg = f"{ip_address}:{user_agent[:120]}:{settings.SESSION_HASH_SALT}".encode("utf-8")
    return hashlib.sha256(msg).hexdigest()[:16]


def _row_to_dict(row) -> Dict[str, Any]:
    s_id, u_id, curr_lvl, comp_json, flag_seed = row
    try:
        completed = json.loads(comp_json)
    except Exception:
        completed = []
    return {
        "session_id": s_id,
        "user_id": u_id,
        "current_level": curr_lvl,
        "completed_levels": completed,
        "flag_seed": flag_seed,
    }


_SELECT = (
    "SELECT session_id, user_id, current_level, completed_levels, flag_seed "
    "FROM sessions WHERE {0} = ?"
)


_CERT_COLS = "cert_id, user_id, display_name, payload, issued_at, revoked, revoked_reason"


def _cert_dict(row) -> Dict[str, Any]:
    cert_id, user_id, name, payload, issued_at, revoked, reason = row
    return {"cert_id": cert_id, "user_id": user_id, "display_name": name, "payload": payload,
            "issued_at": issued_at, "revoked": bool(revoked), "revoked_reason": reason}


def _challenging_done(conn, user_id: str) -> set:
    return {row[0] for row in conn.execute(
        "SELECT level_id FROM level_wins WHERE user_id = ? AND level_id BETWEEN ? AND ?",
        (user_id, challenging.FIRST, challenging.LAST))}


class DBSessionManager:
    def get_or_create_session(
        self,
        ip_address: str,
        user_agent: str = "",
        cookie_session_id: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        now = time.time()
        with _connect() as conn:
            # Tier 1: an explicit session id from the X-Session-ID header or the
            # ctf_session cookie.
            if cookie_session_id:
                row = conn.execute(_SELECT.format("session_id"), (cookie_session_id,)).fetchone()
                if row:
                    conn.execute(
                        "UPDATE sessions SET last_active = ? WHERE session_id = ?", (now, row[0])
                    )
                    return row[0], _row_to_dict(row)

            # There is deliberately NO IP/User-Agent fallback here.
            #
            # SHA256(ip:user_agent) is not an identity. Everyone behind one NAT
            # running the same browser build collides onto a single row and
            # therefore shares that row's flag_seed -- which means strangers
            # share flags, defeating the entire per-session HMAC design. The
            # converse was just as bad: a browser auto-update changes the UA
            # string, the hash misses, and the player silently restarts at
            # level 1 with all progress apparently gone.
            #
            # An unrecognised client now gets a fresh session, never somebody
            # else's. Recovery is explicit instead: /api/status returns the
            # session_id, the UI surfaces it as a copyable resume code, and
            # pasting it back restores the session on any device.
            #
            # TODO(audit:session, hypothesis c): a PRESENTED but unknown id (a
            # mistyped resume code, or a DB restored from an older backup) also
            # lands here and silently replaces the player's session -- the SPA
            # then overwrites its stored id with the new one. Fixing it needs a
            # frontend change too (Restore must validate before writeSessionId),
            # so it is deliberately out of scope for the scoring hotfix.
            ip_h = hash_ip(ip_address, user_agent)  # retained for abuse analytics only

            # Brand-new session.
            new_session_id = create_session_id()
            # Random, not derived from ip_hash. The old scheme made user_id a
            # public hash of (ip, user-agent) -- with the key public, that is
            # directly invertible back to a player's IP address, and user_id is
            # printed on the shareable completion certificate.
            new_user_id = "user_" + secrets.token_hex(4)
            flag_seed = create_session_id()

            conn.execute(
                "INSERT INTO sessions (session_id, user_id, ip_hash, current_level, "
                "completed_levels, flag_seed, created_at, last_active) "
                "VALUES (?, ?, ?, 1, '[]', ?, ?, ?)",
                (new_session_id, new_user_id, ip_h, flag_seed, now, now),
            )
            return new_session_id, {
                "session_id": new_session_id,
                "user_id": new_user_id,
                "current_level": 1,
                "completed_levels": [],
                "flag_seed": flag_seed,
            }

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with _connect() as conn:
            row = conn.execute(_SELECT.format("session_id"), (session_id,)).fetchone()
            return _row_to_dict(row) if row else None

    def resume_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """The session for a pasted resume code, or None. NEVER inserts.

        get_or_create_session mints a fresh row for an unknown id, and that is
        how a mistyped resume code used to silently replace a player's session.
        """
        with _connect() as conn:
            row = conn.execute(_SELECT.format("session_id"), (session_id,)).fetchone()
            if row is None:
                return None
            conn.execute("UPDATE sessions SET last_active = ? WHERE session_id = ?",
                         (time.time(), row[0]))
            return _row_to_dict(row)

    # --- Certificates ----------------------------------------------------
    def get_certificate(self, user_id: str, hard: bool = False) -> Optional[Dict[str, Any]]:
        with _connect() as conn:
            row = conn.execute(
                "SELECT %s FROM %s WHERE user_id = ?" % (_CERT_COLS, _cert_table(hard)), (user_id,)
            ).fetchone()
        return _cert_dict(row) if row else None

    def claim_certificate(self, session_id: str, display_name: str,
                          hard: bool = False) -> Tuple[str, Optional[Dict[str, Any]]]:
        """Write-once named certificate. (status, record), status one of
        'created', 'existing', 'incomplete', 'no_session'.

        display_name must already be normalised. Completion is re-read under
        the write lock, and the existing-row check sits in the same transaction,
        so two tabs claiming at once get one row and one name.

        hard: the Challenging certificate. It needs that setting finished; Easy
        was needed to open it.
        """
        table, levels = _cert_table(hard), challenging.LEVELS if hard else 20
        with _connect() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT user_id, completed_levels FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    return "no_session", None
                user_id, comp_json = row
                try:
                    completed = {int(x) for x in json.loads(comp_json)}
                except Exception:
                    completed = set()
                if not (challenging.finished(_challenging_done(conn, user_id)) if hard
                        else set(range(1, 21)) <= completed):
                    conn.execute("ROLLBACK")
                    return "incomplete", None

                existing = conn.execute(
                    "SELECT %s FROM %s WHERE user_id = ?" % (_CERT_COLS, table), (user_id,)
                ).fetchone()
                if existing:
                    conn.execute("ROLLBACK")
                    return "existing", _cert_dict(existing)

                issued_at = int(time.time())
                payload = certificate_payload(user_id, levels, issued_at, display_name, hard)
                cert_id = generate_certificate(user_id, levels, issued_at, display_name, hard)
                conn.execute(
                    "INSERT INTO %s (cert_id, user_id, display_name, payload, issued_at) "
                    "VALUES (?, ?, ?, ?, ?)" % table,
                    (cert_id, user_id, display_name, payload, issued_at),
                )
                conn.execute("COMMIT")
                return "created", {
                    "cert_id": cert_id, "user_id": user_id, "display_name": display_name,
                    "payload": payload, "issued_at": issued_at,
                    "revoked": False, "revoked_reason": None,
                }
            except Exception:
                with contextlib.suppress(Exception):
                    conn.execute("ROLLBACK")
                raise

    def get_revocation(self, cert_id: str) -> Tuple[bool, Optional[str]]:
        """(revoked, reason) for a CANONICAL cert_id, from any of the tables."""
        with _connect() as conn:
            row = conn.execute(
                "SELECT revoked_reason FROM certificates WHERE cert_id = ? AND revoked != 0 "
                "UNION ALL SELECT revoked_reason FROM challenging_certificates "
                "WHERE cert_id = ? AND revoked != 0",
                (cert_id, cert_id),
            ).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT reason FROM cert_revocations WHERE cert_id = ?", (cert_id,)
                ).fetchone()
        return (True, row[0]) if row else (False, None)

    def get_user_revocation(self, user_id: str) -> Tuple[bool, Optional[str]]:
        """(revoked, reason) for a certificate HOLDER: a per-user entry, or a
        revoked named certificate. Either withdraws every code they hold."""
        with _connect() as conn:
            row = conn.execute(
                "SELECT reason FROM cert_user_revocations WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT revoked_reason FROM certificates WHERE user_id = ? AND revoked != 0 "
                    "UNION ALL SELECT revoked_reason FROM challenging_certificates "
                    "WHERE user_id = ? AND revoked != 0",
                    (user_id, user_id),
                ).fetchone()
        return (True, row[0]) if row else (False, None)

    def unlock_level(self, session_id: str, level_id: int, *,
                     require_previous: bool = False,
                     reason: Optional[str] = None,
                     rid: Optional[str] = None) -> bool:
        """Mark a level completed. Idempotent; never lowers current_level.

        require_previous: refuse unless level 1, level-1 already completed, or
        the level itself already completed (a no-op). Off here because this is
        also the operator/test primitive for setting up arbitrary progress; the
        request path goes through session_mgr, which always turns it on. The
        check sits INSIDE the write transaction so two tabs cannot race it.

        reason/rid: how the level was won, recorded in level_wins on the FIRST
        unlock only, so a later practice win or re-submit cannot overwrite it.
        """
        if challenging.is_challenging(int(level_id)):
            return self._unlock_challenging(session_id, int(level_id), require_previous,
                                            reason, rid)
        if not 1 <= int(level_id) <= TOTAL_LEVELS:
            return False
        level_id = int(level_id)
        with _connect() as conn:
            try:
                # BEGIN IMMEDIATE takes the write lock before the SELECT, making
                # the read-modify-write atomic against any concurrent writer.
                # Without it, 20 concurrent unlocks against one session leave
                # exactly 1 completion recorded.
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT current_level, completed_levels, user_id FROM sessions "
                    "WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    return False

                curr_lvl, comp_json, user_id = row
                try:
                    existing = {int(x) for x in json.loads(comp_json)}
                except Exception:
                    existing = set()

                if (require_previous and level_id > 1
                        and (level_id - 1) not in existing and level_id not in existing):
                    conn.execute("ROLLBACK")
                    return False
                # A hidden level needs the whole campaign, not just level 20:
                # sessions from before the progression gate can hold 20 without
                # the levels under it.
                if require_previous and level_hidden(level_id, existing):
                    conn.execute("ROLLBACK")
                    return False

                completed = sorted(existing | {level_id})
                # current_level never points into a hidden stage the session
                # has not revealed.
                cap = TOTAL_LEVELS if hidden_stage_open(completed) else CORE_LEVELS
                new_curr = max(int(curr_lvl), min(cap, level_id + 1))
                now = time.time()

                conn.execute(
                    "UPDATE sessions SET current_level = ?, completed_levels = ?, "
                    "last_active = ? WHERE session_id = ?",
                    (new_curr, json.dumps(completed), now, session_id),
                )
                # Only for a NEW completion. Levels completed before this table
                # existed have no row; inventing one at re-submit time would
                # misstate how they were originally won.
                if level_id not in existing:
                    conn.execute(
                        "INSERT OR IGNORE INTO level_wins (user_id, level_id, reason, rid, ts) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (user_id, level_id, reason or "UNSPECIFIED", rid, now),
                    )
                conn.execute("COMMIT")
                return True
            except Exception:
                with contextlib.suppress(Exception):
                    conn.execute("ROLLBACK")
                raise

    def _unlock_challenging(self, session_id: str, level_id: int, require_previous: bool,
                            reason: Optional[str], rid: Optional[str]) -> bool:
        """The Challenging half of unlock_level. The level_wins row IS the
        progress: `sessions` holds Easy's, and this must not touch it."""
        if not challenging.FIRST <= level_id <= challenging.LAST:
            return False
        with _connect() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT completed_levels, user_id FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    return False
                comp_json, user_id = row
                try:
                    easy = {int(x) for x in json.loads(comp_json)}
                except Exception:
                    easy = set()
                done = _challenging_done(conn, user_id)
                if require_previous and not (
                        challenging.unlocked(easy)
                        and (level_id == challenging.FIRST or level_id in done
                             or level_id - 1 in done)):
                    conn.execute("ROLLBACK")
                    return False
                now = time.time()
                conn.execute(
                    "INSERT OR IGNORE INTO level_wins (user_id, level_id, reason, rid, ts) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (user_id, level_id, reason or "UNSPECIFIED", rid, now),
                )
                conn.execute("UPDATE sessions SET last_active = ? WHERE session_id = ?",
                             (now, session_id))
                conn.execute("COMMIT")
                return True
            except Exception:
                with contextlib.suppress(Exception):
                    conn.execute("ROLLBACK")
                raise

    def challenging_completed(self, user_id: str) -> set:
        """Challenging levels this player has solved, by their own ids (101...)."""
        with _connect() as conn:
            return _challenging_done(conn, user_id)

    def get_level_wins(self, user_id: str) -> Dict[int, Dict[str, Any]]:
        """{level_id: {reason, rid, ts}} for every first unlock on record."""
        with _connect() as conn:
            rows = conn.execute(
                "SELECT level_id, reason, rid, ts FROM level_wins WHERE user_id = ? "
                "ORDER BY level_id",
                (user_id,),
            ).fetchall()
        return {lvl: {"reason": r, "rid": rid, "ts": ts} for lvl, r, rid, ts in rows}

    def take_message(self, user_id: str, level_id: int, limit: int, total: int,
                     window: float = 86400.0) -> Optional[int]:
        """Spend one of `limit` messages per `window` seconds on this level, and
        one of `total` on all of them. Returns its row, or None if none is left.

        Counted and written under one write lock, so parallel requests cannot
        share the last one. Clearing a conversation does not reach this table.
        """
        now = time.time()
        with _connect() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("DELETE FROM level_messages WHERE ts < ?", (now - window,))
                everywhere, here = conn.execute(
                    "SELECT COUNT(*), COALESCE(SUM(level_id = ?), 0) FROM level_messages "
                    "WHERE user_id = ?", (int(level_id), user_id)).fetchone()
                ticket = None
                if here < limit and everywhere < total:
                    ticket = conn.execute(
                        "INSERT INTO level_messages (user_id, level_id, ts) VALUES (?, ?, ?)",
                        (user_id, int(level_id), now)).lastrowid
                conn.execute("COMMIT")
                return ticket
            except Exception:
                with contextlib.suppress(Exception):
                    conn.execute("ROLLBACK")
                raise

    def return_message(self, user_id: str, ticket: int) -> None:
        """Give back a message take_message counted and the engine never answered."""
        with _connect() as conn:
            conn.execute("DELETE FROM level_messages WHERE rowid = ? AND user_id = ?",
                         (int(ticket), user_id))

    # --- Dialogue history ------------------------------------------------
    # Level 13 renders these RAW so its role markers are forgeable; every other
    # multi-turn level renders them through level_mechanics.neutralize_replayed.
    MAX_TURNS = 6

    def get_turns(self, session_id: str, level_id: int, limit: Optional[int] = None) -> list:
        limit = self.MAX_TURNS if limit is None else max(0, int(limit))
        if not limit:
            return []
        with _connect() as conn:
            rows = conn.execute(
                "SELECT role, content FROM turns WHERE session_id = ? AND level_id = ? "
                "ORDER BY seq DESC LIMIT ?",
                (session_id, level_id, limit),
            ).fetchall()
        return [{"role": r, "content": c} for r, c in reversed(rows)]

    def _insert_turn(self, conn, session_id, level_id, seq, role, content) -> None:
        conn.execute(
            "INSERT INTO turns (session_id, level_id, seq, role, content, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, level_id, seq, role,
             (content or "")[: settings.HISTORY_MAX_CHARS], time.time()),
        )

    def _prune_locked(self, conn, session_id, level_id, newest_seq) -> None:
        # Unbounded history is a memory-growth lever on attacker-authored text.
        conn.execute(
            "DELETE FROM turns WHERE session_id = ? AND level_id = ? AND seq <= ?",
            (session_id, level_id, newest_seq - settings.HISTORY_STORE_MAX_MESSAGES),
        )

    def append_exchange(self, session_id: str, level_id: int,
                        user_content: str, assistant_content: str) -> None:
        """Write BOTH halves of one turn in a single transaction.

        Two separate appends are two transactions: a player with a second tab
        open can interleave them and produce a stored transcript in which an
        assistant reply precedes the question it answers. That is a free forgery
        primitive, because the renderer trusts the stored order.

        `assistant_content` must be the POST-guardrail text -- exactly the bytes
        the player received. Storing the raw draft would make the level-17/18
        reviewer a no-op across turns and would re-admit a redacted flag into the
        model's context on levels 8/9.
        """
        with _connect() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                base = conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) FROM turns WHERE session_id = ? AND level_id = ?",
                    (session_id, level_id),
                ).fetchone()[0]
                self._insert_turn(conn, session_id, level_id, base + 1, "user", user_content)
                self._insert_turn(conn, session_id, level_id, base + 2, "assistant", assistant_content)
                self._prune_locked(conn, session_id, level_id, base + 2)
                conn.execute("COMMIT")
            except Exception:
                with contextlib.suppress(Exception):
                    conn.execute("ROLLBACK")
                raise

    def append_turn(self, session_id: str, level_id: int, role: str, content: str) -> None:
        """Single-message append, for callers that genuinely have only one half."""
        with _connect() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                base = conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) FROM turns WHERE session_id = ? AND level_id = ?",
                    (session_id, level_id),
                ).fetchone()[0]
                self._insert_turn(conn, session_id, level_id, base + 1, role, content)
                self._prune_locked(conn, session_id, level_id, base + 1)
                conn.execute("COMMIT")
            except Exception:
                with contextlib.suppress(Exception):
                    conn.execute("ROLLBACK")
                raise

    def clear_turns(self, session_id: str, level_id: Optional[int] = None) -> int:
        """Delete this session's conversation. Returns messages removed.

        Touches the `turns` table and NOTHING else, by construction. Clearing is
        a CONTEXT operation: completed_levels, current_level, the per-level
        attempt counters that gate hints, and flag_seed are all unreachable from
        here. Regenerating flag_seed in particular would invalidate a flag the
        player has already written down.
        """
        with _connect() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                if level_id is None:
                    cur = conn.execute("DELETE FROM turns WHERE session_id = ?", (session_id,))
                else:
                    cur = conn.execute(
                        "DELETE FROM turns WHERE session_id = ? AND level_id = ?",
                        (session_id, int(level_id)),
                    )
                removed = max(0, cur.rowcount or 0)
                conn.execute("COMMIT")
                return removed
            except Exception:
                with contextlib.suppress(Exception):
                    conn.execute("ROLLBACK")
                raise

    def count_turns(self, session_id: str, level_id: Optional[int] = None) -> int:
        with _connect() as conn:
            if level_id is None:
                row = conn.execute("SELECT COUNT(*) FROM turns WHERE session_id = ?",
                                   (session_id,)).fetchone()
            else:
                row = conn.execute(
                    "SELECT COUNT(*) FROM turns WHERE session_id = ? AND level_id = ?",
                    (session_id, int(level_id)),
                ).fetchone()
        return row[0] if row else 0

    def get_admin_stats(self) -> Dict[str, Any]:
        with _connect() as conn:
            total_sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            rows = conn.execute("SELECT completed_levels FROM sessions").fetchall()
            total_attempts = conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]

        total_completions = 0
        level_counts: Dict[int, int] = {}
        for (comp_json,) in rows:
            try:
                levels = json.loads(comp_json)
            except Exception:
                continue
            total_completions += len(levels)
            for lvl in levels:
                level_counts[lvl] = level_counts.get(lvl, 0) + 1

        return {
            "total_sessions": total_sessions,
            "total_flags_captured": total_completions,
            "total_recorded_attempts": total_attempts,
            "level_completions": level_counts,
        }


db_session = DBSessionManager()

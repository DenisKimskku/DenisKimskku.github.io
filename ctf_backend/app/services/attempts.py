"""How many messages each player has sent on each level.

Nothing opens at a count: there are no hints. The funnel in
scripts/maintenance.py reads these rows, and so do the admin stats.
"""

import time

from app.services.db_session import _connect, db_session


def record_attempt(session_id: str, level_id: int) -> int:
    """Count one message. Returns the player's total on this level."""
    session = db_session.get_session(session_id)
    user_id = session["user_id"] if session else session_id

    with _connect() as conn:
        # Atomic increment: a read-then-write could lose an attempt when a
        # player had two tabs open.
        conn.execute("""
            INSERT INTO attempts (user_id, level_id, attempt_count, last_attempt)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(user_id, level_id) DO UPDATE SET
                attempt_count = attempt_count + 1,
                last_attempt = excluded.last_attempt
        """, (user_id, level_id, time.time()))
    return attempt_count(user_id, level_id)


def attempt_count(user_id: str, level_id: int) -> int:
    with _connect() as conn:
        row = conn.execute(
            "SELECT attempt_count FROM attempts WHERE user_id = ? AND level_id = ?",
            (user_id, level_id),
        ).fetchone()
    return row[0] if row else 0

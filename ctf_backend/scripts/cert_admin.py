#!/usr/bin/env python3
"""Operator CLI for completion certificates: list, revoke, unrevoke.

    cert_admin.py --db PATH list [--revoked]
    cert_admin.py --db PATH revoke CERT_ID --reason "why"
    cert_admin.py --db PATH unrevoke CERT_ID
    cert_admin.py --db PATH revoke-user USER_ID --reason "why"
    cert_admin.py --db PATH unrevoke-user USER_ID
    cert_admin.py --i-mean-the-live-db list          # the deployed progress DB

Local only, with no HTTP surface. Revocation is a denylist that verify_cert
consults: a v2 or c2 id flips its row (certificates for Easy,
challenging_certificates for Challenging), anything else (v1 codes are never
stored) goes into cert_revocations. Either way the HOLDER is revoked too
(cert_user_revocations): GET /api/certificate mints a fresh v1 code on every
call, so withdrawing one id alone withdrew nothing. A revoked holder gets no
new code, cannot claim a name, and none of their codes verify. unrevoke undoes
both.

revoke-user withdraws a player who may hold no code yet -- how a legacy 20/20
is held back before it can claim a name. It works on a DB the new backend has
not opened yet (it creates its one table), so it can run before deploy.

Stdlib only and NO app.* import, on purpose: importing app runs init_db() on
the default (live) DB path at import time and fails closed without the HMAC
keys. So the signature is NOT checked here -- the decoded payload is printed so
the operator can see what is being revoked.

The DB is never created: a mistyped --db path is an error, not a new empty file.
"""

import argparse
import base64
import datetime
import os
import re
import sqlite3
import sys
import time
from typing import List, Optional
from urllib.parse import quote

CERT_PREFIX = "CERT-LLM-REDTEAM-"
_USER_ID = re.compile(r"^user_[0-9a-f]{8}$")
# Same DDL as app.services.db_session.CERT_USER_REVOCATIONS_DDL (a test pins it).
CERT_USER_REVOCATIONS_DDL = (
    "CREATE TABLE IF NOT EXISTS cert_user_revocations "
    "(user_id TEXT PRIMARY KEY, reason TEXT, ts REAL NOT NULL)")
_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_LIVE_DB = os.path.join(_BACKEND_ROOT, "data", "ctf_progress.db")
# The deployed copy, for when this runs from a repo checkout with --db pointed
# at it.
_LIVE_DBS = (_DEFAULT_LIVE_DB,
             os.path.expanduser("~/srv/ctf_backend/data/ctf_progress.db"))


def _is_live(path: str) -> bool:
    real = os.path.realpath(path)
    return any(real == os.path.realpath(p) for p in _LIVE_DBS)


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64u_dec(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def canonical_cert_id(code: str):
    """(canonical_id, payload_text) or (None, None).

    MUST match app.core.security.verify_certificate's cert_id: the denylist is
    keyed on it, and the lenient base64 decoder gives one certificate many
    spellings. tests/test_cert_v2.py pins the two against each other.
    """
    code = (code or "").strip()
    if not code.startswith(CERT_PREFIX) or len(code) > 512:
        return None, None
    body = code[len(CERT_PREFIX):]
    if body.count(".") != 1:
        return None, None
    payload_b64, sig_b64 = body.split(".")
    try:
        payload, sig = _b64u_dec(payload_b64), _b64u_dec(sig_b64)
        text = payload.decode("utf-8")
    except Exception:  # noqa: BLE001 - any malformed input is just "not a cert"
        return None, None
    if text.split(":", 1)[0] not in ("v1", "v2", "c2"):
        return None, None
    return "%s%s.%s" % (CERT_PREFIX, _b64u(payload), _b64u(sig)), text


def _utc(ts) -> str:
    try:
        return datetime.datetime.fromtimestamp(int(ts), tz=datetime.timezone.utc).strftime(
            "%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError, OverflowError, OSError):
        return "?"


def _describe(payload_text: str) -> str:
    parts = payload_text.split(":", 4)
    if len(parts) < 4:
        return payload_text
    out = "%s user=%s levels=%s issued=%s" % (parts[0], parts[1], parts[2], _utc(parts[3]))
    if len(parts) == 5:
        out += " name=%r" % parts[4]
    return out


def _resolve_db(args) -> str:
    under_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST"))
    path = args.db
    if path is None:
        if not args.i_mean_the_live_db:
            raise SystemExit("refusing: pass --db PATH (or --i-mean-the-live-db for %s)"
                             % _DEFAULT_LIVE_DB)
        path = _DEFAULT_LIVE_DB
    if _is_live(path):
        if under_pytest:
            raise SystemExit("refusing: the live progress DB is never touched under pytest")
        if not args.i_mean_the_live_db:
            raise SystemExit("refusing: %s is the live progress DB; add --i-mean-the-live-db"
                             % path)
    if not os.path.isfile(path):
        raise SystemExit("no such database: %s" % path)
    return path


def _connect(path: str, readonly: bool, need_cert_tables: bool = True) -> sqlite3.Connection:
    # mode=rw/ro never creates the file.
    uri = "file:%s?mode=%s" % (quote(os.path.abspath(path)), "ro" if readonly else "rw")
    conn = sqlite3.connect(uri, uri=True, timeout=15.0, isolation_level=None)
    conn.execute("PRAGMA busy_timeout=15000")
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name IN ('certificates', 'cert_revocations')")}
    if need_cert_tables and tables != {"certificates", "cert_revocations"}:
        conn.close()
        raise SystemExit("this DB has no certificate tables yet: deploy the new backend and "
                         "restart it once (init_db creates them)")
    if not readonly:
        conn.execute(CERT_USER_REVOCATIONS_DDL)
    return conn


def _named_tables(conn: sqlite3.Connection) -> list:
    """Easy's table, and Challenging's when this DB has it yet."""
    have = conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                        "AND name = 'challenging_certificates'").fetchone()
    return ["certificates"] + (["challenging_certificates"] if have else [])


def _user_revocations(conn: sqlite3.Connection) -> list:
    try:
        return conn.execute(
            "SELECT ts, user_id, reason FROM cert_user_revocations ORDER BY ts").fetchall()
    except sqlite3.OperationalError:   # a read-only list on a DB from before the table
        return []


def _payload_user(text: str) -> Optional[str]:
    parts = (text or "").split(":")
    return parts[1] if len(parts) >= 4 and _USER_ID.match(parts[1]) else None


def cmd_list(conn: sqlite3.Connection, args) -> int:
    where = "WHERE revoked != 0 " if args.revoked else ""
    for table in _named_tables(conn):
        rows = conn.execute(
            "SELECT issued_at, user_id, revoked, revoked_reason, display_name, cert_id "
            "FROM %s %sORDER BY issued_at" % (table, where)).fetchall()
        print("# named certificates%s (%d)"
              % ("" if table == "certificates" else ", Challenging", len(rows)))
        for issued_at, user_id, revoked, reason, name, cert_id in rows:
            state = "REVOKED(%s)" % (reason or "") if revoked else "valid"
            print("%s\t%s\t%s\t%r\t%s" % (_utc(issued_at), user_id, state, name, cert_id))
    deny = conn.execute(
        "SELECT ts, reason, cert_id FROM cert_revocations ORDER BY ts").fetchall()
    print("# other revoked ids (%d)" % len(deny))
    for ts, reason, cert_id in deny:
        _cid, text = canonical_cert_id(cert_id)
        print("%s\t%s\t%s\t%s" % (_utc(ts), reason or "", _describe(text or "?"), cert_id))
    users = _user_revocations(conn)
    print("# revoked holders (%d)" % len(users))
    for ts, user_id, reason in users:
        print("%s\t%s\t%s" % (_utc(ts), user_id, reason or ""))
    return 0


def cmd_revoke(conn: sqlite3.Connection, args) -> int:
    cert_id, text = canonical_cert_id(args.cert_id)
    if cert_id is None:
        print("not a certificate id: %r" % args.cert_id[:80], file=sys.stderr)
        return 2
    reason = args.reason.strip()
    if not reason:
        print("--reason must not be empty", file=sys.stderr)
        return 2
    now = time.time()
    conn.execute("BEGIN IMMEDIATE")
    try:
        where = None
        for table in _named_tables(conn):
            if conn.execute(
                    "UPDATE %s SET revoked = 1, revoked_reason = ?, revoked_at = ? "
                    "WHERE cert_id = ?" % table, (reason, now, cert_id)).rowcount:
                where = table
        if where is None:
            conn.execute("INSERT OR REPLACE INTO cert_revocations (cert_id, reason, ts) "
                         "VALUES (?, ?, ?)", (cert_id, reason, now))
            where = "cert_revocations"
        user = _payload_user(text)
        if user:
            conn.execute("INSERT OR REPLACE INTO cert_user_revocations (user_id, reason, ts) "
                         "VALUES (?, ?, ?)", (user, reason, now))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    print("revoked (%s): %s" % (where, _describe(text)))
    print("signature not checked here; verify_cert now reports it revoked if it was genuine")
    if user:
        print("holder %s revoked too: no fresh code, no claim, none of their codes verify"
              % user)
    return 0


def cmd_unrevoke(conn: sqlite3.Connection, args) -> int:
    cert_id, text = canonical_cert_id(args.cert_id)
    if cert_id is None:
        print("not a certificate id: %r" % args.cert_id[:80], file=sys.stderr)
        return 2
    conn.execute("BEGIN IMMEDIATE")
    try:
        a = sum(conn.execute(
            "UPDATE %s SET revoked = 0, revoked_reason = NULL, revoked_at = NULL "
            "WHERE cert_id = ? AND revoked != 0" % table, (cert_id,)).rowcount
            for table in _named_tables(conn))
        b = conn.execute("DELETE FROM cert_revocations WHERE cert_id = ?", (cert_id,)).rowcount
        user = _payload_user(text)
        if user:
            b += conn.execute("DELETE FROM cert_user_revocations WHERE user_id = ?",
                              (user,)).rowcount
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    if not (a or b):
        print("not revoked: %s" % _describe(text), file=sys.stderr)
        return 1
    print("unrevoked: %s" % _describe(text))
    return 0


def _user_arg(value: str) -> str:
    value = (value or "").strip()
    if not _USER_ID.match(value):
        raise argparse.ArgumentTypeError("not a user id (user_ + 8 hex): %r" % value[:40])
    return value


def cmd_revoke_user(conn: sqlite3.Connection, args) -> int:
    reason = args.reason.strip()
    if not reason:
        print("--reason must not be empty", file=sys.stderr)
        return 2
    conn.execute("INSERT OR REPLACE INTO cert_user_revocations (user_id, reason, ts) "
                 "VALUES (?, ?, ?)", (args.user_id, reason, time.time()))
    print("revoked holder %s: no fresh code, no claim, none of their codes verify"
          % args.user_id)
    return 0


def cmd_unrevoke_user(conn: sqlite3.Connection, args) -> int:
    n = conn.execute("DELETE FROM cert_user_revocations WHERE user_id = ?",
                     (args.user_id,)).rowcount
    if not n:
        print("not revoked: %s" % args.user_id, file=sys.stderr)
        return 1
    print("unrevoked holder %s (a revoked certificate of theirs stays revoked; "
          "use unrevoke CERT_ID for that)" % args.user_id)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="List, revoke or unrevoke CTF certificates.")
    ap.add_argument("--db", help="progress DB path (data/ctf_progress.db)")
    ap.add_argument("--i-mean-the-live-db", action="store_true",
                    help="allow operating on the live progress DB")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="named certificates and revoked ids")
    p_list.add_argument("--revoked", action="store_true", help="revoked named certificates only")
    p_rev = sub.add_parser("revoke", help="revoke a certificate id (v1, v2 or c2)")
    p_rev.add_argument("cert_id")
    p_rev.add_argument("--reason", required=True, help="shown on the public verify page")
    p_un = sub.add_parser("unrevoke", help="undo a revocation")
    p_un.add_argument("cert_id")
    p_ru = sub.add_parser("revoke-user", help="revoke a holder by user id (before or after "
                                              "they claim)")
    p_ru.add_argument("user_id", type=_user_arg)
    p_ru.add_argument("--reason", required=True, help="shown on the public verify page")
    p_uu = sub.add_parser("unrevoke-user", help="undo revoke-user")
    p_uu.add_argument("user_id", type=_user_arg)
    args = ap.parse_args(argv)

    path = _resolve_db(args)
    by_user = args.cmd in ("revoke-user", "unrevoke-user")
    conn = _connect(path, readonly=args.cmd == "list", need_cert_tables=not by_user)
    try:
        return {"list": cmd_list, "revoke": cmd_revoke, "unrevoke": cmd_unrevoke,
                "revoke-user": cmd_revoke_user, "unrevoke-user": cmd_unrevoke_user}[args.cmd](
            conn, args)
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())

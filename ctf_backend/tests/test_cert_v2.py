"""Named (v2) certificates, revocation, and the cert_admin CLI.

The properties that matter, in order:
  * every v1 code already shared keeps verifying, byte for byte;
  * the name is inside the HMAC, so it cannot be swapped under a signature;
  * the name is chosen ONCE per player, and the claim never mints a session;
  * revocation covers v1 and v2 ids and every base64 spelling of them.
"""

import hashlib
import importlib
import json
import logging
import os
import sqlite3
import subprocess
import sys
import threading
import unicodedata

import pytest

from app.core.security import generate_certificate  # collection-time vectors only

_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_BACKEND, "scripts"))
import cert_admin  # noqa: E402

A = {"x-forwarded-for": "203.0.113.21", "user-agent": "pytest/cert-a"}
B = {"x-forwarded-for": "203.0.113.22", "user-agent": "pytest/cert-b"}
STRANGER = {"x-forwarded-for": "192.0.2.80", "user-agent": "recruiter/1.0"}

# Computed offline with the PUBLIC conftest test key, never the production one.
V1_VECTOR = "CERT-LLM-REDTEAM-djE6dXNlcl8wYmFkYzBkZToyMDoxNzk2NzA5MjUy.XvvMIVPxSaq_kmN6jV5DLw"


@pytest.fixture(autouse=True)
def _live_modules():
    """Resolve app modules per test: test_judge_robustness purges app.* from
    sys.modules mid-run, and a module-level import would then patch (or read
    the limiter of) a stale copy the app no longer uses."""
    global routes_mod, security, audit_log, db_mod, db_session
    global normalize_display_name, verify_certificate
    routes_mod = importlib.import_module("app.api.routes")
    security = importlib.import_module("app.core.security")
    audit_log = importlib.import_module("app.services.audit_log")
    db_mod = importlib.import_module("app.services.db_session")
    db_session = db_mod.db_session
    normalize_display_name = security.normalize_display_name
    verify_certificate = security.verify_certificate
    yield


@pytest.fixture(autouse=True)
def clean_cert_tables(_live_modules):
    # conftest's clean_db predates these tables.
    conn = sqlite3.connect(db_mod.DB_PATH, timeout=10)
    try:
        conn.execute("DELETE FROM certificates")
        conn.execute("DELETE FROM cert_revocations")
        conn.execute("DELETE FROM cert_user_revocations")
        conn.commit()
    finally:
        conn.close()
    yield


def _session(client, headers=A, levels=20):
    sid = client.get("/api/status", headers=headers).json()["session_id"]
    for lvl in range(1, levels + 1):
        db_session.unlock_level(sid, lvl)
    client.cookies.clear()
    return dict(headers, **{"x-session-id": sid}), sid


def _session_count():
    return db_session.get_admin_stats()["total_sessions"]


def _resign(payload: str) -> str:
    """Sign an arbitrary payload with the test key (bypassing issuance)."""
    raw = payload.encode("utf-8")
    return "%s%s.%s" % (security.CERT_PREFIX, security._b64u(raw),
                        security._b64u(security._cert_mac(raw)))


def _admin(*argv):
    return cert_admin.main(["--db", db_mod.DB_PATH] + list(argv))


# --- Token format -----------------------------------------------------------

def test_v1_frozen_vector_still_verifies():
    info = verify_certificate(V1_VECTOR)
    assert info["valid"] is True and info["version"] == 1
    assert info["user_id"] == "user_0badc0de" and info["completed_levels"] == 20
    assert info["issued_at"] == 1796709252 and info["display_name"] is None
    # v1 bytes never drift.
    assert security.generate_certificate("user_0badc0de", 20, 1796709252) == V1_VECTOR
    assert info["cert_id"] == V1_VECTOR


def test_v2_round_trip_hangul():
    code = security.generate_certificate("user_00c0ffee", 20, 1796709252, "홍길동")
    info = verify_certificate(code)
    assert info["valid"] is True and info["version"] == 2
    assert info["display_name"] == "홍길동" and info["user_id"] == "user_00c0ffee"
    assert code == info["cert_id"]


def test_v2_name_swap_under_original_signature_fails():
    code = security.generate_certificate("user_00c0ffee", 20, 1796709252, "Alice Kim")
    sig = code.rsplit(".", 1)[1]
    swapped = "v2:user_00c0ffee:20:1796709252:Mallory Kim".encode()
    forged = "%s%s.%s" % (security.CERT_PREFIX, security._b64u(swapped), sig)
    assert verify_certificate(forged)["valid"] is False


def test_v1_payload_relabelled_v2_fails():
    sig = V1_VECTOR.rsplit(".", 1)[1]
    relabelled = "v2:user_0badc0de:20:1796709252:Eve".encode()
    forged = "%s%s.%s" % (security.CERT_PREFIX, security._b64u(relabelled), sig)
    assert verify_certificate(forged)["valid"] is False


@pytest.mark.parametrize("payload", [
    "v2:user_x:20:1796709252",                 # 4 fields
    "v2:user_x:20:1796709252:Kim:20",          # ':' in the name
    "v1:user_x:20:1796709252:Kim",             # v1 with a name
    "v3:user_x:20:1796709252:Kim",             # unknown version
    "v2:user_x:20:1796709252:‮Kim",       # bidi override
    "v2:user_x:20:1796709252:" + unicodedata.normalize("NFD", "홍길동"),  # not NFC
    "v2:user_x:20:1796709252:" + "a" * 41,     # too long
    "v2:user_x:20:1796709252:",                # empty
])
def test_verify_rejects_malformed_signed_payloads(payload):
    """Defence in depth: correctly SIGNED, still refused."""
    assert verify_certificate(_resign(payload))["valid"] is False


def test_worst_case_code_fits_the_cap():
    name = "\U00010400" * 40  # a 4-byte letter (Deseret), the longest UTF-8 case
    assert normalize_display_name(name) == (name, None)
    code = security.generate_certificate("user_ffffffff", 20, 1796709252, name)
    assert len(code) <= security.CERT_MAX_CHARS
    assert verify_certificate(code)["display_name"] == name
    # Guard against a "cleaner" JSON payload: it would not fit.
    as_json = json.dumps({"v": 2, "u": "user_ffffffff", "n": 20, "t": 1796709252, "name": name})
    assert len(security.CERT_PREFIX) + len(security._b64u(as_json.encode())) + 23 > 512


def test_issuance_tightening_never_invalidates(monkeypatch):
    code = security.generate_certificate("user_00c0ffee", 20, 1796709252, "Ｋｉｍ")  # fullwidth letters
    monkeypatch.setattr(security, "normalize_display_name", lambda raw: (None, "stricter"))
    assert verify_certificate(code)["valid"] is True


def test_generate_refuses_an_unnormalised_name():
    with pytest.raises(ValueError):
        security.generate_certificate("user_00c0ffee", 20, 1796709252, "  two  spaces ")


def test_issued_label_and_attestation_wording():
    assert security.issued_label(1796709252) == "Issued 8 December 2026"
    assert security.attestation(20) == "completed all 20 levels, as recorded by the platform"
    assert "Completed on" not in security.issued_label(1796709252)


# --- Name rules ---------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("홍길동", "홍길동"),
    (unicodedata.normalize("NFD", "홍길동"), "홍길동"),
    ("  Minseok   Kim ", "Minseok Kim"),
    ("Conan O’Brien", "Conan O'Brien"),
    ("홍　길동", "홍 길동"),
    ("Jean Luc", "Jean Luc"),
    ("Jean\tLuc\n", "Jean Luc"),
    ("J.-P. Sartre", "J.-P. Sartre"),
    ("محمد", "محمد"),
    ("สมชาย", "สมชาย"),
    ("Kim 2", "Kim 2"),
    ("Team42", "Team42"),
    ("2nd Lt Kim", "2nd Lt Kim"),
    ("José", "José"),
    ("José", "José"),  # NFD accent composes to a letter
    ("a" * 40, "a" * 40),
])
def test_display_name_accepts(raw, expected):
    assert normalize_display_name(raw) == (expected, None)
    # Whatever issuance accepts, the frozen verify-time check must accept too.
    code = security.generate_certificate("user_00c0ffee", 20, 1796709252, expected)
    assert verify_certificate(code)["display_name"] == expected


@pytest.mark.parametrize("raw", [
    "", "   ", "a" * 41, ".Kim", "-Kim", "'Kim",
    "Kim:20", "<script>", "Tom & Jerry", "Kim\U0001F600",
    "‮Kim", "Kim‭", "⁦Kim⁩", "Kim‏", "Ki‍m", "Ki​m",
    "﻿Kim", "Ki⁠m", "Kim\x00", "Kim\x1b[31m", "Kim Lee",
    "Kim", "Kim\U000e0001", "देव", "Ká́́",
    "Kim²", "KimⅦ",  # superscript / roman numeral are not decimal digits
    # Hangul fillers are category Lo but print as nothing: a blank certificate,
    # or "Den" padded into a different string that renders identically.
    "\u3164", "\u3164" * 40, "\uffa0", "\u115f\u1160", "Den\u3164", "\u3164Den", "De\uffa0n",
])
def test_display_name_rejects(raw):
    name, reason = normalize_display_name(raw)
    assert name is None and isinstance(reason, str) and reason
    # The reason is rendered verbatim: never echo an invisible character.
    assert not any(unicodedata.category(ch)[0] in "CZ" and ch != " " for ch in reason)


def test_display_name_reason_names_the_code_point():
    assert "U+202E" in normalize_display_name("‮Kim")[1]
    assert "U+3164" in normalize_display_name("Den\u3164")[1]
    assert "<" in normalize_display_name("<b>")[1]


# --- Claim ----------------------------------------------------------------------

def test_get_certificate_reports_named_cert_null_before_claim(client):
    headers, _ = _session(client)
    body = client.get("/api/certificate", headers=headers).json()
    assert "named_cert" in body and body["named_cert"] is None
    # The v1 shape is unchanged for the deployed frontend.
    for key in ("certificate_code", "user_id", "completed_levels", "verification_url"):
        assert key in body
    assert verify_certificate(body["certificate_code"])["version"] == 1


def test_claim_then_reads_are_deterministic_and_idempotent(client):
    headers, sid = _session(client)
    r = client.post("/api/certificate/claim", json={"display_name": " 홍길동 "}, headers=headers)
    assert r.status_code == 200, r.text
    nc = r.json()
    assert nc["version"] == 2 and nc["display_name"] == "홍길동" and nc["levels"] == 20
    assert isinstance(nc["issued_at"], int)
    assert nc["verify_url"] == "https://deniskim1.com/ctf/verify/#" + nc["cert_id"]
    assert nc["attestation"] == "completed all 20 levels, as recorded by the platform"
    assert nc["issued_label"].startswith("Issued ") and nc["revoked"] is False
    # cert_id is the token itself, within the frontend's plausibility charset.
    assert len(nc["cert_id"]) <= 512
    assert all(c.isalnum() or c in "_.-" for c in nc["cert_id"])

    # Name is chosen once: another name, or an invalid one, returns the original.
    for other in ("Somebody Else", "‮Evil", "x" * 300):
        again = client.post("/api/certificate/claim", json={"display_name": other},
                            headers=headers)
        assert again.status_code == 200 and again.json() == nc

    got = client.get("/api/certificate", headers=headers).json()
    assert got["named_cert"] == nc
    assert client.get("/api/certificate", headers=headers).json()["named_cert"] == nc

    rows = sqlite3.connect(db_mod.DB_PATH).execute(
        "SELECT display_name, payload FROM certificates").fetchall()
    assert rows == [("홍길동", "v2:%s:20:%d:홍길동" % (got["user_id"], nc["issued_at"]))]


def test_nfd_name_is_stored_and_signed_as_nfc(client):
    headers, _ = _session(client)
    nc = client.post("/api/certificate/claim",
                     json={"display_name": unicodedata.normalize("NFD", "Ëlo Ñam")},
                     headers=headers).json()
    assert nc["display_name"] == "Ëlo Ñam"
    assert verify_certificate(nc["cert_id"])["display_name"] == "Ëlo Ñam"


def test_claim_is_403_before_20_levels(client):
    headers, _ = _session(client, levels=19)
    r = client.post("/api/certificate/claim", json={"display_name": "Kim"}, headers=headers)
    assert r.status_code == 403 and "19/20" in r.json()["detail"]
    assert db_session.get_certificate(
        client.get("/api/status", headers=headers).json()["user_id"]) is None


def test_claim_without_session_is_403_and_creates_no_row(client):
    before = _session_count()
    r = client.post("/api/certificate/claim", json={"display_name": "Kim"}, headers=A)
    assert r.status_code == 403 and "0/20" in r.json()["detail"]
    r = client.post("/api/certificate/claim", json={"display_name": "Kim"},
                    headers=dict(A, **{"x-session-id": "not-a-real-session"}))
    assert r.status_code == 403
    assert client.get("/api/certificate", headers=A).status_code == 403
    assert _session_count() == before


def test_claim_invalid_name_is_422_with_string_detail(client):
    headers, sid = _session(client)
    r = client.post("/api/certificate/claim", json={"display_name": "Kim‮"},
                    headers=headers)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str) and "U+202E" in r.json()["detail"]
    user_id = db_session.get_session(sid)["user_id"]
    assert db_session.get_certificate(user_id) is None


def test_claim_missing_body_is_422_not_5xx(client):
    headers, _ = _session(client)
    r = client.post("/api/certificate/claim", json={}, headers=headers)
    assert r.status_code == 422


def test_concurrent_claims_exactly_one_wins(client):
    _headers, sid = _session(client)
    results = []

    def claim(name):
        results.append(db_session.claim_certificate(sid, name))

    threads = [threading.Thread(target=claim, args=("Name %s" % chr(65 + i),)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    statuses = sorted(s for s, _ in results)
    assert statuses.count("created") == 1 and statuses.count("existing") == 7
    assert len({r["cert_id"] for _, r in results}) == 1
    assert sqlite3.connect(db_mod.DB_PATH).execute(
        "SELECT COUNT(*) FROM certificates").fetchone()[0] == 1


def test_claim_is_audited(client):
    headers, sid = _session(client)
    nc = client.post("/api/certificate/claim", json={"display_name": "Kim"},
                     headers=headers).json()
    client.post("/api/certificate/claim", json={"display_name": "Lee"}, headers=headers)
    rows = [e for e in audit_log.read_events(sid) if e["kind"] == "certificate"]
    assert [r["reason"] for r in rows] == ["claim:created", "claim:existing"]
    assert all(r["reply"] == nc["cert_id"] and r["prompt"] == "Kim" for r in rows)


def test_clear_chat_does_not_touch_the_certificate(client):
    headers, _ = _session(client)
    nc = client.post("/api/certificate/claim", json={"display_name": "Kim"},
                     headers=headers).json()
    client.post("/api/chat/clear", json={}, headers=headers)
    assert client.get("/api/certificate", headers=headers).json()["named_cert"] == nc


def test_claim_rate_limit_is_per_session(client, monkeypatch):
    limiter = routes_mod.limiter
    monkeypatch.setattr(limiter, "enabled", True)
    limiter._storage.reset()
    try:
        h1, _ = _session(client, A, levels=3)
        h2, _ = _session(client, B, levels=3)
        codes = [client.post("/api/certificate/claim", json={"display_name": "Kim"},
                             headers=h1).status_code for _ in range(6)]
        assert codes == [403] * 5 + [429]
        # Another player behind the same NAT is not locked out by the first.
        same_ip = dict(h2, **{"x-forwarded-for": A["x-forwarded-for"]})
        assert client.post("/api/certificate/claim", json={"display_name": "Kim"},
                           headers=same_ip).status_code == 403
    finally:
        limiter._storage.reset()


# --- Verification ----------------------------------------------------------------

def test_third_party_verifies_v2_without_minting_a_session(client):
    headers, _ = _session(client)
    nc = client.post("/api/certificate/claim", json={"display_name": "Alice Kim"},
                     headers=headers).json()
    client.cookies.clear()
    before = _session_count()
    v = client.get("/api/verify_cert/%s" % nc["cert_id"], headers=STRANGER).json()
    assert _session_count() == before
    assert v["valid"] is True and v["version"] == 2 and v["display_name"] == "Alice Kim"
    assert v["revoked"] is False and v["revoked_reason"] is None
    assert v["completed_levels"] == 20 and v["issued_at"] == nc["issued_at"]
    assert v["attestation"] == nc["attestation"] and v["issued_label"] == nc["issued_label"]
    assert v["issuer"] == "LLM Red-Teaming CTF Platform"


def test_v1_api_shape_is_unchanged_plus_additive_fields(client):
    v = client.get("/api/verify_cert/%s" % V1_VECTOR, headers=STRANGER).json()
    assert v["valid"] is True and v["version"] == 1 and v["display_name"] is None
    assert v["revoked"] is False
    for key in ("certificate_code", "valid", "user_id", "completed_levels", "issued_at", "issuer"):
        assert key in v


@pytest.mark.parametrize("junk", ["x", "CERT-LLM-REDTEAM-AAAA", V1_VECTOR[:-2] + "AA"])
def test_invalid_codes_carry_every_additive_key(client, junk):
    v = client.get("/api/verify_cert/%s" % junk, headers=STRANGER).json()
    assert v["valid"] is False and v["version"] is None and v["display_name"] is None
    assert v["revoked"] is False and v["attestation"] is None


def _padded(code):
    payload, sig = code.split(".")
    return "%s.%s==" % (payload, sig)  # the 22-char signature decodes the same


def test_revoke_v2_and_every_spelling_of_it(client):
    headers, _ = _session(client)
    nc = client.post("/api/certificate/claim", json={"display_name": "Kim"},
                     headers=headers).json()
    assert _admin("revoke", nc["cert_id"], "--reason", "duplicate account") == 0
    for spelling in (nc["cert_id"], _padded(nc["cert_id"])):
        v = client.get("/api/verify_cert/%s" % spelling, headers=STRANGER).json()
        assert v["valid"] is False and v["revoked"] is True
        assert v["revoked_reason"] == "duplicate account"
        # What was withdrawn stays visible.
        assert v["display_name"] == "Kim" and v["version"] == 2
        assert v["attestation"] is None
    # The holder's tab refuses, and mints no fresh v1 code beside it.
    r = client.get("/api/certificate", headers=headers)
    assert r.status_code == 403
    assert r.json()["detail"] == "Certificate revoked. Reason: duplicate account"
    # The name stays locked: a revoked certificate is not a fresh claim.
    again = client.post("/api/certificate/claim", json={"display_name": "Other"},
                        headers=headers)
    assert again.status_code == 403 and again.json()["detail"].startswith("Certificate revoked")
    assert sqlite3.connect(db_mod.DB_PATH).execute(
        "SELECT count(*) FROM certificates").fetchone() == (1,)
    # Any v1 code of the same holder is withdrawn with it.
    v1 = security.generate_certificate(_user_of(nc), 20, 1796709999)
    v = client.get("/api/verify_cert/%s" % v1, headers=STRANGER).json()
    assert v["valid"] is False and v["revoked"] is True

    assert _admin("unrevoke", nc["cert_id"]) == 0
    v = client.get("/api/verify_cert/%s" % nc["cert_id"], headers=STRANGER).json()
    assert v["valid"] is True and v["revoked"] is False
    got = client.get("/api/certificate", headers=headers).json()
    assert got["named_cert"]["cert_id"] == nc["cert_id"] and got["named_cert"]["revoked"] is False
    assert _admin("unrevoke", nc["cert_id"]) == 1  # nothing left to undo


def _user_of(nc):
    return verify_certificate(nc["cert_id"])["user_id"]


def test_revoke_v1(client):
    assert _admin("revoke", _padded(V1_VECTOR), "--reason", "scorer bug") == 0
    v = client.get("/api/verify_cert/%s" % V1_VECTOR, headers=STRANGER).json()
    assert v["valid"] is False and v["revoked"] is True and v["revoked_reason"] == "scorer bug"
    assert v["user_id"] == "user_0badc0de"
    # Revocation withdraws the HOLDER: GET /api/certificate mints a fresh v1
    # code on every call, so a per-id denylist alone withdrew nothing.
    other = security.generate_certificate("user_0badc0de", 20, 1796709300)
    v = client.get("/api/verify_cert/%s" % other, headers=STRANGER).json()
    assert v["valid"] is False and v["revoked"] is True and v["revoked_reason"] == "scorer bug"
    assert _admin("unrevoke", V1_VECTOR) == 0
    assert client.get("/api/verify_cert/%s" % V1_VECTOR, headers=STRANGER).json()["valid"] is True
    assert client.get("/api/verify_cert/%s" % other, headers=STRANGER).json()["valid"] is True


def test_a_revoked_holder_cannot_mint_a_fresh_valid_v1_code(client):
    """The review's probe: revoke c1, GET again, and the new c2 must not verify."""
    headers, _ = _session(client)
    first = client.get("/api/certificate", headers=headers).json()
    assert _admin("revoke", first["certificate_code"], "--reason", "cheated") == 0
    r = client.get("/api/certificate", headers=headers)
    assert r.status_code == 403 and "certificate_code" not in r.text
    fresh = security.generate_certificate(first["user_id"], 20, first_issued(first) + 1)
    v = client.get("/api/verify_cert/%s" % fresh, headers=STRANGER).json()
    assert v["valid"] is False and v["revoked"] is True and v["revoked_reason"] == "cheated"


def first_issued(body):
    return verify_certificate(body["certificate_code"])["issued_at"]


def test_revoke_user_pre_blocks_a_legacy_claim(client):
    """Decision 6 is Den's: an audited 20/20 can be held back BEFORE it claims."""
    headers, _ = _session(client)
    user = client.get("/api/certificate", headers=headers).json()["user_id"]
    assert _admin("revoke-user", user, "--reason", "audit 2026-12-08") == 0
    r = client.post("/api/certificate/claim", json={"display_name": "Mallory"}, headers=headers)
    assert r.status_code == 403 and r.json()["detail"].startswith("Certificate revoked")
    assert sqlite3.connect(db_mod.DB_PATH).execute(
        "SELECT count(*) FROM certificates").fetchone() == (0,)
    assert client.get("/api/certificate", headers=headers).status_code == 403
    v1 = security.generate_certificate(user, 20, 1796709252)
    v = client.get("/api/verify_cert/%s" % v1, headers=STRANGER).json()
    assert v["valid"] is False and v["revoked_reason"] == "audit 2026-12-08"

    assert _admin("unrevoke-user", user) == 0
    assert _admin("unrevoke-user", user) == 1
    r = client.post("/api/certificate/claim", json={"display_name": "Mallory"}, headers=headers)
    assert r.status_code == 200 and r.json()["revoked"] is False


def test_revoke_user_works_before_the_new_backend_ever_ran(tmp_path, capsys):
    """Den must be able to pre-block before the claim endpoint goes live."""
    path = str(tmp_path / "live-copy.db")
    sqlite3.connect(path).execute("CREATE TABLE sessions (x)").connection.close()
    assert cert_admin.main(["--db", path, "revoke-user", "user_5ca1ab1e",
                            "--reason", "audit"]) == 0
    rows = sqlite3.connect(path).execute(
        "SELECT user_id, reason FROM cert_user_revocations").fetchall()
    assert rows == [("user_5ca1ab1e", "audit")]
    with pytest.raises(SystemExit):
        cert_admin.main(["--db", path, "revoke-user", "not a user id", "--reason", "x"])


def test_verify_fails_closed_when_the_user_revocation_lookup_fails(client, monkeypatch):
    def broken(_user_id):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db_session, "get_user_revocation", broken)
    assert client.get("/api/verify_cert/%s" % V1_VECTOR, headers=STRANGER).status_code == 503


def test_verify_fails_closed_when_the_revocation_lookup_fails(client, monkeypatch):
    def broken(_cert_id):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db_session, "get_revocation", broken)
    r = client.get("/api/verify_cert/%s" % V1_VECTOR, headers=STRANGER)
    assert r.status_code == 503


# --- Schema -------------------------------------------------------------------------

def test_init_db_is_additive_on_an_existing_db(tmp_path, monkeypatch):
    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE sessions (session_id TEXT PRIMARY KEY, user_id TEXT UNIQUE NOT "
                 "NULL, ip_hash TEXT NOT NULL, current_level INTEGER NOT NULL DEFAULT 1, "
                 "completed_levels TEXT NOT NULL DEFAULT '[]', flag_seed TEXT NOT NULL, "
                 "created_at REAL NOT NULL, last_active REAL NOT NULL)")
    conn.execute("INSERT INTO sessions VALUES ('s1', 'user_1', '', 20, '[1,2]', 'seed', 1, 1)")
    conn.commit()
    conn.close()
    monkeypatch.setattr(db_mod, "DB_PATH", path)
    db_mod.init_db()
    db_mod.init_db()
    conn = sqlite3.connect(path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"certificates", "cert_revocations", "cert_user_revocations", "sessions"} <= tables
    assert conn.execute("SELECT user_id, completed_levels FROM sessions").fetchall() == [
        ("user_1", "[1,2]")]


# --- cert_admin -------------------------------------------------------------------

@pytest.mark.parametrize("spelling", [
    V1_VECTOR, " %s " % V1_VECTOR, _padded(V1_VECTOR),
    generate_certificate("user_00c0ffee", 20, 1796709252, "홍길동"),
    _padded(generate_certificate("user_00c0ffee", 20, 1796709252, "홍길동")),
])
def test_cert_admin_canonical_id_matches_the_verifier(spelling):
    assert cert_admin.canonical_cert_id(spelling)[0] == verify_certificate(spelling)["cert_id"]


def test_cert_admin_refuses_without_a_db_path():
    with pytest.raises(SystemExit):
        cert_admin.main(["list"])


def test_cert_admin_never_touches_the_live_db_under_pytest():
    for argv in (["--i-mean-the-live-db", "list"],
                 ["--db", cert_admin._DEFAULT_LIVE_DB, "--i-mean-the-live-db", "list"],
                 ["--db", cert_admin._DEFAULT_LIVE_DB, "revoke", V1_VECTOR, "--reason", "x"]):
        with pytest.raises(SystemExit) as exc:
            cert_admin.main(argv)
        assert "refusing" in str(exc.value)


def test_cert_admin_never_creates_a_db(tmp_path):
    missing = tmp_path / "typo.db"
    with pytest.raises(SystemExit):
        cert_admin.main(["--db", str(missing), "list"])
    assert not missing.exists()


def test_cert_admin_refuses_a_db_without_the_tables(tmp_path):
    path = tmp_path / "old.db"
    sqlite3.connect(str(path)).execute("CREATE TABLE sessions (x)").connection.close()
    with pytest.raises(SystemExit) as exc:
        cert_admin.main(["--db", str(path), "revoke", V1_VECTOR, "--reason", "x"])
    assert "no certificate tables" in str(exc.value)


def test_cert_admin_rejects_garbage_ids(capsys):
    assert _admin("revoke", "not-a-cert", "--reason", "x") == 2
    assert _admin("revoke", V1_VECTOR, "--reason", "   ") == 2


def test_cert_admin_list(client, capsys):
    headers, _ = _session(client)
    nc = client.post("/api/certificate/claim", json={"display_name": "Kim"},
                     headers=headers).json()
    _admin("revoke", V1_VECTOR, "--reason", "test")
    _admin("revoke-user", "user_0000feed", "--reason", "pre-block")
    assert _admin("list") == 0
    out = capsys.readouterr().out
    assert nc["cert_id"] in out and V1_VECTOR in out and "'Kim'" in out
    assert "user_0000feed\tpre-block" in out and "user_0badc0de\ttest" in out


def test_cert_admin_is_stdlib_only_and_runs_on_system_python(tmp_path, monkeypatch):
    src = open(cert_admin.__file__, encoding="utf-8").read()
    assert "from app" not in src and "import app" not in src
    system_python = "/usr/bin/python3"
    if not os.path.exists(system_python):
        pytest.skip("no system python3")
    db = str(tmp_path / "fresh.db")
    monkeypatch.setattr(db_mod, "DB_PATH", db)
    db_mod.init_db()
    out = subprocess.run([system_python, cert_admin.__file__, "--db", db, "revoke", V1_VECTOR,
                          "--reason", "sys python"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    row = sqlite3.connect(db).execute("SELECT reason FROM cert_revocations").fetchone()
    assert row == ("sys python",)


# --- Logs ---------------------------------------------------------------------------

@pytest.fixture
def log_lines():
    # main.py stops "ctf" from propagating, so caplog never sees these; attach directly.
    lines = []

    class _H(logging.Handler):
        def emit(self, record):
            lines.append(record.getMessage())

    handlers = []
    for name in ("ctf.access", "uvicorn.access"):
        logger, h = logging.getLogger(name), _H()
        handlers.append((logger, h, logger.level))
        logger.addHandler(h)
        logger.setLevel(logging.INFO)
    yield lines
    for logger, h, level in handlers:
        logger.removeHandler(h)
        logger.setLevel(level)


def test_access_log_redacts_verify_cert_path(client, log_lines):
    """A v2 code carries the holder's chosen name in base64."""
    code = generate_certificate("user_00c0ffee", 20, 1796709252, "Den Kim")
    client.get("/api/verify_cert/%s" % code, headers=STRANGER)
    access = [json.loads(line) for line in log_lines if line.startswith("{")]
    paths = [r["path"] for r in access if r["path"].startswith("/api/verify_cert/")]
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]
    assert paths == ["/api/verify_cert/" + digest]
    assert not any(code.split(".")[0][len("CERT-LLM-REDTEAM-"):] in line for line in log_lines)


def test_uvicorn_access_log_is_redacted_too():
    """start_backend_daemon.sh runs uvicorn with its own access log on, into the
    same backend.log. Its record carries the path as args[2]."""
    importlib.import_module("app.main")
    code = generate_certificate("user_00c0ffee", 20, 1796709252, "Den Kim")
    logger = logging.getLogger("uvicorn.access")
    record = logger.makeRecord("uvicorn.access", logging.INFO, __file__, 1,
                               '%s - "%s %s HTTP/%s" %d',
                               ("1.2.3.4:5", "GET", "/api/verify_cert/" + code, "1.1", 200), None)
    for f in logger.filters:
        f.filter(record)
    assert code not in record.getMessage()
    assert "/api/verify_cert/" + hashlib.sha256(code.encode()).hexdigest()[:12] in record.getMessage()
    other = logger.makeRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                              ("1.2.3.4:5", "GET", "/api/status", "1.1", 200), None)
    for f in logger.filters:
        f.filter(other)
    assert other.getMessage() == '1.2.3.4:5 - "GET /api/status HTTP/1.1" 200'


def test_cert_admin_creates_the_same_user_table_as_init_db(tmp_path, monkeypatch):
    """cert_admin may create cert_user_revocations before the backend ever ran."""
    a, b = str(tmp_path / "a.db"), str(tmp_path / "b.db")
    sqlite3.connect(a).execute(cert_admin.CERT_USER_REVOCATIONS_DDL).connection.close()
    sqlite3.connect(b).execute(db_mod.CERT_USER_REVOCATIONS_DDL).connection.close()

    def cols(path):
        return sqlite3.connect(path).execute(
            "PRAGMA table_info(cert_user_revocations)").fetchall()
    assert cols(a) == cols(b) and cols(a)
    # And init_db accepts a DB where cert_admin got there first.
    monkeypatch.setattr(db_mod, "DB_PATH", a)
    db_mod.init_db()

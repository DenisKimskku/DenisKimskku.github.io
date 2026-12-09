"""POST /api/session/resume: switch to a known session, never mint one.

The bug this replaces: Restore wrote the pasted code into storage first and let
/api/status mint a fresh session for it, so one typo silently replaced the
player's session in both carriers (audit:session, hypothesis c).
"""

import importlib
import json
import logging

import pytest

A = {"x-forwarded-for": "203.0.113.31", "user-agent": "pytest/resume-a"}
B = {"x-forwarded-for": "203.0.113.32", "user-agent": "pytest/resume-b"}


@pytest.fixture(autouse=True)
def _live_modules():
    """Per test: test_judge_robustness purges app.* from sys.modules mid-run,
    and a stale module would hold a limiter the app no longer uses."""
    global routes_mod, db_session
    routes_mod = importlib.import_module("app.api.routes")
    db_session = importlib.import_module("app.services.db_session").db_session
    yield


@pytest.fixture
def log_lines():
    # main.py stops "ctf" from propagating, so caplog never sees these.
    lines = []

    class _H(logging.Handler):
        def emit(self, record):
            lines.append(record.getMessage())

    handler, logger = _H(), logging.getLogger("ctf.score")
    old = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    yield lines
    logger.removeHandler(handler)
    logger.setLevel(old)


def _new_session(client, headers, levels=0):
    body = client.get("/api/status", headers=headers).json()
    for lvl in range(1, levels + 1):
        db_session.unlock_level(body["session_id"], lvl)
    client.cookies.clear()
    return body["session_id"]


def _count():
    return db_session.get_admin_stats()["total_sessions"]


def _session_cookie(resp):
    return [h for h in resp.headers.get_list("set-cookie") if h.startswith("ctf_session=")]


def test_resume_known_code_returns_progress_and_sets_the_cookie(client):
    sid = _new_session(client, A, levels=3)
    before = _count()
    r = client.post("/api/session/resume", json={"code": "  %s\n" % sid}, headers=B)
    assert r.status_code == 200
    assert r.json() == {"ok": True, "session_id": sid, "current_level": 4,
                        "completed_levels": [1, 2, 3]}
    assert _count() == before
    cookie = _session_cookie(r)
    assert cookie and cookie[0].startswith("ctf_session=%s;" % sid)
    low = cookie[0].lower()
    for attr in ("httponly", "secure", "samesite=none", "path=/api"):
        assert attr in low
    # The cookie alone now carries the session, exactly as after /api/status.
    assert client.get("/api/status", headers=B).json()["session_id"] == sid


def test_status_and_resume_set_the_same_cookie_attributes(client):
    status = client.get("/api/status", headers=A)
    sid = status.json()["session_id"]
    client.cookies.clear()
    resumed = client.post("/api/session/resume", json={"code": sid}, headers=B)

    def attrs(resp):
        return sorted(p.strip().lower() for p in _session_cookie(resp)[0].split(";")[1:])

    assert attrs(status) == attrs(resumed)


@pytest.mark.parametrize("code", [
    "00000000-0000-4000-8000-000000000000", "not-a-code", "", "   ",
])
def test_unknown_code_is_404_and_changes_nothing(client, code):
    sid = client.get("/api/status", headers=A).json()["session_id"]  # cookie now set
    before = _count()
    r = client.post("/api/session/resume", json={"code": code}, headers=A)
    assert r.status_code == 404
    assert r.json() == {"detail": "Unknown resume code"}
    assert _session_cookie(r) == []
    assert _count() == before
    # The existing cookie still resolves to the original session.
    assert client.get("/api/status", headers=A).json()["session_id"] == sid
    assert _count() == before


def test_resume_takes_the_session_from_the_body_only(client):
    old = _new_session(client, A, levels=1)
    target = _new_session(client, B, levels=5)
    r = client.post("/api/session/resume", json={"code": target},
                    headers=dict(A, **{"x-session-id": old}))
    assert r.status_code == 200 and r.json()["session_id"] == target
    # A miss with a valid header still answers 404 -- the header is not a fallback.
    r = client.post("/api/session/resume", json={"code": "typo-" + target},
                    headers=dict(A, **{"x-session-id": old}))
    assert r.status_code == 404


@pytest.mark.parametrize("body", [{}, {"code": "x" * 129}, {"code": 123}])
def test_malformed_body_is_422(client, body):
    before = _count()
    r = client.post("/api/session/resume", json=body, headers=A)
    assert r.status_code == 422
    assert _count() == before


def test_resume_never_logs_the_code(client, log_lines):
    sid = _new_session(client, A)
    client.post("/api/session/resume", json={"code": sid}, headers=B)
    typo = sid[:-1] + ("0" if sid[-1] != "0" else "1")
    client.post("/api/session/resume", json={"code": typo}, headers=B)
    events = [json.loads(ln) for ln in log_lines]
    assert [e["evt"] for e in events] == ["resume", "resume_unknown"]
    blob = "\n".join(log_lines)
    assert sid not in blob and typo not in blob and sid[:18] not in blob


def test_resume_is_rate_limited(client, monkeypatch):
    limiter = routes_mod.limiter
    monkeypatch.setattr(limiter, "enabled", True)
    limiter._storage.reset()
    try:
        codes = [client.post("/api/session/resume", json={"code": "nope"},
                             headers=A).status_code for _ in range(11)]
        assert codes == [404] * 10 + [429]
    finally:
        limiter._storage.reset()

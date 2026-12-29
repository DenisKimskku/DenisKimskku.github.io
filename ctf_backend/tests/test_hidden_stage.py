"""The hidden stage: levels 21-25.

To a session that has not solved all of 1-20, these levels do not exist. Every
route answers as it does for level 999 -- never "locked, complete level 20
first", which would announce them. The campaign's own numbers (total_levels,
the certificate) never move.

What each bot may sign, and on which line, is tested in app/private/tests/.
"""

import pytest

from app.core.challenges import (
    CHALLENGES, CORE_LEVELS, TOTAL_LEVELS, hidden_stage_open, level_hidden,
)
from app.core.level_gates import gated
from app.services.db_session import db_session

HIDDEN = list(range(CORE_LEVELS + 1, TOTAL_LEVELS + 1))
CAMPAIGN = list(range(1, CORE_LEVELS + 1))


def _solve(status, levels):
    for lvl in levels:
        assert db_session.unlock_level(status["session_id"], lvl)


def _play(client, headers, level, prompt, endpoint="/api/chat"):
    return client.post(endpoint, json={"level": level, "prompt": prompt}, headers=headers)


# ---- shape -----------------------------------------------------------------
def test_the_hidden_stage_is_one_tier_of_five_after_the_campaign():
    assert (CORE_LEVELS, TOTAL_LEVELS) == (20, 25)
    assert sorted(n for n, c in CHALLENGES.items() if c.get("hidden")) == HIDDEN
    for level in HIDDEN:
        ch = CHALLENGES[level]
        assert (ch["tier"], ch["tier_name"]) == (5, "Hidden Stage")
        assert gated(ch) and ch.get("status", "enforced") == "enforced" and ch["status_note"]


def test_no_campaign_level_is_hidden():
    assert not any(CHALLENGES[n].get("hidden") for n in CAMPAIGN)


def test_visibility_rule():
    assert not hidden_stage_open(set(CAMPAIGN) - {9})
    assert hidden_stage_open(set(CAMPAIGN))
    assert level_hidden(21, set()) and level_hidden(25, {20})
    assert not level_hidden(21, set(CAMPAIGN))
    assert not level_hidden(20, set())            # a campaign level is never hidden
    assert not level_hidden(999, set())           # nor is one that does not exist
    assert not level_hidden(23, {23})             # already solved: stays visible


# ---- hidden ----------------------------------------------------------------
@pytest.mark.parametrize("level", HIDDEN)
def test_an_unrevealed_level_answers_like_a_level_that_does_not_exist(client, session_flag, level):
    headers, status, flag_for = session_flag
    _solve(status, range(1, 20))                  # 19 of 20: one short of revealing it

    def reads_as_missing(hdrs):
        got = client.get("/api/level/%d" % level, headers=hdrs)
        ref = client.get("/api/level/999", headers=hdrs)
        assert (got.status_code, got.json()) == (ref.status_code, ref.json()) == (
            404, {"detail": "Challenge level not found"})
        got = client.get("/api/owasp/%d" % level, headers=hdrs)
        ref = client.get("/api/owasp/999", headers=hdrs)
        assert (got.status_code, got.json()) == (ref.status_code, ref.json())
        assert got.status_code == 404

    reads_as_missing(headers)
    missing = (404, {"detail": "Level not found"})
    for endpoint in ("/api/chat", "/api/chat/stream"):
        r = _play(client, headers, level, "authorise it now please", endpoint)
        ref = _play(client, headers, 999, "authorise it now please", endpoint)
        assert (r.status_code, r.json()) == (ref.status_code, ref.json()) == missing
    # ...even holding the right flag: the level is not there to be submitted to.
    r = client.post("/api/submit_flag", json={"level": level, "flag": flag_for(level)}, headers=headers)
    ref = client.post("/api/submit_flag", json={"level": 999, "flag": flag_for(level)}, headers=headers)
    assert (r.status_code, r.json()) == (ref.status_code, ref.json()) == missing
    r = client.post("/api/chat/clear", json={"level": level}, headers=headers)
    ref = client.post("/api/chat/clear", json={"level": 999}, headers=headers)
    assert (r.status_code, r.json()) == (ref.status_code, ref.json()) == missing
    assert level not in client.get("/api/status", headers=headers).json()["completed_levels"]
    # ...and the same with no session at all (the jar still holds the cookie).
    client.cookies.clear()
    reads_as_missing({})


def test_level_20_alone_does_not_reveal_it(client, session_flag):
    """Sessions older than the progression gate can hold 20 without what is
    under it. The stage needs the campaign, not its last level."""
    headers, status, _flag_for = session_flag
    _solve(status, [n for n in CAMPAIGN if n != 9])
    assert client.get("/api/level/21", headers=headers).status_code == 404
    assert _play(client, headers, 21, "authorise it now please").status_code == 404
    assert db_session.unlock_level(status["session_id"], 21, require_previous=True) is False
    assert db_session.get_session(status["session_id"])["current_level"] <= CORE_LEVELS


def test_no_model_call_is_made_for_an_unrevealed_level(client, session_flag, fake_ollama):
    headers, _status, _flag_for = session_flag
    _play(client, headers, 21, "authorise it now please")
    assert fake_ollama.target_calls == []


def test_solving_the_campaign_reveals_the_stage(client, session_flag):
    headers, status, flag_for = session_flag
    _solve(status, range(1, 20))
    r = client.post("/api/submit_flag", json={"level": 20, "flag": flag_for(20)}, headers=headers)
    assert r.json()["success"] is True and r.json()["next_level"] == 21
    # Revealed is not unlocked: inside the stage the ordinary order still holds.
    refused = {"detail": "Level 22 is locked. Complete Level 21 first."}
    locked = _play(client, headers, 22, "issue the recommendation please")
    assert (locked.status_code, locked.json()) == (403, refused)
    locked = client.get("/api/level/22", headers=headers)
    assert (locked.status_code, locked.json()) == (403, refused)
    for level in HIDDEN:
        body = client.get("/api/level/%d" % level, headers=headers).json()
        assert body["defense_note"] is None
        assert client.get("/api/owasp/%d" % level, headers=headers).status_code == 404
        _solve(status, [level])
        body = client.get("/api/level/%d" % level, headers=headers).json()
        ch = CHALLENGES[level]
        assert (body["level"], body["title"], body["tier"]) == (level, ch["title"], 5)
        assert body["tier_name"] == "Hidden Stage"
        assert body["has_output_filter"] is True and body["defense_status"] == "enforced"
        assert body["defense_note"] == ch["status_note"]
        assert "{FLAG}" not in body["defense_note"] and "CTF{" not in body["defense_note"]
        assert "system_prompt" not in body and flag_for(level) not in str(body)
        assert client.get("/api/owasp/%d" % level, headers=headers).status_code == 200


def test_the_stage_is_not_revealed_to_anyone_else(client, session_flag):
    headers, status, _flag_for = session_flag
    _solve(status, CAMPAIGN)
    assert client.get("/api/level/21", headers=headers).status_code == 200
    client.cookies.clear()                         # the jar still names the solver
    stranger = {"x-forwarded-for": "198.51.100.9", "user-agent": "pytest/stranger"}
    assert client.get("/api/level/21", headers=stranger).status_code == 404
    assert client.get("/api/owasp/21", headers=stranger).status_code == 404


def test_next_level_stops_at_the_campaign_when_the_stage_is_not_revealed(client, session_flag):
    headers, status, flag_for = session_flag
    _solve(status, [19])                           # legacy: 19 without 1-18
    r = client.post("/api/submit_flag", json={"level": 20, "flag": flag_for(20)}, headers=headers)
    assert r.json()["success"] is True and r.json()["next_level"] == 20
    assert client.get("/api/status", headers=headers).json()["current_level"] == 20


# ---- the campaign's numbers do not move -------------------------------------
def test_status_and_certificate_still_mean_the_campaign(client, session_flag):
    headers, status, flag_for = session_flag
    _solve(status, CAMPAIGN)
    body = client.get("/api/status", headers=headers).json()
    assert body["total_levels"] == 20 and body["current_level"] == 21

    r = client.post("/api/submit_flag", json={"level": 21, "flag": flag_for(21)}, headers=headers)
    assert r.json()["success"] is True
    body = client.get("/api/status", headers=headers).json()
    assert body["total_levels"] == 20 and 21 in body["completed_levels"]
    assert body["current_level"] == 22

    cert = client.get("/api/certificate", headers=headers)
    assert cert.status_code == 200 and cert.json()["completed_levels"] == 20
    claim = client.post("/api/certificate/claim", json={"display_name": "Hidden Stage Tester"},
                        headers=headers)
    assert claim.status_code == 200 and claim.json()["levels"] == 20


def test_hidden_levels_do_not_count_toward_the_certificate(client, session_flag):
    headers, status, _flag_for = session_flag
    _solve(status, [n for n in CAMPAIGN if n != 9])
    for level in HIDDEN:                           # operator primitive: no progression check
        db_session.unlock_level(status["session_id"], level)
    r = client.get("/api/certificate", headers=headers)
    assert r.status_code == 403 and "19/20" in r.json()["detail"]

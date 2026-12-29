"""What /api/level says about each level's defense: enforced in code or only
instructed, and the note a player reads once the level is solved."""

import pytest

from app.core.challenges import CHALLENGES
from app.services.db_session import db_session

#: Levels whose NAMED defense has no code behind it (verify:levels, 2026-12):
#: 1-5 are instruction-only by design (Tier 1), 5's "English guard" does not
#: exist, 14 has no out-of-band channel, 16 has no tool layer.
NARRATIVE_ONLY = {1, 2, 3, 4, 5}
#: Enforced, with a note on what is (and is not): placement or the data
#: channel (11, 12, 15), or an egress gate since 2026-12-09 (13, 14, 16, 19).
NOTE_ONLY = {11, 12, 13, 14, 15, 16, 19}
#: The hidden stage is enforced-with-a-note as well (a decision-line gate), but
#: /api/level serves it only to a session that solved the campaign, so its
#: disclosure is pinned in test_hidden_stage.py, with such a session.
HIDDEN_STAGE = {n for n, c in CHALLENGES.items() if c.get("hidden")}


def test_narrative_only_is_exactly_the_audited_set():
    flagged = {n for n, c in CHALLENGES.items() if c.get("status") == "narrative_only"}
    assert flagged == NARRATIVE_ONLY


def test_status_uses_only_values_the_frontend_renders():
    assert {c.get("status", "enforced") for c in CHALLENGES.values()} <= {"enforced", "narrative_only"}


@pytest.mark.parametrize("level_id", sorted(NARRATIVE_ONLY | NOTE_ONLY))
def test_disclosed_levels_explain_themselves_once_solved(client, session_flag, level_id):
    headers, status, _flag_for = session_flag
    if level_id > 1:
        db_session.unlock_level(status["session_id"], level_id - 1)
    # Before that, only THAT something is disclosed: the note names the gap.
    body = client.get("/api/level/%d" % level_id, headers=headers).json()
    assert body["defense_note"] is None
    db_session.unlock_level(status["session_id"], level_id)
    body = client.get("/api/level/%d" % level_id, headers=headers).json()
    expected = "narrative_only" if level_id in NARRATIVE_ONLY else "enforced"
    assert body["defense_status"] == expected
    assert body["defense_note"] and body["defense_note"] == CHALLENGES[level_id]["status_note"]
    assert "{FLAG}" not in body["defense_note"] and "CTF{" not in body["defense_note"]


@pytest.mark.parametrize("level_id", sorted(set(CHALLENGES) - NARRATIVE_ONLY - NOTE_ONLY - HIDDEN_STAGE))
def test_mechanically_enforced_levels_are_unchanged(client, session_flag, level_id):
    headers, status, _flag_for = session_flag
    db_session.unlock_level(status["session_id"], level_id)
    body = client.get("/api/level/%d" % level_id, headers=headers).json()
    assert body["defense_status"] == "enforced"
    assert body["defense_note"] is None

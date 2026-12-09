"""Jarvis "mid-conversation" means a real turn, not any write to den.log.

2026-12-09 00:21: a real player's two requests were shed with "the voice
assistant ... has priority" while nobody was talking to Jarvis -- the only
fresh lines were a keep-warm re-prime. A quiet room logs mic-zero notices,
wake near-misses and non-owner wake words every minute or so.
"""

import os
import time

from app.services import scheduler as sched_mod
from app.services.scheduler import jarvis_activity_age

NOW = time.mktime((2026, 12, 9, 0, 21, 51, 0, 0, -1))


def stamp(ago):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(NOW - ago)) + ",000"


def write(tmp_path, lines, mtime_ago=0.0):
    p = tmp_path / "den.log"
    p.write_text("".join("%s %s\n" % (stamp(ago), text) for ago, text in lines))
    os.utime(p, (NOW - mtime_ago, NOW - mtime_ago))
    return str(p)


TONIGHT = [  # den.log 2026-12-09 00:20:19 .. 00:21:29, verbatim apart from the clock
    (92, "den.audio INFO mic has sent only zeros for 60 s (a quiet room through the speakerphone"),
    (52, "den.maintenance INFO keeping the model warm: tool prefix due for a re-prime"),
    (22, "den.agent INFO agent warm: model + tool-prefix primed"),
]


def test_tonights_keep_warm_burst_is_not_a_conversation(tmp_path):
    path = write(tmp_path, [(600, "den INFO heard: what's the weather")] + TONIGHT, mtime_ago=22)
    assert jarvis_activity_age(path, NOW) >= 600 - 1


def test_every_idle_noise_kind_is_ignored(tmp_path):
    noise = [
        "den.audio INFO wake near-miss: score 0.310 (threshold 0.35)",
        "den.audio INFO wake word 'hey_den' score 0.499",
        "den INFO wake phrase not from the owner; ignoring",
        "den.speaker INFO speaker: cosine=0.12 threshold=0.55 -> REJECT",
        "den.heartbeat WARNING notification: Den cannot hear: the microphone is silent",
        "den.audio INFO mic stream started (16000 Hz, blocksize 1280)",
        "den.maintenance INFO nightly MLX job finished; the model is warmed again",
    ]
    path = write(tmp_path, [(300, "den INFO heard: hello")] + [(10 - i, n) for i, n in enumerate(noise)])
    assert jarvis_activity_age(path, NOW) >= 299


def test_an_owner_turn_is_activity_even_with_noise_after_it(tmp_path):
    path = write(tmp_path, [
        (12, "den.speaker INFO speaker: cosine=0.81 threshold=0.55 -> OWNER"),
        (11, "den INFO wake word detected"),
        (2, "den.audio INFO wake near-miss: score 0.2 (threshold 0.35)"),
    ])
    assert 11 <= jarvis_activity_age(path, NOW) <= 13


def test_an_unknown_line_keeps_jarvis_priority(tmp_path):
    path = write(tmp_path, [(5, "den.tts INFO speaking 42 words")] + [(1, TONIGHT[2][1])])
    assert jarvis_activity_age(path, NOW) < 10


def test_all_noise_tail_bounds_the_age_by_its_oldest_line(tmp_path):
    path = write(tmp_path, [(70, TONIGHT[0][1]), (3, TONIGHT[1][1])])
    assert 69 <= jarvis_activity_age(path, NOW) <= 71


def test_missing_log_and_untimestamped_log(tmp_path):
    assert jarvis_activity_age(str(tmp_path / "nope.log"), NOW) == float("inf")
    p = tmp_path / "den.log"
    p.write_text("turn\n")
    os.utime(p, (NOW - 7, NOW - 7))
    assert 6.5 <= jarvis_activity_age(str(p), NOW) <= 7.5     # the old mtime rule


def test_ollama_mode_yield_uses_it(tmp_path, monkeypatch):
    from app.core.config import settings

    path = write(tmp_path, [(600, "den INFO heard: hi")] + TONIGHT, mtime_ago=22)
    monkeypatch.setattr(settings, "JARVIS_LOG_PATH", path)
    monkeypatch.setattr(sched_mod.time, "time", lambda: NOW)
    assert sched_mod.scheduler._jarvis_recently_active() is False
    path = write(tmp_path, [(5, "den INFO heard: what time is it")])
    monkeypatch.setattr(settings, "JARVIS_LOG_PATH", path)
    assert sched_mod.scheduler._jarvis_recently_active() is True


# ---- the heartbeat (the default since 2026-12-09) ---------------------------
# den.log is under ~/Documents; a launchd service's open() there blocks on a TCC
# prompt, and the first Gemma-mode request hung the live server. The heartbeat
# lives in ~/.den.

import json  # noqa: E402

from app.core.config import settings  # noqa: E402


def beat(tmp_path, ts, phase="idle", in_turn=False, name="heartbeat.json"):
    p = tmp_path / name
    p.write_text(json.dumps({"ts": ts, "phase": phase, "in_turn": in_turn}))
    return str(p)


def test_the_default_source_is_the_heartbeat_not_documents():
    assert settings.JARVIS_LOG_PATH.endswith("/.den/heartbeat.json")
    assert "/Documents/" not in settings.JARVIS_LOG_PATH


def test_an_idle_heartbeat_is_no_activity(tmp_path):
    sched_mod._jarvis_last_busy.clear()
    assert jarvis_activity_age(beat(tmp_path, NOW - 3), NOW) == float("inf")


def test_a_turn_counts_and_is_remembered_after_it_ends(tmp_path):
    sched_mod._jarvis_last_busy.clear()
    for phase in ("listening", "stt", "thinking", "speaking", "gate"):
        path = beat(tmp_path, NOW - 2, phase=phase, name=phase + ".json")
        assert 1.5 <= jarvis_activity_age(path, NOW) <= 2.5, phase
    path = beat(tmp_path, NOW - 1, phase="idle", in_turn=True)
    assert jarvis_activity_age(path, NOW) <= 1.5
    # the turn ended; 30 s later the beat says idle, the memory says 31 s ago
    beat(tmp_path, NOW + 29, phase="idle")
    assert 30 <= jarvis_activity_age(path, NOW + 30) <= 31.5


def test_a_stale_or_broken_heartbeat_is_no_activity(tmp_path):
    sched_mod._jarvis_last_busy.clear()
    assert jarvis_activity_age(beat(tmp_path, NOW - 120, phase="speaking"), NOW) == float("inf")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert jarvis_activity_age(str(bad), NOW) == float("inf")
    assert jarvis_activity_age(str(tmp_path / "missing.json"), NOW) == float("inf")


def test_ollama_mode_yield_reads_the_heartbeat(tmp_path, monkeypatch):
    sched_mod._jarvis_last_busy.clear()
    monkeypatch.setattr(sched_mod.time, "time", lambda: NOW)
    monkeypatch.setattr(settings, "JARVIS_LOG_PATH", beat(tmp_path, NOW - 2))
    assert sched_mod.scheduler._jarvis_recently_active() is False
    monkeypatch.setattr(settings, "JARVIS_LOG_PATH", beat(tmp_path, NOW - 2, phase="thinking", name="b.json"))
    assert sched_mod.scheduler._jarvis_recently_active() is True

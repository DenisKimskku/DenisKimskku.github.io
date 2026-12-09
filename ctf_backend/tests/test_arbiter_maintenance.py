"""scripts/maintenance.py's half of the GPU lease contract: recover a lease
whose heartbeat is stale, by the same restore-only-if-unchanged rule as the
backend -- and never touch one that is fresh."""
import importlib.util
import json
import os
import subprocess
import sys
import time

import pytest

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "scripts", "maintenance.py")
_spec = importlib.util.spec_from_file_location("ctf_maintenance", _PATH)
mnt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mnt)

NOW = time.mktime((2026, 12, 8, 12, 0, 0, 0, 0, -1))


class Rig:
    def __init__(self, tmp_path):
        self.power = tmp_path / "power_state"
        self.lease = tmp_path / "ctf_gpu_lease.json"
        self.lock = tmp_path / "mlx_model.lock.d"
        self.killed, self.warmed = [], []
        self.kill_result, self.mlx_answering = "killed", False

    def write(self, heartbeat_age, power="asleep\n", now=NOW, **over):
        self.power.write_text(power)
        lease = {
            "owner_pid": 1, "since": now - 1000, "heartbeat": now - heartbeat_age,
            "mlx_pid": 4242, "slept_by_ctf": True, "prior_state": "awake",
            "prior_model_loaded": True, "written_content": "asleep\n",
            "written_mtime": self.power.stat().st_mtime_ns,
            "power_state_path": str(self.power), "news_lock_dir": str(self.lock),
            "ollama_url": "http://ollama.test:11434", "quiet_window": "01:25-05:00",
            "jarvis_model": "qwen3:8b", "jarvis_num_ctx": 16384, "jarvis_keep_alive": "24h",
        }
        lease.update(over)
        self.lease.write_text(json.dumps(lease))

    def recover(self, now=NOW, warm=None):
        return mnt.recover_gpu_lease(
            str(self.lease), now=now,
            kill=lambda pid: self.killed.append(pid) or self.kill_result,
            warm=warm or (lambda *a: self.warmed.append(a)),
            mlx_up=lambda url: self.mlx_answering)

    def claims(self):
        return sorted(self.lease.parent.glob(self.lease.name + ".recovering.*"))


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def test_no_lease_is_a_no_op(rig):
    assert rig.recover() == "none"


def test_a_fresh_heartbeat_is_never_touched(rig):
    rig.write(heartbeat_age=180)
    mtime = rig.power.stat().st_mtime_ns
    assert rig.recover() == "fresh"
    assert rig.lease.exists()
    assert rig.power.stat().st_mtime_ns == mtime
    assert rig.killed == [] and rig.warmed == []


def test_a_stale_lease_is_undone_exactly(rig):
    rig.write(heartbeat_age=181)
    out = rig.recover()
    assert "restored Jarvis to awake" in out and "warmed" in out
    assert rig.killed == [4242]
    assert rig.power.read_text() == "awake\n"
    assert rig.warmed == [("http://ollama.test:11434", "qwen3:8b", 16384, "24h")]
    assert not rig.lease.exists()


def test_a_changed_power_state_is_left_to_den(rig):
    rig.write(heartbeat_age=600)
    rig.power.write_text("awake\n")
    st = rig.power.stat().st_mtime_ns
    os.utime(rig.power, ns=(st + 10_000_000, st + 10_000_000))
    out = rig.recover()
    assert "left alone" in out
    assert rig.killed == [4242]            # the orphan still goes
    assert rig.warmed == []
    assert not rig.lease.exists()


def test_jarvis_already_asleep_stays_asleep(rig):
    rig.write(heartbeat_age=600, slept_by_ctf=False, prior_state="asleep")
    mtime = rig.power.stat().st_mtime_ns
    rig.recover()
    assert rig.power.stat().st_mtime_ns == mtime and rig.warmed == []


def test_no_warm_beside_a_news_job(rig):
    rig.write(heartbeat_age=600)
    rig.lock.mkdir()
    (rig.lock / "pid").write_text(str(os.getpid()))
    out = rig.recover()
    assert rig.power.read_text() == "awake\n"
    assert rig.warmed == [] and "warm skipped" in out


def test_no_warm_in_the_quiet_window(rig):
    three_am = time.mktime((2026, 12, 8, 3, 0, 0, 0, 0, -1))
    rig.write(heartbeat_age=600, now=three_am)
    out = rig.recover(now=three_am)
    assert rig.power.read_text() == "awake\n" and rig.warmed == [] and "warm skipped" in out


def test_a_warm_failure_still_clears_the_lease(rig):
    rig.write(heartbeat_age=600)

    def boom(*a):
        raise OSError("ollama down")
    out = mnt.recover_gpu_lease(str(rig.lease), now=NOW, kill=lambda pid: "gone", warm=boom,
                                mlx_up=lambda url: False)
    assert "warm failed" in out and not rig.lease.exists()


def test_unreadable_lease_is_reported_not_guessed(rig):
    rig.lease.write_text("{")
    assert rig.recover().startswith("unreadable")
    assert rig.lease.exists()


def test_real_paths_are_refused_under_pytest(rig):
    with pytest.raises(RuntimeError):
        mnt.recover_gpu_lease(None, now=NOW)            # the real default lease path
    rig.write(heartbeat_age=600, power_state_path=os.path.expanduser("~/.den/power_state"))
    with pytest.raises(RuntimeError):
        rig.recover()
    assert rig.killed == [] and rig.lease.exists()
    rig.write(heartbeat_age=600, ollama_url="http://localhost:11434")
    with pytest.raises(RuntimeError):
        rig.recover()


def test_kill_only_our_own_server():
    ours = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "mlx_server.py"])
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "other.py"])
    try:
        # The sleep really waits, and reaps: the test's child stays a zombie
        # (still "alive" to kill -0) until its parent polls it.
        assert mnt._kill_mlx_server(ours.pid, sleep=lambda s: (time.sleep(s), ours.poll())) \
            == "killed"
        assert ours.wait(timeout=5) is not None
        # A reused pid means our server is gone; the stranger is left alone.
        assert mnt._kill_mlx_server(other.pid) == "gone"
        assert other.poll() is None
    finally:
        for p in (ours, other):
            p.kill()
            p.wait()


def test_health_runs_the_recovery_first_and_survives_its_failure(monkeypatch, tmp_path):
    order = []

    def boom():
        order.append("lease")
        raise RuntimeError("x")
    monkeypatch.setattr(mnt, "recover_gpu_lease", boom)
    monkeypatch.setattr(mnt, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(mnt, "_notify", lambda *a: None)

    def no_net(*a, **k):
        order.append("net")
        raise OSError("offline")
    monkeypatch.setattr(mnt.urllib.request, "urlopen", no_net)
    assert mnt.health() == 1
    assert order[:2] == ["lease", "net"]


@pytest.mark.skipif(not os.path.exists("/usr/bin/python3"), reason="no system python")
def test_the_recovery_runs_on_the_launchd_python_3_9(rig):
    # Executed, not just compiled: a 3.10+ annotation or stdlib call compiles
    # fine and only fails when the def runs. No pid to kill and no model to
    # warm, so nothing outside tmp_path is touched (PYTEST_CURRENT_TEST is
    # inherited, so the real-path refusal stays armed too).
    rig.write(heartbeat_age=600, mlx_pid=None, prior_model_loaded=False)
    code = ("import importlib.util, sys; "
            "spec = importlib.util.spec_from_file_location('m', sys.argv[1]); "
            "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
            "print(m.recover_gpu_lease(sys.argv[2]))")
    res = subprocess.run(["/usr/bin/python3", "-c", code, _PATH, str(rig.lease)],
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    assert "restored Jarvis to awake" in res.stdout
    assert rig.power.read_text() == "awake\n" and not rig.lease.exists()


# ---------------------------------------------------------------------------
# Review fixes (2026-12-08)
# ---------------------------------------------------------------------------
def test_an_unreadable_power_state_keeps_the_lease_for_the_next_run(rig):
    rig.write(heartbeat_age=600)
    os.chmod(rig.power, 0)                 # EACCES here; EMFILE/EIO in the wild
    try:
        out = rig.recover()
    finally:
        os.chmod(rig.power, 0o644)
    assert "unreadable" in out
    assert rig.lease.exists() and rig.claims() == []
    assert rig.power.read_text() == "asleep\n" and rig.warmed == []
    assert "restored Jarvis to awake" in rig.recover()      # readable again


def test_a_lease_written_during_the_warm_survives(rig):
    """The review's race: the backend's own recovery and a new take while this
    warm is in flight. The old os.remove(lease_path) deleted the NEW lease."""
    rig.write(heartbeat_age=600)
    newer = {"owner_pid": os.getpid(), "since": NOW, "heartbeat": NOW}

    def warm(*a):
        rig.warmed.append(a)
        rig.lease.write_text(json.dumps(newer))
    out = rig.recover(warm=warm)
    assert "restored Jarvis to awake" in out and rig.warmed
    assert json.loads(rig.lease.read_text()) == newer and rig.claims() == []


def test_a_live_recovery_claim_is_left_to_its_recoverer(rig):
    rig.write(heartbeat_age=600)
    claim = rig.lease.parent / ("%s.recovering.%d" % (rig.lease.name, os.getppid()))
    rig.lease.rename(claim)
    assert rig.recover() == "none"
    assert claim.exists() and rig.killed == [] and rig.warmed == []
    assert rig.power.read_text() == "asleep\n"


def test_an_abandoned_recovery_claim_is_finished(rig):
    rig.write(heartbeat_age=600)
    dead = subprocess.Popen(["true"])
    dead.wait()
    claim = rig.lease.parent / ("%s.recovering.%d" % (rig.lease.name, dead.pid))
    rig.lease.rename(claim)
    out = rig.recover()
    assert "restored Jarvis to awake" in out and rig.warmed
    assert rig.claims() == [] and not rig.lease.exists()


def test_no_warm_unless_the_orphan_is_confirmed_gone(rig):
    rig.write(heartbeat_age=600)
    rig.kill_result = "unknown"            # ps could not tell us whose the pid is
    out = rig.recover()
    assert rig.power.read_text() == "awake\n"
    assert rig.warmed == [] and "warm skipped" in out


def test_no_warm_while_something_answers_on_the_mlx_port(rig):
    rig.write(heartbeat_age=600, mlx_pid=None)
    rig.mlx_answering = True
    out = rig.recover()
    assert rig.power.read_text() == "awake\n"
    assert rig.warmed == [] and "warm skipped" in out


def test_a_heartbeat_far_in_the_future_is_stale(rig):
    """A backward clock step must not make a dead backend's lease look fresh."""
    rig.write(heartbeat_age=-10)
    assert rig.recover() == "fresh"
    rig.write(heartbeat_age=-600)
    assert "restored Jarvis to awake" in rig.recover()


def test_kill_reports_unknown_when_ps_cannot_tell():
    ours = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "mlx_server.py"])
    try:
        assert mnt._kill_mlx_server(ours.pid, cmdline=lambda pid: "") == "unknown"
        assert ours.poll() is None
    finally:
        ours.kill()
        ours.wait()


def test_the_port_probe_refuses_the_real_mlx_port_under_pytest():
    with pytest.raises(RuntimeError):
        mnt._mlx_answering("http://127.0.0.1:11500")

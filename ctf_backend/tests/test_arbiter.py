"""GPU arbiter state machine (CTF_LLM_BACKEND=mlx).

Every path is a tmp path, Ollama and the MLX server are an httpx
MockTransport, the MLX process is a fake (or a throwaway child that only
sleeps), and the clock is fake. Nothing here can reach ~/.den, the real news
lock, the real Ollama, or a model.
"""
import asyncio
import contextlib
import json
import os
import subprocess
import sys
import time

import httpx
import pytest

from app.core.config import settings
from app.services import scheduler as scheduler_mod
from app.services.scheduler import (
    GpuArbiter, OllamaScheduler, RealPathRefused, _SHED_EVICT, _SHED_FOREIGN, _SHED_NEWS,
    _SHED_START, _SHED_UNKNOWN, _SHED_VOICE, real_path_violations,
)

JARVIS = "qwen3:8b"
OLLAMA = "http://ollama.test:11434"
MLX = "http://mlx.test:11500"


def local_epoch(hour, minute=0):
    return time.mktime((2026, 12, 8, hour, minute, 0, 0, 0, -1))


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t

    async def sleep(self, seconds):
        self.t += seconds
        await asyncio.sleep(0)


class Net:
    """Ollama (/api/ps, /api/chat) and the MLX server (/health)."""

    def __init__(self):
        self.resident = []
        self.chat = []
        self.unload_evicts = True
        self.ollama_up = True
        self.mlx_up = False
        self.mlx_pid = None        # what /health reports; the arbiter checks it
        self.mlx_proc = None       # a terminated server stops answering

    def handler(self, request):
        host, path = request.url.host, request.url.path
        if host == "mlx.test":
            exited = self.mlx_proc is not None and self.mlx_proc.returncode is not None
            if path == "/health" and self.mlx_up and not exited:
                return httpx.Response(200, json={"status": "ok", "pid": self.mlx_pid})
            raise httpx.ConnectError("mlx down")
        if not self.ollama_up:
            raise httpx.ConnectError("ollama down")
        if path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": n} for n in self.resident]})
        if path == "/api/chat":
            body = json.loads(request.content)
            self.chat.append(body)
            if body.get("keep_alive") == 0 and not body.get("messages"):
                if self.unload_evicts and body["model"] in self.resident:
                    self.resident.remove(body["model"])
            elif body["model"] not in self.resident:
                self.resident.append(body["model"])
            return httpx.Response(200, json={})
        return httpx.Response(404)

    @property
    def unloads(self):
        return [c for c in self.chat if c.get("keep_alive") == 0]

    @property
    def warms(self):
        return [c for c in self.chat if c.get("keep_alive") != 0]


class FakeProc:
    _next = 40000

    def __init__(self, argv):
        FakeProc._next += 1
        self.pid = FakeProc._next
        self.argv = argv
        self.returncode = None
        self.terminated = self.killed = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -15

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


class Rig:
    def __init__(self, tmp_path, hour=12):
        self.power = tmp_path / "den" / "power_state"
        self.power.parent.mkdir()
        self.power.write_text("awake\n")
        self.lease = tmp_path / "den" / "ctf_gpu_lease.json"
        self.lock = tmp_path / "mlx_model.lock.d"
        self.log = tmp_path / "den.log"
        self.clock = Clock(local_epoch(hour))
        self.net = Net()
        self.net.resident = [JARVIS]
        self.procs = []
        self.spawn_ok = True
        self.arb = self.make()

    def make(self, **kw):
        args = dict(
            power_state_path=str(self.power), lease_path=str(self.lease),
            news_lock_dir=str(self.lock), jarvis_log_path=str(self.log),
            ollama_url=OLLAMA, mlx_url=MLX, spawn_argv=["fake-python", "mlx_server.py"],
            spawn=self.spawn, transport=httpx.MockTransport(self.net.handler),
            clock=self.clock, sleep=self.clock.sleep, ticker=False,
        )
        args.update(kw)
        return GpuArbiter(**args)

    def spawn(self, argv):
        proc = FakeProc(argv)
        self.procs.append(proc)
        if self.spawn_ok:
            self.net.mlx_up, self.net.mlx_pid, self.net.mlx_proc = True, proc.pid, proc
        else:
            proc.returncode = 1
        return proc

    def lease_data(self):
        return json.loads(self.lease.read_text())

    def jarvis_spoke(self, ago=0.0):
        self.log.write_text("turn\n")
        t = self.clock.t - ago
        os.utime(self.log, (t, t))

    def den_writes(self, state):
        """Den's voice wake / Home switch: same writer semantics as den/power.py."""
        before = self.power.stat().st_mtime_ns
        self.power.write_text(state + "\n")
        # Guarantee a new mtime even on a coarse clock.
        os.utime(self.power, ns=(before + 10_000_000, before + 10_000_000))

    def hold_news_lock(self, pid=None):
        self.lock.mkdir(exist_ok=True)
        (self.lock / "pid").write_text(str(pid or os.getpid()))


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# Taking the GPU
# ---------------------------------------------------------------------------
def test_take_sleeps_jarvis_unloads_qwen_then_spawns(rig):
    assert run(rig.arb.acquire()) is None

    assert rig.power.read_text() == "asleep\n"
    assert [c["model"] for c in rig.net.unloads] == [JARVIS]
    assert rig.net.unloads[0] == {"model": JARVIS, "messages": [], "keep_alive": 0}
    assert JARVIS not in rig.net.resident
    assert len(rig.procs) == 1

    lease = rig.lease_data()
    assert lease["slept_by_ctf"] is True
    assert lease["prior_state"] == "awake"
    assert lease["prior_model_loaded"] is True
    assert lease["written_content"] == "asleep\n"
    # The recorded mtime is the real file's: that is what recovery compares.
    assert lease["written_mtime"] == rig.power.stat().st_mtime_ns
    assert lease["mlx_pid"] == rig.procs[0].pid
    assert lease["owner_pid"] == os.getpid()
    assert oct(rig.lease.stat().st_mode & 0o777) == "0o600"


def test_lease_is_written_before_power_state(rig, monkeypatch):
    def broken(lease):
        raise OSError("disk full")
    monkeypatch.setattr(rig.arb, "_write_lease", broken)

    assert run(rig.arb.acquire()) == _SHED_UNKNOWN
    # No lease, so power_state was never touched and nothing was unloaded.
    assert rig.power.read_text() == "awake\n"
    assert rig.net.unloads == [] and rig.procs == []
    assert not os.path.exists(str(rig.power) + ".ctf-tmp")


def test_second_acquire_reuses_the_running_server(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    writes = rig.power.stat().st_mtime_ns
    assert run(rig.arb.acquire()) is None
    assert len(rig.procs) == 1
    assert rig.power.stat().st_mtime_ns == writes


def test_a_dead_server_is_respawned_without_retaking(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.procs[0].returncode = -9
    rig.net.mlx_up = False
    mtime = rig.power.stat().st_mtime_ns
    assert run(rig.arb.acquire()) is None
    assert len(rig.procs) == 2
    assert rig.power.stat().st_mtime_ns == mtime
    assert rig.lease_data()["mlx_pid"] == rig.procs[1].pid


def test_an_unhealthy_live_server_is_stopped_before_a_respawn(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.net.mlx_up = False                     # alive, but /health stopped answering
    assert run(rig.arb.acquire()) is None
    assert rig.procs[0].terminated             # never two servers at once
    assert len(rig.procs) == 2 and rig.procs[1].returncode is None


def test_jarvis_already_asleep_is_left_exactly_as_found(rig):
    rig.power.write_text("asleep\n")
    rig.net.resident = []
    mtime = rig.power.stat().st_mtime_ns

    assert run(rig.arb.acquire()) is None
    assert rig.power.stat().st_mtime_ns == mtime
    lease = rig.lease_data()
    assert lease["slept_by_ctf"] is False and lease["prior_state"] == "asleep"
    assert lease["mlx_pid"] == rig.procs[0].pid   # still leased: crash recovery needs it

    rig.arb.release()
    rig.clock.t += 600
    run(rig.arb.tick())
    assert rig.procs[0].terminated
    assert rig.power.read_text() == "asleep\n"
    assert rig.power.stat().st_mtime_ns == mtime
    assert rig.net.warms == []
    assert not rig.lease.exists()


def test_asleep_with_its_model_still_loaded_is_not_ours_to_evict(rig):
    rig.power.write_text("asleep\n")
    assert run(rig.arb.acquire()) == (
        f"Another local workload ({JARVIS}) currently holds the GPU. Retry shortly.")
    assert rig.net.unloads == [] and rig.procs == []


def test_jarvis_model_alone_does_not_trigger_the_old_non_ctf_check(rig):
    assert run(rig.arb.precheck()) is None


def test_another_resident_model_sheds(rig):
    rig.net.resident = [JARVIS, "llama3.2:3b"]
    assert "llama3.2:3b" in run(rig.arb.acquire())
    assert rig.power.read_text() == "awake\n" and rig.procs == []


def test_ollama_unreachable_sheds_and_touches_nothing(rig):
    rig.net.ollama_up = False
    assert run(rig.arb.acquire()) == _SHED_UNKNOWN
    assert rig.power.read_text() == "awake\n" and not rig.lease.exists()


def test_qwen_that_will_not_unload_rolls_everything_back(rig):
    rig.net.unload_evicts = False
    assert run(rig.arb.acquire()) == _SHED_EVICT
    assert rig.power.read_text() == "awake\n"
    assert not rig.lease.exists()
    assert rig.procs == []


def test_server_that_dies_on_start_rolls_back(rig):
    rig.spawn_ok = False
    assert run(rig.arb.acquire()) == _SHED_START
    assert rig.power.read_text() == "awake\n"
    assert not rig.lease.exists()
    assert len(rig.net.warms) == 1          # Jarvis gets its model back


def test_health_timeout_stops_the_server_and_rolls_back(rig):
    rig.arb = rig.make(spawn=lambda argv: FakeProc(argv), start_timeout_s=5)
    rig.procs = []
    assert run(rig.arb.acquire()) == _SHED_START
    assert rig.power.read_text() == "awake\n"
    assert not rig.lease.exists()


def test_a_server_we_did_not_spawn_on_the_port_sheds_before_jarvis_is_touched(rig):
    rig.net.mlx_up, rig.net.mlx_pid = True, 99999      # a manual shadow run, say
    assert "MLX server on mlx.test:11500" in run(rig.arb.acquire())
    assert rig.power.read_text() == "awake\n"
    assert rig.net.unloads == [] and rig.procs == [] and not rig.lease.exists()


def test_an_orphan_answering_on_the_port_is_not_taken_for_our_server(rig):
    def spawn(argv):
        proc = FakeProc(argv)                         # ours never comes up...
        rig.procs.append(proc)
        rig.net.mlx_up, rig.net.mlx_pid = True, 99999  # ...someone else answers
        return proc
    rig.arb = rig.make(spawn=spawn, start_timeout_s=5)
    assert run(rig.arb.acquire()) == _SHED_START
    assert rig.procs[0].terminated
    assert rig.power.read_text() == "awake\n" and not rig.lease.exists()


def test_start_probes_are_short_so_a_wake_during_the_load_is_seen(rig):
    # The real server listens before it loads, so a probe during the load
    # waits out its whole timeout; Den's wake is only checked between probes.
    timeouts = []
    real = rig.net.handler

    def handler(request):
        if request.url.host == "mlx.test" and rig.procs:
            timeouts.append(request.extensions["timeout"]["read"])
        return real(request)

    def spawn(argv):
        proc = FakeProc(argv)                         # still loading
        rig.procs.append(proc)
        return proc
    rig.arb = rig.make(spawn=spawn, transport=httpx.MockTransport(handler),
                       start_timeout_s=3)
    assert run(rig.arb.acquire()) == _SHED_START
    assert timeouts and max(timeouts) <= 1.0


def test_a_failed_start_backs_off_instead_of_bouncing_jarvis(rig):
    rig.spawn_ok = False
    assert run(rig.arb.acquire()) == _SHED_START
    assert (len(rig.net.unloads), len(rig.net.warms), len(rig.procs)) == (1, 1, 1)

    rig.clock.t += 299
    assert run(rig.arb.acquire()) == _SHED_START
    assert run(rig.arb.precheck()) == _SHED_START          # what /chat's 503 says
    # Jarvis's 5.8 GB was not unloaded and re-warmed a second time.
    assert (len(rig.net.unloads), len(rig.net.warms), len(rig.procs)) == (1, 1, 1)

    rig.clock.t += 1
    rig.spawn_ok = True
    assert run(rig.arb.acquire()) is None
    assert len(rig.procs) == 2


def test_a_qwen_that_will_not_unload_backs_off_too(rig):
    rig.net.unload_evicts = False
    assert run(rig.arb.acquire()) == _SHED_EVICT
    assert run(rig.arb.acquire()) == _SHED_START
    assert len(rig.net.unloads) == 1


def test_a_request_cancelled_mid_start_is_not_idled_out_at_once(rig):
    def spawn(argv):
        proc = FakeProc(argv)                         # still loading
        rig.procs.append(proc)
        return proc
    rig.arb = rig.make(spawn=spawn)

    async def scenario():
        task = asyncio.ensure_future(rig.arb.acquire())
        while not rig.procs:
            await asyncio.sleep(0)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        await rig.arb.tick()
    run(scenario())
    # The ticker owns it now and gives it back after a full idle period.
    assert not rig.procs[0].terminated
    assert rig.power.read_text() == "asleep\n" and rig.lease.exists()
    rig.clock.t += 600
    run(rig.arb.tick())
    assert rig.procs[0].terminated and rig.power.read_text() == "awake\n"


# ---------------------------------------------------------------------------
# Den, by voice or by the Home switch
# ---------------------------------------------------------------------------
def test_mid_conversation_sheds_with_the_existing_message(rig):
    rig.jarvis_spoke(ago=5)
    assert run(rig.arb.acquire()) == _SHED_VOICE
    assert rig.power.read_text() == "awake\n" and rig.procs == []


def test_voice_wake_stops_mlx_and_drops_the_lease_without_a_restore(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()

    rig.den_writes("awake")            # "Hey Den": Jarvis flips itself awake...
    rig.net.resident.append(JARVIS)    # ...and warms qwen3 itself
    run(rig.arb.tick())

    assert rig.procs[0].terminated
    assert not rig.lease.exists()
    assert rig.power.read_text() == "awake\n"
    assert rig.net.warms == []         # Jarvis warmed itself; we sent nothing
    # Shed until Jarvis has been idle a full window.
    assert run(rig.arb.acquire()) == _SHED_VOICE
    rig.clock.t += 30
    rig.jarvis_spoke()                 # Den is talking
    rig.clock.t += 30
    assert run(rig.arb.precheck()) == _SHED_VOICE
    rig.clock.t += 16
    assert run(rig.arb.precheck()) is None


def test_a_wake_with_no_speech_still_gets_its_quiet_window(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.den_writes("awake")            # Home switch, nobody speaks
    run(rig.arb.tick())
    rig.clock.t += 44
    assert run(rig.arb.precheck()) == _SHED_VOICE
    rig.clock.t += 2
    assert run(rig.arb.precheck()) is None


def test_home_switch_off_while_leased_is_never_restored_to_awake(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.den_writes("asleep")           # same content, new mtime: still Den's
    run(rig.arb.tick())
    assert rig.procs[0].terminated
    assert not rig.lease.exists()
    rig.clock.t += 3600
    run(rig.arb.tick())
    assert rig.power.read_text() == "asleep\n"
    assert rig.net.warms == []


def test_a_wake_while_qwen_unloads_aborts_at_once(rig):
    real = rig.net.handler

    def handler(request):
        res = real(request)
        if request.url.path == "/api/chat":
            rig.den_writes("awake")    # "Hey Den" lands mid-unload...
            rig.net.resident.append(JARVIS)   # ...and Jarvis reloads qwen3
        return res
    rig.arb = rig.make(transport=httpx.MockTransport(handler))
    start = rig.clock.t
    assert run(rig.arb.acquire()) == _SHED_VOICE
    assert rig.clock.t - start < 1               # not the 20 s unload deadline
    assert rig.power.read_text() == "awake\n"
    assert not rig.lease.exists() and rig.procs == [] and rig.net.warms == []


def test_a_wake_during_server_start_aborts_and_restores_nothing(rig):
    def spawn(argv):
        rig.den_writes("awake")        # Den speaks while Gemma is loading
        return FakeProc(argv)          # never becomes healthy
    rig.arb = rig.make(spawn=spawn)
    assert run(rig.arb.acquire()) == _SHED_VOICE
    assert rig.power.read_text() == "awake\n"
    assert not rig.lease.exists()
    assert rig.net.warms == []


# ---------------------------------------------------------------------------
# Idle give-back
# ---------------------------------------------------------------------------
def test_idle_timeout_restores_jarvis_exactly(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()

    rig.clock.t += 599
    run(rig.arb.tick())
    assert not rig.procs[0].terminated
    assert rig.lease_data()["heartbeat"] == rig.clock.t

    rig.clock.t += 1
    run(rig.arb.tick())
    assert rig.procs[0].terminated
    assert rig.power.read_text() == "awake\n"
    assert rig.net.warms == [{
        "model": JARVIS, "messages": [{"role": "user", "content": "hi"}],
        "stream": False, "think": False, "keep_alive": "24h",
        "options": {"temperature": 0.0, "num_ctx": 16384, "num_predict": 8},
    }]
    assert not rig.lease.exists()


def test_no_warm_when_jarvis_had_no_model_loaded(rig):
    rig.net.resident = []
    assert run(rig.arb.acquire()) is None
    assert rig.net.unloads == []
    rig.arb.release()
    rig.clock.t += 600
    run(rig.arb.tick())
    assert rig.power.read_text() == "awake\n"
    assert rig.net.warms == []


def test_an_inference_in_flight_is_never_idled_out(rig):
    assert run(rig.arb.acquire()) is None      # no release: still generating
    rig.clock.t += 3600
    run(rig.arb.tick())
    assert not rig.procs[0].terminated
    assert rig.power.read_text() == "asleep\n"


# ---------------------------------------------------------------------------
# News jobs and the quiet window
# ---------------------------------------------------------------------------
def test_news_lock_sheds_before_anything_is_touched(rig):
    rig.hold_news_lock()
    assert run(rig.arb.acquire()) == _SHED_NEWS
    assert rig.power.read_text() == "awake\n" and rig.procs == [] and rig.net.chat == []


def test_a_dead_news_job_lock_is_ignored(rig):
    dead = subprocess.Popen(["true"])
    dead.wait()
    rig.hold_news_lock(dead.pid)
    assert run(rig.arb.acquire()) is None


def test_news_lock_stops_mlx_at_once_and_skips_the_warm(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.hold_news_lock()
    run(rig.arb.tick())
    assert rig.procs[0].terminated
    assert rig.lease.exists()                  # Jarvis is still ours to give back
    assert run(rig.arb.precheck()) == _SHED_NEWS

    rig.clock.t += 600
    run(rig.arb.tick())
    assert rig.power.read_text() == "awake\n"  # Jarvis restored...
    assert rig.net.warms == []                 # ...but no 5.8 GB beside Gemma
    assert not rig.lease.exists()


def test_acquire_itself_stops_mlx_when_a_news_job_holds_the_lock(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.hold_news_lock()                       # before any tick has seen it
    assert run(rig.arb.acquire()) == _SHED_NEWS
    assert rig.procs[0].terminated
    assert rig.lease.exists()                  # Jarvis is still ours to give back


def test_news_lock_kills_even_while_acquire_holds_the_lock(rig):
    assert run(rig.arb.acquire()) is None

    async def scenario():
        async with rig.arb._lock:
            rig.hold_news_lock()
            await rig.arb.tick()
    run(scenario())
    assert rig.procs[0].killed


def test_news_lock_appearing_during_start_aborts(rig):
    def spawn(argv):
        rig.hold_news_lock()
        return FakeProc(argv)
    rig.arb = rig.make(spawn=spawn)
    assert run(rig.arb.acquire()) == _SHED_NEWS
    assert rig.power.read_text() == "awake\n"
    assert rig.net.warms == []                 # lock held: restore without the warm


def test_a_server_that_exits_for_a_news_job_is_a_yield_not_a_failure(rig):
    def spawn(argv):
        rig.hold_news_lock()
        proc = FakeProc(argv)
        proc.returncode = 3                    # mlx_server's own EXIT_NEWS_LOCK
        return proc
    rig.arb = rig.make(spawn=spawn)
    assert run(rig.arb.acquire()) == _SHED_NEWS
    (rig.lock / "pid").write_text(str(_dead_pid()))   # the job finished
    rig.arb._spawn = rig.spawn
    assert run(rig.arb.acquire()) is None      # no 5-minute back-off


def test_quiet_window_sheds(tmp_path):
    rig = Rig(tmp_path, hour=1)
    rig.clock.t = local_epoch(1, 30)
    assert "01:25-05:00" in run(rig.arb.acquire())
    assert rig.power.read_text() == "awake\n" and rig.procs == []
    rig.clock.t = local_epoch(5, 0)
    assert run(rig.arb.acquire()) is None


def test_quiet_window_start_stops_a_running_server(tmp_path):
    rig = Rig(tmp_path, hour=1)
    rig.clock.t = local_epoch(1, 24)
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.clock.t = local_epoch(1, 25)
    run(rig.arb.tick())
    assert rig.procs[0].terminated


def test_a_request_at_the_quiet_window_start_stops_the_server_too(tmp_path):
    rig = Rig(tmp_path, hour=1)
    rig.clock.t = local_epoch(1, 24)
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.clock.t = local_epoch(1, 25)
    assert "01:25-05:00" in run(rig.arb.acquire())
    assert rig.procs[0].terminated


# ---------------------------------------------------------------------------
# Crash recovery
# ---------------------------------------------------------------------------
def _sleeper(*argv):
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", *argv])


def _crashed_lease(rig, mlx_pid, owner_pid, power_content="asleep\n"):
    rig.power.write_text(power_content)
    st = rig.power.stat()
    lease = {"v": 1, "owner_pid": owner_pid, "since": rig.clock.t - 900,
             "heartbeat": rig.clock.t - 5, "mlx_pid": mlx_pid,
             "slept_by_ctf": True, "prior_state": "awake", "prior_model_loaded": True,
             "written_content": "asleep\n", "written_mtime": st.st_mtime_ns}
    rig.lease.write_text(json.dumps(lease))
    return lease


def _dead_pid():
    p = subprocess.Popen(["true"])
    p.wait()
    return p.pid


def test_startup_recovers_a_crashed_lease(rig, monkeypatch):
    rig.net.resident = []
    orphan = _sleeper("mlx_server.py", "--port", "11500")
    # A real process has to die between polls. The fake clock's sleep returns at
    # once, so on a slow CI VM the orphan outlived all 40 polls and the arbiter
    # (rightly) refused to warm qwen3 beside a Gemma it could not prove gone.
    fake_sleep = rig.arb._sleep

    async def real_sleep(seconds):
        await asyncio.sleep(min(seconds, 0.1))
        await fake_sleep(seconds)
    monkeypatch.setattr(rig.arb, "_sleep", real_sleep)
    try:
        _crashed_lease(rig, orphan.pid, _dead_pid())
        run(rig.arb.tick())
        assert orphan.wait(timeout=5) is not None
    finally:
        orphan.kill()
    assert rig.power.read_text() == "awake\n"
    assert len(rig.net.warms) == 1
    assert not rig.lease.exists()


def test_recovery_leaves_a_changed_power_state_alone(rig):
    rig.net.resident = []
    _crashed_lease(rig, None, _dead_pid())
    rig.den_writes("awake")
    run(rig.arb.tick())
    assert rig.power.read_text() == "awake\n"
    assert rig.net.warms == []
    assert not rig.lease.exists()


def test_recovery_never_kills_a_pid_that_is_not_our_server(rig):
    stranger = _sleeper("something_else.py")
    try:
        _crashed_lease(rig, stranger.pid, _dead_pid())
        run(rig.arb.tick())
        assert stranger.poll() is None
    finally:
        stranger.kill()
        stranger.wait()


def test_a_live_foreign_lease_sheds_and_is_not_recovered(rig):
    _crashed_lease(rig, None, os.getppid())     # another live process, fresh heartbeat
    assert run(rig.arb.acquire()) == _SHED_FOREIGN
    run(rig.arb.tick())
    assert rig.lease.exists()
    assert rig.power.read_text() == "asleep\n"


def test_a_lease_taken_away_makes_the_backend_stand_down(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.lease.unlink()                          # maintenance.py recovered it
    run(rig.arb.tick())
    assert rig.procs[0].terminated
    assert rig.power.read_text() == "asleep\n"  # not ours any more
    assert rig.arb._lease is None


# ---------------------------------------------------------------------------
# Never the real machine from pytest
# ---------------------------------------------------------------------------
def test_real_defaults_are_all_flagged():
    home = os.path.expanduser
    bad = real_path_violations(
        home("~/.den/power_state"), home("~/.den/ctf_gpu_lease.json"), "/tmp/mlx_model.lock.d",
        "http://localhost:11434", [home("~/.venvs/ctf-mlx/bin/python"), "mlx_server.py"])
    assert bad == ["power_state", "lease", "news_lock", "ollama_url", "mlx_spawn"]
    assert "ollama_url" in real_path_violations("/x/a", "/x/b", "/x/c", "http://127.0.0.1:11434", [])
    if sys.platform == "darwin":  # /tmp is a symlink to /private/tmp only on macOS
        assert "news_lock" in real_path_violations("/x/a", "/x/b", "/private/tmp/mlx_model.lock.d",
                                                   "http://h.invalid", [])


def test_tmp_paths_are_not_flagged(rig):
    assert real_path_violations(str(rig.power), str(rig.lease), str(rig.lock), OLLAMA,
                                ["fake-python", "mlx_server.py"]) == []


def test_the_settings_arbiter_refuses_to_act_under_pytest():
    arb = GpuArbiter.from_settings()
    for call in (arb.acquire, arb.precheck, arb.tick):
        with pytest.raises(RealPathRefused):
            run(call())


def test_spawn_argv_from_settings_is_refused():
    assert "mlx_spawn" in real_path_violations("/x/a", "/x/b", "/x/c", "http://h.invalid",
                                               settings.MLX_SPAWN_ARGV)


# ---------------------------------------------------------------------------
# The scheduler in mlx mode
# ---------------------------------------------------------------------------
def test_should_yield_in_mlx_mode_uses_the_arbiter(rig, monkeypatch):
    monkeypatch.setattr(settings, "LLM_BACKEND", "mlx")
    sched = OllamaScheduler()
    sched._arbiter = rig.arb
    assert run(sched.should_yield()) is None            # qwen3:8b resident is fine
    rig.jarvis_spoke()
    assert run(sched.should_yield()) == _SHED_VOICE
    assert rig.power.read_text() == "awake\n"           # read-only


def test_should_yield_in_mlx_mode_starts_the_watchdog(monkeypatch):
    # Its first tick is the crash recovery; the first /chat must not wait for
    # a page view to run it.
    monkeypatch.setattr(settings, "LLM_BACKEND", "mlx")
    started = []

    class A:
        def ensure_started(self):
            started.append(1)

        async def precheck(self):
            return None
    sched = OllamaScheduler()
    sched._arbiter = A()
    assert run(sched.should_yield()) is None and started == [1]


def test_should_yield_in_mlx_mode_fails_closed_on_real_paths(monkeypatch):
    monkeypatch.setattr(settings, "LLM_BACKEND", "mlx")
    assert run(OllamaScheduler().should_yield()) == _SHED_UNKNOWN


def test_warmup_never_touches_ollama_in_mlx_mode(monkeypatch, fake_ollama):
    monkeypatch.setattr(settings, "LLM_BACKEND", "mlx")
    sched = OllamaScheduler()
    sched._arbiter = type("A", (), {"ensure_started": lambda self: None})()

    async def go():
        sched.schedule_warmup()
        await asyncio.sleep(0)
    run(go())
    assert sched._warm_task is None
    assert fake_ollama.calls == []


def test_ollama_mode_never_builds_the_arbiter(monkeypatch, tmp_path):
    sched = OllamaScheduler()
    monkeypatch.setattr(sched, "_jarvis_recently_active", lambda: False)
    monkeypatch.setattr(sched, "_in_quiet_hours", lambda: False)
    monkeypatch.setattr(type(sched), "MLX_LOCK_DIR", "/nonexistent/lock")
    monkeypatch.setattr(type(sched), "GPU_LEASE_PATH", str(tmp_path / "lease.json"))
    monkeypatch.setattr(type(sched), "MLX_ADDR", None)
    assert settings.LLM_BACKEND == "ollama"
    assert run(sched.should_yield()) is None
    assert sched._arbiter is None


def test_the_ticker_survives_a_bad_tick_and_stops_on_refusal(rig, monkeypatch):
    calls = []

    async def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("boom")
        raise RealPathRefused("stop")

    arb = rig.make(ticker=True)
    monkeypatch.setattr(arb, "tick", flaky)

    async def go():
        arb.ensure_started()
        await asyncio.wait_for(arb._task, 2)
    run(go())
    assert len(calls) == 2


def test_default_spawn_gives_the_server_no_secrets(monkeypatch, tmp_path):
    seen = {}

    class P:
        def __init__(self, argv, **kw):
            seen.update(kw)
            self.pid = 1
    monkeypatch.setattr(scheduler_mod.subprocess, "Popen", P)
    monkeypatch.setenv("CTF_FLAG_HMAC_KEY", "secret")
    monkeypatch.setenv("CTF_MLX_PORT", "11500")
    scheduler_mod._default_spawn(["x"], str(tmp_path / "mlx.log"))
    env = seen["env"]
    assert "CTF_FLAG_HMAC_KEY" not in env and env["CTF_MLX_PORT"] == "11500"
    assert env["HF_HUB_OFFLINE"] == "1"
    assert "start_new_session" not in seen


# ---------------------------------------------------------------------------
# Review fixes (2026-12-08): unknown is never "Den changed it"
# ---------------------------------------------------------------------------
@contextlib.contextmanager
def unreadable(path):
    """A non-ENOENT failure on open(): EACCES here, EMFILE/EIO in the wild."""
    os.chmod(path, 0)
    try:
        yield
    finally:
        os.chmod(path, 0o644)


def test_an_unreadable_power_state_mid_hold_keeps_the_lease_and_restores_later(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    with unreadable(rig.power):
        run(rig.arb.tick())
        assert rig.lease.exists() and rig.arb._lease is not None
        assert not rig.procs[0].terminated
        assert run(rig.arb.precheck()) == _SHED_UNKNOWN
        rig.clock.t += 600                 # idle, but the restore must wait
        run(rig.arb.tick())
        assert rig.lease.exists()
    assert rig.power.read_text() == "asleep\n"
    run(rig.arb.tick())                    # readable again: the normal give-back
    assert rig.power.read_text() == "awake\n" and len(rig.net.warms) == 1
    assert not rig.lease.exists()


def test_take_refuses_an_unreadable_power_state(rig):
    with unreadable(rig.power):
        assert run(rig.arb.acquire()) == _SHED_UNKNOWN
    assert not rig.lease.exists() and rig.net.unloads == [] and rig.procs == []


def test_an_unreadable_lease_is_never_overwritten_as_den_s_own_sleep(rig):
    rig.net.resident = []
    rig.power.write_text("asleep\n")       # the CTF's, from the lease we cannot read
    rig.lease.write_text("{")
    assert run(rig.arb.acquire()) == _SHED_UNKNOWN
    run(rig.arb.tick())
    assert rig.lease.read_text() == "{" and rig.procs == []


def test_an_unreadable_lease_mid_hold_is_not_lease_lost(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    with unreadable(rig.lease):
        run(rig.arb.tick())
        assert not rig.procs[0].terminated and rig.arb._lease is not None
    run(rig.arb.tick())
    assert rig.lease_data()["heartbeat"] == rig.clock.t


def test_give_back_with_an_unreadable_power_state_keeps_the_lease(rig):
    assert run(rig.arb.acquire()) is None
    lease = rig.arb._lease
    with unreadable(rig.power):
        run(rig.arb._give_back(lease))
    assert rig.lease.exists() and rig.arb._lease is lease
    assert rig.power.read_text() == "asleep\n" and rig.net.warms == []


# ---------------------------------------------------------------------------
# Residency is watched for as long as Gemma runs
# ---------------------------------------------------------------------------
def test_qwen_loaded_behind_our_back_stops_mlx_at_once_and_is_left_alone(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.net.resident.append(JARVIS)        # a Jarvis turn already past is_asleep()
    run(rig.arb.tick())
    assert rig.procs[0].terminated
    assert rig.power.read_text() == "awake\n"
    assert rig.net.warms == []             # 5.8 GB already resident: no re-warm
    assert not rig.lease.exists()
    # Backoff: the next request must not unload the model that just appeared.
    assert run(rig.arb.acquire()) == _SHED_VOICE
    assert len(rig.net.unloads) == 1
    rig.clock.t += 46
    assert run(rig.arb.precheck()) is None


def test_acquire_never_reuses_the_server_beside_a_resident_model(rig):
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.net.resident.append("llama3:8b")   # benchmark_models.py, straight to Ollama
    assert "llama3:8b" in run(rig.arb.acquire())
    assert rig.procs[0].terminated and rig.net.warms == []


# ---------------------------------------------------------------------------
# _take re-reads after its await and checks again right before the rename
# ---------------------------------------------------------------------------
def test_a_home_switch_off_during_take_is_recorded_not_overwritten(rig):
    real, calls = rig.net.handler, []

    def handler(request):
        if request.url.path == "/api/ps":
            calls.append(1)
            if len(calls) == 2:                # _take's own /api/ps; precheck made the 1st
                rig.den_writes("asleep")       # Home off: printf asleep + unload
                rig.net.resident.remove(JARVIS)
        return real(request)
    rig.arb = rig.make(transport=httpx.MockTransport(handler))
    assert run(rig.arb.acquire()) is None
    lease = rig.lease_data()
    assert lease["slept_by_ctf"] is False and lease["prior_state"] == "asleep"
    rig.arb.release()
    rig.clock.t += 600
    run(rig.arb.tick())
    assert rig.power.read_text() == "asleep\n"   # Den's off stands
    assert rig.net.warms == []


def test_a_wake_landing_just_before_the_rename_aborts_the_take(rig):
    arb = rig.arb
    real_write = arb._write_lease

    def write_then_den_speaks(lease):
        real_write(lease)
        if not getattr(write_then_den_speaks, "fired", False):
            write_then_den_speaks.fired = True
            rig.den_writes("awake")            # "Hey Den" between read and replace
            rig.jarvis_spoke()
    arb._write_lease = write_then_den_speaks
    assert run(arb.acquire()) == _SHED_VOICE
    assert rig.power.read_text() == "awake\n"
    assert not rig.lease.exists() and rig.net.unloads == [] and rig.procs == []
    assert not os.path.exists(str(rig.power) + ".ctf-tmp")


# ---------------------------------------------------------------------------
# Recovery claims the lease, and warms only when Gemma is confirmed gone
# ---------------------------------------------------------------------------
def test_recovery_never_deletes_a_lease_written_while_it_warmed(rig):
    rig.net.resident = []
    _crashed_lease(rig, None, _dead_pid())
    real = rig.net.handler
    newer = {"owner_pid": os.getpid(), "since": 1.0, "heartbeat": rig.clock.t}

    def handler(request):
        if request.url.path == "/api/chat" and json.loads(request.content).get("messages"):
            rig.lease.write_text(json.dumps(newer))    # another taker, mid-warm
        return real(request)
    rig.arb = rig.make(transport=httpx.MockTransport(handler))
    run(rig.arb.tick())
    assert rig.power.read_text() == "awake\n" and len(rig.net.warms) == 1
    assert rig.lease_data() == newer
    assert not list(rig.lease.parent.glob("*.recovering.*"))


def test_a_live_recovery_claim_sheds_and_touches_nothing(rig):
    claim = rig.lease.parent / ("%s.recovering.%d" % (rig.lease.name, os.getppid()))
    claim.write_text("{}")
    assert run(rig.arb.acquire()) == _SHED_FOREIGN
    assert rig.net.unloads == [] and rig.procs == [] and claim.exists()


def test_an_abandoned_recovery_claim_is_finished(rig):
    rig.net.resident = []
    _crashed_lease(rig, None, _dead_pid())
    claim = rig.lease.parent / ("%s.recovering.%d" % (rig.lease.name, _dead_pid()))
    rig.lease.rename(claim)
    run(rig.arb.tick())
    assert rig.power.read_text() == "awake\n" and len(rig.net.warms) == 1
    assert not claim.exists() and not rig.lease.exists()


def test_recovery_skips_the_warm_when_ps_cannot_confirm_the_orphan_is_gone(rig):
    rig.net.resident = []
    orphan = _sleeper("mlx_server.py", "--port", "11500")
    try:
        _crashed_lease(rig, orphan.pid, _dead_pid())
        rig.arb = rig.make(cmdline=lambda pid: "")     # ps failed (fork EAGAIN)
        run(rig.arb.tick())
        assert orphan.poll() is None                     # not ours to kill blind
        assert rig.power.read_text() == "awake\n"        # Jarvis is still given back
        assert rig.net.warms == []                       # but loads on Den's next turn
    finally:
        orphan.kill()
        orphan.wait()


def test_recovery_skips_the_warm_while_something_answers_on_the_mlx_port(rig):
    rig.net.resident = []
    _crashed_lease(rig, None, _dead_pid())
    rig.net.mlx_up = True                                # an orphan we have no pid for
    run(rig.arb.tick())
    assert rig.power.read_text() == "awake\n" and rig.net.warms == []


def test_recovery_skips_the_warm_after_a_crash_mid_spawn(rig):
    rig.net.resident = []
    lease = _crashed_lease(rig, None, _dead_pid())
    lease["mlx_spawning"] = True
    rig.lease.write_text(json.dumps(lease))
    run(rig.arb.tick())
    assert rig.power.read_text() == "awake\n" and rig.net.warms == []


def test_a_port_that_accepts_but_does_not_answer_is_taken(rig):
    real = rig.net.handler

    def handler(request):
        if request.url.host == "mlx.test":
            raise httpx.ReadTimeout("loading")          # bound before the load
        return real(request)
    rig.arb = rig.make(transport=httpx.MockTransport(handler))
    assert "MLX server" in run(rig.arb.acquire())
    assert rig.net.unloads == []


def test_a_server_that_will_not_exit_keeps_its_pid_and_gets_no_warm(rig):
    class Stubborn(FakeProc):
        def terminate(self):
            self.terminated = True

        def kill(self):
            self.killed = True

    def spawn(argv):
        proc = Stubborn(argv)
        rig.procs.append(proc)
        rig.net.mlx_up, rig.net.mlx_pid, rig.net.mlx_proc = True, proc.pid, proc
        return proc
    rig.arb = rig.make(spawn=spawn)
    assert run(rig.arb.acquire()) is None
    rig.arb.release()
    rig.clock.t += 600
    run(rig.arb.tick())
    assert rig.procs[0].killed
    assert rig.power.read_text() == "awake\n" and rig.net.warms == []


# ---------------------------------------------------------------------------
# Ollama mode sees an MLX-mode backend's lease and server, and never reads the
# real machine from pytest
# ---------------------------------------------------------------------------
def _ollama_mode(monkeypatch, tmp_path, port=None):
    sched = OllamaScheduler()
    monkeypatch.setattr(sched, "_jarvis_recently_active", lambda: False)
    monkeypatch.setattr(sched, "_in_quiet_hours", lambda: False)
    monkeypatch.setattr(sched, "MLX_LOCK_DIR", str(tmp_path / "lock.d"))
    monkeypatch.setattr(sched, "GPU_LEASE_PATH", str(tmp_path / "lease.json"))
    monkeypatch.setattr(sched, "MLX_ADDR", ("127.0.0.1", port or _closed_port()))

    async def none():
        return []
    monkeypatch.setattr(sched, "get_running_models", none)
    return sched


def _closed_port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_ollama_mode_sheds_while_a_gpu_lease_exists(monkeypatch, tmp_path):
    sched = _ollama_mode(monkeypatch, tmp_path)
    assert run(sched.should_yield()) is None
    (tmp_path / "lease.json").write_text("{}")
    assert run(sched.should_yield()) == _SHED_FOREIGN


def test_ollama_mode_sheds_while_something_listens_on_the_mlx_port(monkeypatch, tmp_path):
    import socket
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    try:
        sched = _ollama_mode(monkeypatch, tmp_path, port=srv.getsockname()[1])
        assert "MLX server" in run(sched.should_yield())
    finally:
        srv.close()


def test_ollama_mode_refuses_the_real_machine_under_pytest(monkeypatch):
    sched = OllamaScheduler()
    monkeypatch.setattr(sched, "_jarvis_recently_active", lambda: False)
    monkeypatch.setattr(sched, "_in_quiet_hours", lambda: False)
    with pytest.raises(RealPathRefused):
        sched._mlx_job_running()
    assert run(sched.should_yield()) == _SHED_UNKNOWN

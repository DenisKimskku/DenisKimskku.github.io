"""Priority-aware scheduling for a shared, single-GPU Mac Mini.

The CTF is the LOWEST-priority consumer of the local model. Two higher-priority
workloads share this machine:

  1. Jarvis (den-assistant) -- interactive voice assistant, runs the SAME
     qwen3:8b over the same Ollama daemon, and deliberately pins it with
     keep_alive "24h" because re-prefilling its ~4400-token tool prompt costs
     ~22s. A human is waiting on every one of its turns.
  2. The nightly writing pipeline (security feed 02:00, KB maintenance 03:30,
     KB refresh Sun 03:00). It calls Gemini, so it does not contend for VRAM,
     but it is CPU- and network-heavy.

Two rules follow, and this module exists to enforce them.

RULE 1 -- the CTF never changes anyone else's VRAM residency.
    keep_alive is global per model in Ollama: the last writer wins. The old code
    had judge.py sending "24h" and scheduler.py sending "5m" on every level
    page view, so the two fought over one global setting (59 model reloads in
    ollama.log). Worse, either value silently overrides whatever Jarvis set.
    effective_keep_alive() reads the current expiry and never shortens it, so
    the CTF can neither pin the model all day nor evict a warm Jarvis.

RULE 2 -- the CTF yields, and says so.
    should_yield() reports a concrete reason. Callers turn that into a 503 with
    Retry-After, never a silently dropped request. The previous code returned
    {"queued": true, "response": "processing shortly"} and then threw the
    request away.

RULE 3 -- in mlx mode (CTF_LLM_BACKEND=mlx) the CTF borrows the GPU, it never
    shares it. Gemma 4 E4B under MLX plus a resident qwen3:8b does not fit in
    16 GB (2026-11-25: Gemma + qwen3 broke Ollama for three days). GpuArbiter
    below puts Jarvis to sleep before the MLX server starts, and gives the
    machine back exactly as it found it -- unless Den changed it meanwhile, in
    which case Den wins and the CTF backs off.
"""

import asyncio
import contextlib
import glob
import json
import logging
import os
import re
import signal
import socket
import subprocess
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

from app.core.config import settings

_log = logging.getLogger("ctf.gpu")

# Lines Jarvis logs while nobody is talking to it. Until 2026-12-09 ANY write to
# den.log counted as "mid-conversation", and a quiet room writes one every minute
# or so (mic zeros, wake near-misses, non-owner wake words, keep-warm re-primes),
# so players got "the voice assistant has priority" 503s with nobody there: two
# of a real player's requests at 00:21 that night, 30 s after a keep-warm line.
# Anything NOT listed here still counts as activity, so an unknown line keeps
# Jarvis's priority.
_JARVIS_IDLE_NOISE = re.compile(
    r"mic has sent only zeros|mic stream |wake near-miss|wake word '[^']*' score"
    r"|not from the owner; ignoring|-> REJECT|agent warm: |keeping the model warm"
    r"|den\.heartbeat |using input device|opening mic stream|nightly MLX job"
)
_JARVIS_LOG_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")
_JARVIS_TAIL_BYTES = 16384

# Heartbeat phases (den/heartbeat.py PHASE_BUDGET_S) that mean a person is in a
# turn with Jarvis; idle, muted and asleep do not.
_JARVIS_BUSY_PHASES = frozenset({"gate", "listening", "stt", "thinking", "speaking"})
# A heartbeat older than this means Jarvis is not running: nothing to yield to.
_JARVIS_HEARTBEAT_STALE_S = 60.0
# Last heartbeat timestamp that showed a turn, per heartbeat path. The beat is
# rewritten every 10 s and only says what Jarvis is doing NOW, so "active in the
# last 45 s" needs the memory of the last busy beat this process saw.
_jarvis_last_busy: Dict[str, float] = {}


def _jarvis_heartbeat_age(path: str, now: float) -> float:
    try:
        with open(path, encoding="utf-8") as f:
            beat = json.load(f)
        ts = float(beat.get("ts") or 0.0)
    except (OSError, ValueError, TypeError, AttributeError):
        return float("inf")
    if now - ts > _JARVIS_HEARTBEAT_STALE_S:
        return float("inf")
    if beat.get("in_turn") or str(beat.get("phase") or "") in _JARVIS_BUSY_PHASES:
        _jarvis_last_busy[path] = max(_jarvis_last_busy.get(path, 0.0), ts)
    last = _jarvis_last_busy.get(path)
    return float("inf") if last is None else max(0.0, now - last)


def jarvis_activity_age(path: str, now: float) -> float:
    """Seconds since Jarvis last logged something other than idle noise.

    A ".json" path is Jarvis's heartbeat (the default, see config): seconds since
    the last beat that showed a turn. Anything else is a den.log-style text log.
    Never point this at ~/Documents in a launchd service: the read blocks.

    inf when the log is missing. Falls back to the file's mtime when the tail
    has no timestamped lines (or cannot be read), which is the old behaviour.
    If every line in the tail is noise, the oldest one bounds the answer from
    below: the last real activity is at least that old.
    """
    if path.endswith(".json"):
        return _jarvis_heartbeat_age(path, now)
    try:
        st = os.stat(path)
    except OSError:
        return float("inf")
    mtime_age = now - st.st_mtime
    try:
        with open(path, "rb") as f:
            f.seek(max(0, st.st_size - _JARVIS_TAIL_BYTES))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return mtime_age
    oldest = None
    for line in reversed(lines):
        m = _JARVIS_LOG_TS.match(line)
        if not m:
            continue
        try:
            ts = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            return mtime_age
        if not _JARVIS_IDLE_NOISE.search(line):
            return max(0.0, now - ts)
        oldest = ts
    if oldest is None:
        return mtime_age
    return max(0.0, now - oldest)


def news_lock_held(lock_dir: str) -> bool:
    """True while a live news job holds the MLX lock dir.

    A dir without a pid file counts as held: the job mkdirs first and writes
    the pid a moment later, and its own acquire treats it the same way.
    """
    if not os.path.isdir(lock_dir):
        return False
    try:
        with open(os.path.join(lock_dir, "pid")) as f:
            holder = int(f.read().strip())
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False
    try:
        os.kill(holder, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True

# Ollama keep_alive accepts Go duration strings. We only need to compare ours
# against a remaining-seconds figure, so parse the handful of forms we emit.
_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600}


def _duration_to_seconds(value: str) -> float:
    value = (value or "").strip()
    if not value:
        return 0.0
    try:
        if value[-1] in _UNIT_SECONDS:
            return float(value[:-1]) * _UNIT_SECONDS[value[-1]]
        return float(value)
    except ValueError:
        return 0.0


def _parse_expiry(expires_at: str) -> Optional[float]:
    """Seconds from now until Ollama unloads the model, or None if unknown."""
    if not expires_at:
        return None
    text = expires_at.strip()
    # Python 3.9's fromisoformat rejects 'Z' and sub-microsecond precision.
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    if "." in text:
        head, _, tail = text.partition(".")
        digits = "".join(c for c in tail if c.isdigit())[:6]
        offset = tail[len(digits):] if len(tail) > len(digits) else ""
        # Recover a trailing timezone offset that got caught in the fraction.
        for marker in ("+", "-"):
            if marker in tail:
                offset = tail[tail.index(marker):]
                break
        text = f"{head}.{digits or '0'}{offset}"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.timestamp() - time.time()
    return parsed.timestamp() - time.time()


class OllamaScheduler:
    def __init__(self) -> None:
        self._warm_task: Optional[asyncio.Task] = None
        self._last_warm = 0.0
        self.WARM_COOLDOWN = 120.0
        # /api/ps is on the hot path for every inference; cache it briefly.
        self._ps_cache: Tuple[float, List[Dict[str, Any]]] = (0.0, [])
        self._PS_TTL = 5.0
        self._arbiter: Optional["GpuArbiter"] = None

    @property
    def arbiter(self) -> "GpuArbiter":
        # Built on first use, not at import: conftest imports the app, and the
        # arbiter must never see the real paths from a test process.
        if self._arbiter is None:
            self._arbiter = GpuArbiter.from_settings()
        return self._arbiter

    # ------------------------------------------------------------------
    # Ollama introspection
    # ------------------------------------------------------------------
    async def get_running_models(self, max_age: Optional[float] = None) -> List[Dict[str, Any]]:
        ttl = self._PS_TTL if max_age is None else max_age
        cached_at, cached = self._ps_cache
        if time.monotonic() - cached_at < ttl:
            return cached
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                res = await client.get(f"{settings.OLLAMA_BASE_URL}/api/ps")
                if res.status_code == 200:
                    models = res.json().get("models", [])
                    self._ps_cache = (time.monotonic(), models)
                    return models
        except Exception:
            pass
        return cached

    async def _target_residency(self) -> Optional[float]:
        """Seconds of remaining residency for our target model, or None."""
        target = settings.TARGET_MODEL.lower()
        for model in await self.get_running_models():
            name = (model.get("name") or model.get("model") or "").lower()
            if name == target or name.startswith(target.split(":")[0] + ":"):
                return _parse_expiry(model.get("expires_at", ""))
        return None

    async def effective_keep_alive(self) -> str:
        """The keep_alive to send, honouring RULE 1.

        Never shortens an existing residency. If Jarvis has the model pinned for
        the next 24 hours, we echo roughly that back rather than knocking it down
        to our own 5 minutes and forcing a ~22s re-prefill on Jarvis's next turn.
        """
        ours = settings.CTF_KEEP_ALIVE
        remaining = await self._target_residency()
        if remaining is None:
            # Not loaded, or expiry unreadable: load on demand, short lease.
            return ours
        if remaining <= _duration_to_seconds(ours):
            # We are effectively the only user; our own short lease is fine.
            return ours
        # Somebody with a longer lease owns this model. Preserve their expiry.
        return f"{int(remaining) + 30}s"

    # ------------------------------------------------------------------
    # Priority
    # ------------------------------------------------------------------
    def _jarvis_running(self) -> bool:
        try:
            with os.popen(f"pgrep -f {settings.JARVIS_PROCESS_PATTERN!r} 2>/dev/null") as handle:
                return bool(handle.read().strip())
        except Exception:
            return False

    def _jarvis_recently_active(self) -> bool:
        """Jarvis logs every turn; a fresh line that is not idle noise means a
        human is mid-conversation with it right now."""
        age = jarvis_activity_age(settings.JARVIS_LOG_PATH, time.time())
        return age < settings.JARVIS_ACTIVE_WINDOW_S

    # The nightly feed and the knowledge-base job hold this directory while they
    # have Gemma loaded through MLX. On 2026-11-25 that model plus the resident
    # qwen3:8b ran the GPU out of memory and broke Ollama's runner for 3 days.
    # The KB job can run past QUIET_HOURS (to about 06:40), so check the lock
    # itself. A directory left by a dead job does not count.
    MLX_LOCK_DIR = "/tmp/mlx_model.lock.d"
    # An mlx-mode backend holds the GPU while its lease (or a recovery claim on
    # it) exists or its server answers -- e.g. the nohup copy, which reads .env
    # rather than the plist, coming up in the other mode beside an orphan.
    GPU_LEASE_PATH = settings.GPU_LEASE_PATH
    MLX_ADDR = ("127.0.0.1", settings.MLX_PORT)

    def _check_real_paths(self) -> None:
        """GpuArbiter's rule here too: pytest never reads Den's machine state,
        or a result depends on whether a news job happens to be running."""
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            return
        bad = [name for name, hit in (
            ("news_lock", _same_or_under(self.MLX_LOCK_DIR, _REAL_NEWS_LOCK)),
            ("lease", _same_or_under(self.GPU_LEASE_PATH, _REAL_DEN_DIR)),
            ("mlx_port", self.MLX_ADDR is not None
             and int(self.MLX_ADDR[1]) in (_REAL_MLX_PORT, settings.MLX_PORT)),
        ) if hit]
        if bad:
            raise RealPathRefused("scheduler refuses the real %s under pytest; inject tmp paths"
                                  % ", ".join(bad))

    def _mlx_job_running(self) -> bool:
        self._check_real_paths()
        return news_lock_held(self.MLX_LOCK_DIR)

    def _gpu_borrowed(self) -> Optional[str]:
        self._check_real_paths()
        if os.path.exists(self.GPU_LEASE_PATH) or \
                glob.glob(glob.escape(self.GPU_LEASE_PATH) + ".recovering.*"):
            return _SHED_FOREIGN
        if self.MLX_ADDR is not None and _port_open(*self.MLX_ADDR):
            return _shed_other("MLX server on %s:%d" % tuple(self.MLX_ADDR))
        return None

    def _in_quiet_hours(self) -> bool:
        start, end = settings.QUIET_HOURS
        hour = datetime.now().hour
        if start <= end:
            return start <= hour < end
        return hour >= start or hour < end

    async def should_yield(self) -> Optional[str]:
        """Return a human-readable reason to shed this request, or None.

        Ordered by how much a human is waiting on the other side.
        """
        if settings.LLM_BACKEND == "mlx":
            # Read-only: /health/priority polls this. Every side effect lives
            # in GpuArbiter.acquire(), which runs inside the inference slot.
            try:
                # Except the watchdog: its first tick is the crash recovery,
                # and main.py has no startup hook to run it sooner.
                self.arbiter.ensure_started()
                return await self.arbiter.precheck()
            except Exception as exc:  # incl. RealPathRefused: fail closed
                _log.warning(json.dumps({"evt": "gpu", "action": "precheck_failed",
                                         "error": repr(exc)[:200]}))
                return _SHED_UNKNOWN

        if self._jarvis_recently_active() and self._jarvis_running():
            return ("The voice assistant on this machine is mid-conversation and has "
                    "priority on the GPU. Retry in a few seconds.")

        if self._in_quiet_hours():
            return ("The nightly research pipeline is running (02:00-05:00 KST). "
                    "The CTF sheds load during that window.")

        try:
            if self._mlx_job_running():
                return ("A research job on this machine has the GPU right now. "
                        "Retry in a few minutes.")
            borrowed = self._gpu_borrowed()
        except RealPathRefused as exc:  # fail closed, as mlx mode does
            _log.warning(json.dumps({"evt": "gpu", "action": "precheck_failed",
                                     "error": repr(exc)[:200]}))
            return _SHED_UNKNOWN
        if borrowed:
            return borrowed

        # Any non-CTF model resident means another workload owns the accelerator.
        # NOTE: this cannot see Jarvis, which shares our exact model name -- that
        # is what the log/process checks above are for. The old implementation
        # matched JARVIS_KEYWORDS ("jarvis", "assistant", "code", "agent")
        # against Ollama model names, which never matched anything real.
        target = settings.TARGET_MODEL.lower()
        judge = settings.JUDGE_MODEL.lower()
        for model in await self.get_running_models():
            name = (model.get("name") or model.get("model") or "").lower()
            if name and name not in (target, judge):
                return (f"Another local workload ({name}) currently holds the GPU. "
                        "Retry shortly.")
        return None

    # ------------------------------------------------------------------
    # Warmup
    # ------------------------------------------------------------------
    def schedule_warmup(self) -> None:
        """Fire-and-forget model warmup. Never raises, never blocks.

        Deduped and reference-retained: the old code called
        asyncio.create_task() on every GET /level/{id} without keeping a
        reference (so CPython could collect it mid-flight) and without any
        cooldown, so clicking through 20 levels fired 20 warmups.
        """
        if settings.LLM_BACKEND == "mlx":
            # Never warm on a page view in mlx mode: an Ollama warmup would load
            # qwen3:8b behind the arbiter's back, and an MLX warmup would put
            # Jarvis to sleep for someone who is only reading a briefing. Just
            # make sure the watchdog (and its crash recovery) is running.
            try:
                self.arbiter.ensure_started()
            except Exception as exc:
                _log.warning(json.dumps({"evt": "gpu", "action": "start_failed",
                                         "error": repr(exc)[:200]}))
            return
        now = time.monotonic()
        if now - self._last_warm < self.WARM_COOLDOWN:
            return
        if self._warm_task is not None and not self._warm_task.done():
            return
        self._last_warm = now
        self._warm_task = asyncio.create_task(self._warmup())
        # Retrieve the exception so a failed warmup is not an unhandled task.
        self._warm_task.add_done_callback(
            lambda t: t.cancelled() or t.exception()
        )

    async def _warmup(self) -> None:
        # Never warm on behalf of the CTF while a higher-priority workload is
        # active -- a warmup is by definition speculative, so it is the first
        # thing that should give way.
        if await self.should_yield():
            return
        payload = {
            "model": settings.TARGET_MODEL,
            "prompt": "",
            "think": False,
            "keep_alive": await self.effective_keep_alive(),
            "options": {"num_predict": 1, "num_ctx": settings.CONTEXT_WINDOW},
        }
        with contextlib.suppress(Exception):
            # A cold load of an 8B model takes 4-11s; the old 5.0s timeout
            # aborted exactly the case warmup exists for.
            async with httpx.AsyncClient(timeout=30.0) as client:
                await client.post(f"{settings.OLLAMA_BASE_URL}/api/generate", json=payload)


# ---------------------------------------------------------------------------
# GPU arbiter (mlx mode)
# ---------------------------------------------------------------------------
# Shed reasons. The first two are the ollama-mode strings verbatim: the SPA
# shows a 503's detail as-is and players have seen these.
_SHED_VOICE = ("The voice assistant on this machine is mid-conversation and has "
               "priority on the GPU. Retry in a few seconds.")
_SHED_NEWS = "A research job on this machine has the GPU right now. Retry in a few minutes."
_SHED_UNKNOWN = "Could not confirm the GPU is free. Retry shortly."
_SHED_FOREIGN = "Another CTF process holds the GPU lease. Retry shortly."
_SHED_START = "The local model failed to start. Retry shortly."
_SHED_EVICT = "The voice assistant's model did not unload in time. Retry shortly."


def _shed_quiet(window: str) -> str:
    return ("The nightly research pipeline is running (%s KST). "
            "The CTF sheds load during that window." % window)


def _shed_other(name: str) -> str:
    return f"Another local workload ({name}) currently holds the GPU. Retry shortly."


class RealPathRefused(RuntimeError):
    """A test process tried to act on Den's real machine state."""


class Unreadable(RuntimeError):
    """A state file exists but could not be read (EMFILE, EIO, EACCES, a torn
    write). Unknown is never "Den changed it": nothing is restored, deleted or
    overwritten on its strength."""


# Literal, not settings: conftest rewrites settings, and these are what must
# never be touched from pytest whatever the env says.
_REAL_DEN_DIR = os.path.expanduser("~/.den")
_REAL_NEWS_LOCK = "/tmp/mlx_model.lock.d"
_REAL_OLLAMA_PORT = 11434
_REAL_MLX_PORT = 11500
_REAL_SPAWN_ROOTS = tuple(os.path.expanduser(p) for p in (
    "~/.venvs/ctf-mlx", "~/srv/models", "~/.cache/huggingface")) + ("/Volumes/",)


def _same_or_under(path: str, root: str) -> bool:
    """Either spelling counts: a venv's bin/python is a symlink out of the venv
    (to the uv interpreter), so the resolved path alone missed the real
    ~/.venvs/ctf-mlx spawn argv once that venv existed (2026-12-09)."""
    for p, r in ((os.path.abspath(path), os.path.abspath(root)),
                 (os.path.realpath(path), os.path.realpath(root))):
        if p == r or p.startswith(r.rstrip(os.sep) + os.sep):
            return True
    return False


def real_path_violations(power_state_path: str, lease_path: str, news_lock_dir: str,
                         ollama_url: str, spawn_argv: List[str]) -> List[str]:
    """Which of these point at the live machine. Empty means safe to act on."""
    bad = []
    if _same_or_under(power_state_path, _REAL_DEN_DIR):
        bad.append("power_state")
    if _same_or_under(lease_path, _REAL_DEN_DIR):
        bad.append("lease")
    if _same_or_under(news_lock_dir, _REAL_NEWS_LOCK):
        bad.append("news_lock")
    url = urlparse(ollama_url)
    if url.hostname in ("localhost", "127.0.0.1", "::1", "0.0.0.0") and \
            (url.port or 80) == _REAL_OLLAMA_PORT:
        bad.append("ollama_url")
    for arg in spawn_argv or []:
        if any(_same_or_under(arg, root) for root in _REAL_SPAWN_ROOTS):
            bad.append("mlx_spawn")
            break
    return bad


def _parse_window(text: str) -> Tuple[int, int]:
    start, _, end = (text or "").partition("-")

    def minutes(hhmm: str) -> int:
        h, _, m = hhmm.strip().partition(":")
        return int(h) * 60 + int(m or 0)
    return minutes(start), minutes(end)


def _proc_cmdline(pid: int) -> str:
    try:
        # -ww: Linux procps cuts piped output at 80 columns (CI); macOS does not.
        return subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(int(pid))],
                              capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return ""


def _port_open(host: str, port: int, timeout: float = 0.2) -> bool:
    """Something listens on host:port. Only a refused connection means free:
    the MLX server binds before it loads, and accepts while it cannot answer."""
    try:
        socket.create_connection((host, int(port)), timeout=timeout).close()
        return True
    except ConnectionRefusedError:
        return False
    except OSError:
        return True


def _reap(pid: int) -> None:
    # A killed child stays a zombie, and os.kill(zombie, 0) still succeeds.
    # Not our child (the usual case: a dead backend's server) is a no-op.
    with contextlib.suppress(ChildProcessError, OSError):
        os.waitpid(int(pid), os.WNOHANG)


def _pid_alive(pid: Any) -> bool:
    try:
        os.kill(int(pid), 0)
    except (ProcessLookupError, ValueError, TypeError):
        return False
    except PermissionError:
        return True
    return True


def _default_spawn(argv: List[str], log_path: Optional[str] = None) -> subprocess.Popen:
    # A minimal env: the model server has no business seeing the HMAC keys.
    # Same process group as the backend (no start_new_session) so launchd's
    # job teardown takes the child down with it.
    env = {k: v for k, v in os.environ.items()
           if k in ("PATH", "HOME", "USER", "LANG", "TMPDIR") or k.startswith("CTF_MLX_")}
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUNBUFFERED="1")
    out = subprocess.DEVNULL
    if log_path:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        out = open(log_path, "ab")
    try:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out,
                                stderr=subprocess.STDOUT, env=env, close_fds=True)
    finally:
        if out is not subprocess.DEVNULL:
            out.close()


class GpuArbiter:
    """Borrow the GPU from Jarvis for the MLX server, and give it back.

    The lease file is the whole contract with crash recovery (here on startup,
    and scripts/maintenance.py when the heartbeat goes stale). It is written
    BEFORE power_state, with the exact content and mtime we are about to put
    there, so recovery can always tell "still what the CTF wrote" (restore it)
    from "Den changed it" (leave it alone).
    """

    def __init__(self, *, power_state_path: str, lease_path: str, news_lock_dir: str,
                 jarvis_log_path: str, ollama_url: str, mlx_url: str, spawn_argv: List[str],
                 jarvis_model: str = "qwen3:8b", jarvis_num_ctx: int = 16384,
                 jarvis_keep_alive: str = "24h", quiet_window: str = "01:25-05:00",
                 idle_timeout_s: float = 600.0, active_window_s: float = 45.0,
                 lease_stale_s: float = 180.0, start_timeout_s: float = 60.0,
                 unload_timeout_s: float = 20.0, tick_s: float = 2.0,
                 fail_cooldown_s: float = 300.0,
                 spawn: Optional[Callable[[List[str]], Any]] = None,
                 transport: Optional[httpx.AsyncBaseTransport] = None,
                 clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], Any] = asyncio.sleep,
                 cmdline: Callable[[int], str] = _proc_cmdline,
                 ticker: bool = True) -> None:
        self.power_state_path = power_state_path
        self.lease_path = lease_path
        self.news_lock_dir = news_lock_dir
        self.jarvis_log_path = jarvis_log_path
        self.ollama_url = ollama_url.rstrip("/")
        self.mlx_url = mlx_url.rstrip("/")
        self.spawn_argv = list(spawn_argv)
        self.jarvis_model = jarvis_model
        self.jarvis_num_ctx = jarvis_num_ctx
        self.jarvis_keep_alive = jarvis_keep_alive
        self.quiet_window = quiet_window
        self._quiet = _parse_window(quiet_window)
        self.idle_timeout_s = idle_timeout_s
        self.active_window_s = active_window_s
        self.lease_stale_s = lease_stale_s
        self.start_timeout_s = start_timeout_s
        self.unload_timeout_s = unload_timeout_s
        self.tick_s = tick_s
        self.fail_cooldown_s = fail_cooldown_s
        self._spawn = spawn or _default_spawn
        self._transport = transport
        self._clock = clock
        self._sleep = sleep
        self._cmdline = cmdline
        self._ticker = ticker

        self._lock = asyncio.Lock()
        self._task: Optional[asyncio.Task] = None
        self._proc: Any = None
        self._lease: Optional[Dict[str, Any]] = None
        self._in_flight = 0
        self._last_activity = 0.0
        # When we saw Den change power_state; shed until Jarvis has been idle.
        self._woken_at: Optional[float] = None
        # Last failed take/start (a missing model, a qwen3 that won't unload).
        self._failed_at: Optional[float] = None

    @classmethod
    def from_settings(cls) -> "GpuArbiter":
        s = settings
        return cls(
            power_state_path=s.POWER_STATE_PATH, lease_path=s.GPU_LEASE_PATH,
            news_lock_dir=s.NEWS_LOCK_DIR, jarvis_log_path=s.JARVIS_LOG_PATH,
            ollama_url=s.OLLAMA_BASE_URL, mlx_url=s.MLX_URL, spawn_argv=s.MLX_SPAWN_ARGV,
            jarvis_model=s.JARVIS_MODEL, jarvis_num_ctx=s.JARVIS_NUM_CTX,
            jarvis_keep_alive=s.JARVIS_KEEP_ALIVE, quiet_window=s.GPU_QUIET_WINDOW,
            idle_timeout_s=s.MLX_IDLE_TIMEOUT_S, active_window_s=s.JARVIS_ACTIVE_WINDOW_S,
            lease_stale_s=s.GPU_LEASE_STALE_S, start_timeout_s=s.MLX_START_TIMEOUT_S,
            tick_s=s.GPU_TICK_S,
            spawn=lambda argv: _default_spawn(argv, s.MLX_LOG_PATH),
        )

    # ------------------------------------------------------------------
    # Guards and small readers
    # ------------------------------------------------------------------
    def _check_real_paths(self) -> None:
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            return
        bad = real_path_violations(self.power_state_path, self.lease_path,
                                   self.news_lock_dir, self.ollama_url, self.spawn_argv)
        if bad:
            raise RealPathRefused("GPU arbiter refuses the real %s under pytest; inject tmp paths"
                                  % ", ".join(bad))

    def _event(self, action: str, **fields: Any) -> None:
        _log.info(json.dumps({"ts": round(time.time(), 3), "evt": "gpu", "action": action,
                              **fields}))

    def _in_quiet(self, now: float) -> bool:
        lt = time.localtime(now)
        minute = lt.tm_hour * 60 + lt.tm_min
        start, end = self._quiet
        if start <= end:
            return start <= minute < end
        return minute >= start or minute < end

    def _news_lock_held(self) -> bool:
        return news_lock_held(self.news_lock_dir)

    def _read_power_state(self) -> Tuple[Optional[str], Optional[int]]:
        """(content, mtime_ns); (None, None) when absent, which den/power.py
        reads as awake. Any other failure raises Unreadable: an EMFILE is not
        Den waking Jarvis, and treating it as one dropped the lease unrestored."""
        try:
            with open(self.power_state_path, encoding="utf-8", errors="replace") as f:
                content = f.read()
            return content, os.stat(self.power_state_path).st_mtime_ns
        except FileNotFoundError:
            return None, None
        except OSError as exc:
            raise Unreadable("power_state: %r" % exc) from exc

    @staticmethod
    def _asleep(content: Optional[str]) -> bool:
        # den/power.py: anything but "asleep" (missing, garbage) means awake.
        return (content or "").strip().lower() == "asleep"

    def _changed(self, lease: Dict[str, Any]) -> Optional[bool]:
        """Did power_state move since we wrote it? None = cannot tell."""
        try:
            now = self._read_power_state()
        except Unreadable as exc:
            self._event("state_unreadable", error=str(exc)[:200])
            return None
        return now != (lease.get("written_content"), lease.get("written_mtime"))

    def _moved(self, content: Optional[str], mtime: Optional[int]) -> bool:
        try:
            return self._read_power_state() != (content, mtime)
        except Unreadable:
            return True

    def _write_power_state(self, state: str) -> None:
        tmp = self.power_state_path + ".ctf-tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(state + "\n")
        os.replace(tmp, self.power_state_path)

    def _jarvis_log_age(self, now: float) -> float:
        return jarvis_activity_age(self.jarvis_log_path, now)

    @staticmethod
    def _load(path: str) -> Optional[Dict[str, Any]]:
        """A lease file: None when absent, Unreadable when present but unusable.
        Never "no lease" for a file we failed to read: that is how a CTF-written
        "asleep" got recorded as Den's own and never restored."""
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise Unreadable("%s: %r" % (os.path.basename(path), exc)) from exc
        if not isinstance(data, dict):
            raise Unreadable("%s: not an object" % os.path.basename(path))
        return data

    def _read_lease(self) -> Optional[Dict[str, Any]]:
        return self._load(self.lease_path)

    def _write_lease(self, lease: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(self.lease_path) or ".", exist_ok=True)
        tmp = self.lease_path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(lease, f)
        os.replace(tmp, self.lease_path)

    def _delete_lease(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            os.remove(self.lease_path)

    def _drop_own_lease(self, lease: Dict[str, Any]) -> None:
        with contextlib.suppress(Unreadable):
            if self._read_lease() == lease:
                self._delete_lease()

    # Recovery claims: a crashed lease is RENAMED to <lease>.recovering.<pid>
    # before anyone acts on it. Exactly one recoverer -- this backend or
    # scripts/maintenance.py -- wins the rename and deletes only its own file,
    # so a lease written meanwhile by a fresh taker is never removed.
    def _claims(self) -> List[Tuple[str, int]]:
        out = []
        for path in glob.glob(glob.escape(self.lease_path) + ".recovering.*"):
            pid = path.rsplit(".", 1)[-1]
            if pid.isdigit():
                out.append((path, int(pid)))
        return sorted(out)

    def _live_claim(self) -> bool:
        """Another process is mid-recovery (restoring, warming): hands off."""
        return any(pid != os.getpid() and _pid_alive(pid) for _path, pid in self._claims())

    def _unclaim(self, claim: str) -> None:
        """Put a claimed lease back for the next attempt, never over a newer one."""
        try:
            os.link(claim, self.lease_path)
        except FileExistsError:
            self._event("unclaim_skipped", reason="newer_lease")
            return
        except FileNotFoundError:
            return
        with contextlib.suppress(FileNotFoundError):
            os.remove(claim)

    def _claim_orphan(self) -> Optional[Tuple[str, Dict[str, Any]]]:
        """(claim_path, lease) for a lease no live process keeps, or None.
        Raises Unreadable for a lease file we cannot read."""
        mine = "%s.recovering.%d" % (self.lease_path, os.getpid())
        # A recoverer that died mid-way left its claim: that is an orphan too.
        for path, pid in self._claims():
            if pid != os.getpid() and not _pid_alive(pid):
                with contextlib.suppress(FileNotFoundError):
                    os.rename(path, mine)
                    return self._claimed(mine, None)
        disk = self._read_lease()
        if not disk or self._foreign_live(disk, self._clock()) or self._live_claim():
            return None
        try:
            os.rename(self.lease_path, mine)
        except FileNotFoundError:
            return None                        # another recoverer won
        return self._claimed(mine, disk)

    def _claimed(self, claim: str, judged: Optional[Dict[str, Any]]):
        try:
            lease = self._load(claim)
        except Unreadable:
            lease = None
        # Not the lease judged orphaned a moment ago (refreshed or replaced in
        # between): put it back untouched.
        if lease is None or (judged is not None and any(
                lease.get(k) != judged.get(k) for k in ("owner_pid", "since", "heartbeat"))):
            self._unclaim(claim)
            return None
        return claim, lease

    def _is_own(self, disk: Optional[Dict[str, Any]]) -> bool:
        lease = self._lease or {}
        return bool(disk) and disk.get("owner_pid") == lease.get("owner_pid") \
            and disk.get("since") == lease.get("since")

    def _foreign_live(self, disk: Dict[str, Any], now: float) -> bool:
        """Another backend process (the nohup-beside-launchd case) holds it."""
        owner = disk.get("owner_pid")
        fresh = now - float(disk.get("heartbeat") or 0) < self.lease_stale_s
        return owner != os.getpid() and _pid_alive(owner) and fresh

    def _client(self, timeout: float) -> httpx.AsyncClient:
        # Pass transport only when injected, so conftest's fake still catches
        # anything a test forgot to route.
        kw: Dict[str, Any] = {"timeout": timeout}
        if self._transport is not None:
            kw["transport"] = self._transport
        return httpx.AsyncClient(**kw)

    async def _resident(self, timeout: float = 3.0) -> Optional[List[str]]:
        """Model names Ollama has loaded, uncached; None if Ollama did not answer."""
        try:
            async with self._client(timeout) as client:
                res = await client.get(f"{self.ollama_url}/api/ps")
            if res.status_code != 200:
                return None
            return [(m.get("name") or m.get("model") or "") for m in res.json().get("models", [])]
        except Exception:
            return None

    async def _mlx_healthy(self, timeout: float = 5.0) -> bool:
        # Generous by default: a reply the backend already gave up on may still
        # be decoding, and /health shares the process with it.
        try:
            async with self._client(timeout) as client:
                res = await client.get(f"{self.mlx_url}/health")
            # The pid must be the one we spawned: an orphan still on the port
            # would otherwise pass for it, and get no lease and no idle-out.
            return res.status_code == 200 and \
                res.json().get("pid") == getattr(self._proc, "pid", None)
        except Exception:
            return False

    async def _mlx_port_taken(self) -> bool:
        """Something answers on the MLX port -- or accepts and hangs, as the
        server does while it loads (it binds first). Only a refused connection
        means free."""
        try:
            async with self._client(1.0) as client:
                await client.get(f"{self.mlx_url}/health")
            return True
        except httpx.ConnectError:
            return False
        except Exception:
            return True

    async def _model_beside_gemma(self) -> Optional[List[str]]:
        """What Ollama has loaded while our server runs; stops the server first
        if anything. Anything that loads qwen3 without touching power_state (a
        Jarvis turn already past its is_asleep() check, benchmark_models.py,
        maintenance's warm) otherwise sat beside Gemma until the idle-out:
        the 2026-11-25 OOM."""
        if self._proc is None or self._proc.poll() is not None:
            return None
        resident = await self._resident(timeout=1.0)
        if not resident:   # [] is the goal; None (Ollama silent) cannot be loading one
            return None
        await self._stop_mlx()
        self._event("mlx_stopped", reason="model_resident", models=resident[:3])
        return resident

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    async def precheck(self) -> Optional[str]:
        """Why the CTF must not take the GPU right now, or None. Read-only."""
        self._check_real_paths()
        now = self._clock()
        if self._in_quiet(now):
            return _shed_quiet(self.quiet_window)
        if self._news_lock_held():
            return _SHED_NEWS
        try:
            if self._lease is None:
                disk = self._read_lease()
                if (disk and self._foreign_live(disk, now)) or self._live_claim():
                    return _SHED_FOREIGN
            else:
                changed = self._changed(self._lease)
                if changed is None:
                    return _SHED_UNKNOWN
                if changed:
                    # Den just woke (or re-slept) Jarvis; the ticker is standing down.
                    return _SHED_VOICE
            content, _ = self._read_power_state()
        except Unreadable:
            return _SHED_UNKNOWN
        log_age = self._jarvis_log_age(now)
        if not self._asleep(content) and log_age < self.active_window_s:
            return _SHED_VOICE
        if self._woken_at is not None and \
                now - max(self._woken_at, now - log_age) < self.active_window_s:
            return _SHED_VOICE
        if self._lease is None and self._failed_at is not None and \
                now - self._failed_at < self.fail_cooldown_s:
            # Each retry would unload Jarvis's 5.8 GB and warm it straight back.
            return _SHED_START
        if self._lease is None:
            resident = await self._resident()
            if resident is None:
                return _SHED_UNKNOWN
            for name in resident:
                if name != self.jarvis_model:
                    return _shed_other(name)
            if self._asleep(content) and self.jarvis_model in resident:
                # Jarvis sleeping with its model loaded is not ours to evict.
                return _shed_other(self.jarvis_model)
            if self._proc is None and await self._mlx_port_taken():
                # A server we did not spawn (a manual shadow run left on the
                # port?). Taking would bounce Jarvis's model for a start that
                # cannot bind.
                return _shed_other("MLX server on %s" % urlparse(self.mlx_url).netloc)
        return None

    async def acquire(self) -> Optional[str]:
        """Make the MLX server ready for one inference. None = go ahead.

        Call release() afterwards, always.
        """
        self._check_real_paths()
        self.ensure_started()
        async with self._lock:
            try:
                disk = self._read_lease()
            except Unreadable as exc:
                self._event("state_unreadable", error=str(exc)[:200])
                return _SHED_UNKNOWN
            if self._lease is not None and not self._is_own(disk):
                await self._stand_down("lease_lost")
            if self._lease is None:
                await self._recover_orphan()
            reason = await self.precheck()
            if reason:
                if self._proc is not None and (reason == _SHED_NEWS or self._in_quiet(self._clock())):
                    # Don't leave Gemma resident for the next tick: the news
                    # job is loading its own right now.
                    await self._stop_mlx()
                    self._event("mlx_stopped", reason="news_lock_or_quiet")
                return reason
            if self._lease is None:
                reason = await self._take()
                if reason:
                    return reason
            shared = await self._model_beside_gemma()
            if shared:
                # Never reuse a server beside a resident model, and never warm
                # one that is already there.
                await self._give_back(self._lease, warm=False)
                self._woken_at = self._clock()
                return _shed_other(shared[0])
            if not (self._proc is not None and self._proc.poll() is None
                    and await self._mlx_healthy()):
                reason = await self._start_mlx()
                if reason:
                    self._event("start_failed", reason=reason)
                    gone = await self._stop_mlx()
                    await self._give_back(self._lease, warm=gone)
                    if reason == _SHED_START:
                        self._failed_at = self._clock()
                    return reason
            self._in_flight += 1
            self._last_activity = self._clock()
            return None

    def release(self) -> None:
        self._in_flight = max(0, self._in_flight - 1)
        self._last_activity = self._clock()

    def ensure_started(self) -> None:
        """Start the 2 s watchdog. Lazy: there is no startup hook to put it in."""
        if not self._ticker:
            return
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())
            self._task.add_done_callback(lambda t: t.cancelled() or t.exception())

    async def _run(self) -> None:
        while True:
            try:
                await self.tick()
            except RealPathRefused as exc:
                self._event("ticker_refused", error=str(exc))
                return
            except Exception as exc:  # the watchdog must outlive any one bad tick
                self._event("tick_error", error=repr(exc)[:200])
            await self._sleep(self.tick_s)

    async def tick(self) -> None:
        self._check_real_paths()
        if self._lock.locked():
            # acquire() is mid-transition and runs the same checks in its own
            # wait loop. Only a news job is urgent enough to act on from here.
            if self._news_lock_held() and self._proc is not None and self._proc.poll() is None:
                self._proc.kill()
                self._event("mlx_killed", reason="news_lock")
            return
        async with self._lock:
            await self._tick_locked()

    async def _tick_locked(self) -> None:
        now = self._clock()
        lease = self._lease
        if lease is None:
            await self._recover_orphan()
            if self._woken_at is not None and \
                    now - max(self._woken_at, now - self._jarvis_log_age(now)) >= self.active_window_s:
                self._woken_at = None
            return
        # Stops first: they need no state file, so nothing unreadable can keep
        # Gemma up beside a news job or a model loaded behind our back.
        if self._proc is not None and (self._news_lock_held() or self._in_quiet(now)):
            await self._stop_mlx()
            self._event("mlx_stopped", reason="news_lock_or_quiet")
        shared = await self._model_beside_gemma()
        try:
            own = self._is_own(self._read_lease())
        except Unreadable as exc:
            # Unknown: keep everything, write nothing, look again in 2 s.
            self._event("state_unreadable", error=str(exc)[:200])
            return
        if not own:
            # maintenance.py recovered it while this process was stalled.
            await self._stand_down("lease_lost")
            return
        if shared:
            await self._give_back(lease, warm=False)
            # Backoff: an immediate retake would unload the model that just
            # appeared, on every request.
            self._woken_at = now
            return
        changed = self._changed(lease)
        if changed:
            # Den woke Jarvis (voice or Home switch). He wins: MLX off now, and
            # power_state is his, so the lease goes WITHOUT a restore.
            await self._stand_down("power_state_changed")
            self._delete_lease()
            self._woken_at = now
            return
        if changed is not None and self._in_flight == 0 and \
                now - self._last_activity >= self.idle_timeout_s:
            gone = await self._stop_mlx()
            await self._give_back(lease, warm=gone)
            return
        # Heartbeat even while power_state is unreadable: this owner is alive,
        # and a stale heartbeat would hand the lease to maintenance.py.
        lease["heartbeat"] = now
        self._write_lease(lease)

    # ------------------------------------------------------------------
    # Transitions (all under self._lock)
    # ------------------------------------------------------------------
    async def _take(self) -> Optional[str]:
        # /api/ps FIRST, then power_state: a Home switch or a voice wake that
        # lands during the await is then what we record, not what we overwrite.
        resident = await self._resident()
        if resident is None:
            return _SHED_UNKNOWN
        now = self._clock()
        try:
            content, mtime = self._read_power_state()
            if self._read_lease() is not None or self._live_claim():
                return _SHED_FOREIGN           # another taker or recoverer, mid-await
        except Unreadable as exc:
            self._event("take_refused", error=str(exc)[:200])
            return _SHED_UNKNOWN
        loaded = self.jarvis_model in resident
        lease: Dict[str, Any] = {
            "v": 1, "owner_pid": os.getpid(), "since": now, "heartbeat": now,
            "mlx_pid": None, "mlx_argv": self.spawn_argv,
            # Recorded so maintenance.py restores with the same values without
            # needing the backend's env.
            "power_state_path": self.power_state_path, "news_lock_dir": self.news_lock_dir,
            "ollama_url": self.ollama_url, "quiet_window": self.quiet_window,
            "mlx_url": self.mlx_url,
            "jarvis_model": self.jarvis_model, "jarvis_num_ctx": self.jarvis_num_ctx,
            "jarvis_keep_alive": self.jarvis_keep_alive,
        }
        if self._asleep(content):
            # Den put Jarvis to sleep himself. Still leased, so a crash can find
            # and kill an orphaned MLX server; written_* is what we observed.
            lease.update(slept_by_ctf=False, prior_state="asleep", prior_model_loaded=False,
                         written_content=content, written_mtime=mtime)
            self._write_lease(lease)
            self._lease = lease
            self._last_activity = self._clock()
            self._event("take", slept_by_ctf=False)
            return None

        # Lease FIRST, carrying the exact mtime the new power_state will have:
        # write the content to a temp file, stat it, record it, then rename
        # (a rename keeps the mtime). A crash between the two leaves a lease
        # that does not match power_state, and recovery then touches nothing.
        tmp = self.power_state_path + ".ctf-tmp"
        try:
            os.makedirs(os.path.dirname(self.power_state_path) or ".", exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                f.write("asleep\n")
            lease.update(slept_by_ctf=True, prior_state="awake", prior_model_loaded=loaded,
                         written_content="asleep\n", written_mtime=os.stat(tmp).st_mtime_ns)
            self._write_lease(lease)
            # Last look, as close to the rename as it gets: whatever Den did
            # since the read is his, and recording it as ours would undo it at
            # the give-back.
            if self._moved(content, mtime) or \
                    self._jarvis_log_age(self._clock()) < self.active_window_s:
                os.remove(tmp)
                self._drop_own_lease(lease)
                self._woken_at = self._clock()
                self._event("take_aborted", reason="den_acted")
                return _SHED_VOICE
            os.replace(tmp, self.power_state_path)
        except OSError as exc:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            self._event("take_failed", error=repr(exc)[:200])
            self._drop_own_lease(lease)
            return _SHED_UNKNOWN
        self._lease = lease
        # Counts as activity: a request cancelled mid-start must not be idled
        # out on the very next tick.
        self._last_activity = self._clock()
        self._event("take", slept_by_ctf=True, prior_model_loaded=loaded)

        if loaded:
            # Same request as Jarvis's own sleep (den/power.py _unload_model).
            # Its status is not trusted; /api/ps is the signal.
            with contextlib.suppress(Exception):
                async with self._client(10.0) as client:
                    await client.post(f"{self.ollama_url}/api/chat", json={
                        "model": self.jarvis_model, "messages": [], "keep_alive": 0})
            deadline = self._clock() + self.unload_timeout_s
            while True:
                if self._changed(lease) is True:
                    # "Hey Den" mid-unload: Jarvis is reloading its own model,
                    # so waiting out the deadline would only delay Den.
                    await self._give_back(lease)
                    return _SHED_VOICE
                resident = await self._resident()
                if resident is not None and self.jarvis_model not in resident:
                    break
                if self._clock() >= deadline:
                    self._event("evict_timeout")
                    await self._give_back(lease)
                    self._failed_at = self._clock()
                    return _SHED_EVICT
                await self._sleep(0.5)
        return None

    async def _start_mlx(self) -> Optional[str]:
        if self._proc is not None:
            # Alive but not answering /health: stop it first. Spawning over it
            # would orphan a loaded Gemma -- two of them is a Metal OOM.
            await self._stop_mlx()
        resident = await self._resident()
        if resident is None:
            return _SHED_UNKNOWN
        if resident:
            # Nothing may be resident when Gemma loads; that is the 11-25 OOM.
            return _shed_other(resident[0])
        # Marked BEFORE the spawn: a crash between the spawn and the pid write
        # must still read as "a Gemma may be loading" to recovery, not "none".
        self._lease["mlx_spawning"] = True
        self._write_lease(self._lease)
        try:
            self._proc = self._spawn(self.spawn_argv)
        finally:
            self._lease.pop("mlx_spawning", None)
            if self._proc is not None:
                self._lease["mlx_pid"] = self._proc.pid
            self._write_lease(self._lease)
        self._event("mlx_spawned", pid=self._proc.pid)
        deadline = self._clock() + self.start_timeout_s
        while True:
            # News first: the server exits by itself when a job takes the lock,
            # and that is a yield, not a failed start to back off from.
            if self._news_lock_held():
                return _SHED_NEWS
            if self._proc.poll() is not None:
                return _SHED_START
            if self._in_quiet(self._clock()):
                return _shed_quiet(self.quiet_window)
            if self._changed(self._lease) is True:
                return _SHED_VOICE
            # Short: the server listens from before its load, so a probe now
            # sits in the backlog for the whole timeout, and this loop is what
            # notices "Hey Den" while Gemma loads.
            if await self._mlx_healthy(timeout=1.0):
                return None
            if self._clock() >= deadline:
                return _SHED_START
            await self._sleep(0.5)

    async def _stop_mlx(self) -> bool:
        """Stop the server. True once it is confirmed gone: only then may a
        give-back warm qwen3 beside where it was."""
        proc, self._proc = self._proc, None
        pid = (self._lease or {}).get("mlx_pid")
        gone = True
        if proc is not None:
            if proc.poll() is None:
                proc.terminate()
                for _ in range(20):
                    if proc.poll() is not None:
                        break
                    await self._sleep(0.1)
                if proc.poll() is None:
                    proc.kill()
            with contextlib.suppress(Exception):
                await asyncio.to_thread(proc.wait, 5)
            gone = proc.poll() is not None
        elif pid:
            gone = await self._kill_pid(pid)
        # The pid stays recorded until the server is gone, so a later stop (or
        # a crash recovery) can still find it.
        if gone and self._lease is not None and self._lease.get("mlx_pid"):
            self._lease["mlx_pid"] = None
            with contextlib.suppress(Unreadable):
                if self._is_own(self._read_lease()):
                    self._write_lease(self._lease)
        return gone

    async def _kill_pid(self, pid: int) -> bool:
        """Kill a server this process did not spawn -- only if it is ours.
        True once it is confirmed gone; False when it may still be running."""
        _reap(pid)
        if not _pid_alive(pid):
            return True
        cmd = self._cmdline(pid)
        if not cmd:
            # ps failed (fork EAGAIN under memory pressure?): whose pid this is
            # is unknown, so it is neither killed nor assumed gone.
            return not _pid_alive(pid)
        if "mlx_server.py" not in cmd:
            return True                        # reused pid: our server is gone
        for sig in (signal.SIGTERM, signal.SIGKILL):
            with contextlib.suppress(OSError):
                os.kill(pid, sig)
            for _ in range(20):
                _reap(pid)
                if not _pid_alive(pid):
                    self._event("mlx_killed", pid=pid)
                    return True
                await self._sleep(0.1)
        return False

    async def _stand_down(self, why: str) -> None:
        """Stop MLX and forget the lease; power_state is not ours to touch."""
        await self._stop_mlx()
        self._lease = None
        self._event("stand_down", reason=why)

    async def _give_back(self, lease: Optional[Dict[str, Any]], claim: Optional[str] = None,
                         warm: bool = True) -> None:
        """Restore Jarvis iff power_state is still exactly what we wrote, then
        drop the lease -- or, for a recovered orphan, our claim on it.

        warm=False when a Gemma may still be resident, or a model already is:
        Jarvis is awake either way and loads on Den's next turn.
        """
        if lease is None:
            return
        changed = self._changed(lease)
        if changed is None:
            # Unknown is not Den: restore nothing, delete nothing, retry soon.
            self._event("restore_deferred")
            if claim:
                self._unclaim(claim)
            else:
                self._last_activity = self._clock() - self.idle_timeout_s
            return
        if changed:
            self._woken_at = self._clock()
            self._event("restore_skipped", reason="power_state_changed")
        elif lease.get("slept_by_ctf"):
            prior = lease.get("prior_state") or "awake"
            self._write_power_state(prior)
            self._event("restored", state=prior)
            if lease.get("prior_model_loaded") and prior == "awake":
                if not warm:
                    self._event("warm_skipped", reason="gemma_not_confirmed_gone_or_model_resident")
                elif self._news_lock_held() or self._in_quiet(self._clock()):
                    # 5.8 GB of qwen3 beside a news job's Gemma is the 11-25
                    # incident. Jarvis is awake; it loads on Den's next turn.
                    self._event("warm_skipped", reason="news_lock_or_quiet")
                else:
                    await self._warm_jarvis()
        if claim:
            with contextlib.suppress(FileNotFoundError):
                os.remove(claim)
        else:
            self._delete_lease()
            self._lease = None

    async def _warm_jarvis(self) -> None:
        # Jarvis's own warmup request (den/llm.py), so Ollama keeps the runner
        # it loads instead of reloading on Jarvis's first real turn.
        payload = {
            "model": self.jarvis_model,
            "messages": [{"role": "user", "content": "hi"}],
            "stream": False,
            "think": False,
            "keep_alive": self.jarvis_keep_alive,
            "options": {"temperature": 0.0, "num_ctx": self.jarvis_num_ctx, "num_predict": 8},
        }
        try:
            async with self._client(120.0) as client:
                await client.post(f"{self.ollama_url}/api/chat", json=payload)
            self._event("jarvis_warmed")
        except Exception as exc:
            self._event("warm_failed", error=repr(exc)[:200])

    async def _recover_orphan(self) -> None:
        """A lease on disk that no live process is keeping: a crash. Undo it."""
        try:
            claimed = self._claim_orphan()
        except Unreadable as exc:
            self._event("recover_skipped", error=str(exc)[:200])
            return
        if claimed is None:
            return
        claim, disk = claimed
        self._event("recover", owner_pid=disk.get("owner_pid"), mlx_pid=disk.get("mlx_pid"))
        try:
            await self._give_back(disk, claim=claim, warm=await self._orphan_gone(disk))
        except BaseException:
            self._unclaim(claim)               # whatever broke, the next tick retries
            raise

    async def _orphan_gone(self, disk: Dict[str, Any]) -> bool:
        """Kill the dead backend's server. True only once nothing of it can be
        left: qwen3 warmed beside a surviving Gemma is the 11-25 OOM."""
        if disk.get("mlx_pid"):
            if not await self._kill_pid(int(disk["mlx_pid"])):
                return False
        elif disk.get("mlx_spawning"):
            return False                       # died between spawn and pid write
        return not await self._mlx_port_taken()


scheduler = OllamaScheduler()

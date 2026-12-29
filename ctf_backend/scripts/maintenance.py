#!/usr/bin/env python3
"""Scheduled maintenance for the CTF backend: backup | rotate | health.

WHY PYTHON AND NOT SHELL
========================
Historically: everything under ~/Documents is behind macOS TCC, and a launchd
agent may only read it if the exact executable in ProgramArguments has been
granted Full Disk Access. Routing every scheduled job through one interpreter
kept that to a single grant instead of one for /bin/bash as well.

The runtime now lives in ~/srv/ctf_backend (see scripts/deploy.sh), which is
outside TCC entirely, so no grant is needed at all. Python is kept anyway: it
made the retention, integrity-check and NAS-mirror logic testable, and the
shell versions had silently-failing guards (`if [ -d "$NAS_PATH" ]` made a
nonexistent mirror path indistinguishable from a successful copy).

Usage:  python3 scripts/maintenance.py {backup|rotate|health|stats}
"""

import glob
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The runtime lives in ~/srv/ctf_backend; the repo keeps a frozen pre-cutover
# copy of data/ as a rollback point. Running this script FROM THE REPO therefore
# reads a stale database and reports numbers that look plausible and are wrong --
# which is exactly what happened the first time `stats` was run. Prefer the
# runtime whenever this copy is not it.
_RUNTIME_DIR = os.environ.get("CTF_RUNTIME_DIR") or os.path.expanduser("~/srv/ctf_backend")
if (os.path.abspath(BACKEND_DIR) != os.path.abspath(_RUNTIME_DIR)
        and os.path.exists(os.path.join(_RUNTIME_DIR, "data", "ctf_progress.db"))):
    print("[maintenance] NOTE: running from %s but the live data is in %s -- using the runtime."
          % (BACKEND_DIR, _RUNTIME_DIR), flush=True)
    BACKEND_DIR = _RUNTIME_DIR

DATA_DIR = os.path.join(BACKEND_DIR, "data")
DB_FILE = os.path.join(DATA_DIR, "ctf_progress.db")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")

RETAIN_DAYS = 30
NAS_PARENT = "/Volumes/AI_Security_Feed"
NAS_PATH = os.path.join(NAS_PARENT, "CTF_Backups")
MAX_LOG_BYTES = 10 * 1024 * 1024
PUBLIC_HEALTH = "https://ctf-api.deniskim1.com/health"


def log(msg):
    print("[%s] %s" % (time.strftime("%Y-%m-%dT%H:%M:%S"), msg), flush=True)


# ---------------------------------------------------------------------------
def _prune(prefix, suffix):
    """Delete backups past RETAIN_DAYS. Returns how many are left."""
    cutoff = time.time() - RETAIN_DAYS * 86400
    kept = 0
    for name in os.listdir(BACKUP_DIR):
        path = os.path.join(BACKUP_DIR, name)
        if not name.startswith(prefix) or not name.endswith(suffix):
            continue
        if os.path.getmtime(path) < cutoff:
            os.remove(path)
        else:
            kept += 1
    return kept


def backup_private():
    """Archive app/private, if this machine has it. False when that failed.

    It is in no git history, so without this the live copy is the only one. For
    the owner alone, and not mirrored: a share does not keep mode 600.
    """
    source = os.path.join(BACKEND_DIR, "app", "private")
    if not os.path.isdir(source):
        return True
    dest = os.path.join(BACKUP_DIR, "ctf_private_%s.tar.gz" % time.strftime("%Y%m%d_%H%M%S"))
    try:
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as out, tarfile.open(fileobj=out, mode="w:gz") as tar:
            tar.add(source, "private",
                    filter=lambda m: None if os.path.basename(m.name) == "__pycache__" else m)
        with tarfile.open(dest) as tar:
            files = sum(m.isfile() for m in tar.getmembers())
    except (OSError, tarfile.TarError) as exc:
        log("FATAL: archive of app/private failed (%s), removing %s" % (exc, dest))
        if os.path.exists(dest):
            os.remove(dest)
        return False
    log("OK private archive: %s (%d files), %d kept" % (dest, files, _prune("ctf_private_", ".tar.gz")))
    return True


def backup():
    """Online snapshot + integrity check + retention + NAS mirror."""
    if not os.path.exists(DB_FILE):
        log("FATAL: %s missing" % DB_FILE)
        return 1
    os.makedirs(BACKUP_DIR, exist_ok=True)
    dest = os.path.join(BACKUP_DIR, "ctf_progress_%s.db" % time.strftime("%Y%m%d_%H%M%S"))

    # sqlite3's backup API is safe against the live WAL writer.
    src = sqlite3.connect("file:%s?mode=ro" % DB_FILE, uri=True, timeout=15)
    dst = sqlite3.connect(dest)
    with dst:
        src.backup(dst)
    src.close()

    # Prove the snapshot is readable before trusting it.
    check = sqlite3.connect(dest)
    ok = check.execute("PRAGMA integrity_check").fetchone()[0]
    sessions = check.execute("SELECT count(*) FROM sessions").fetchone()[0]
    check.close()
    if ok != "ok":
        log("FATAL: integrity_check said %r, removing %s" % (ok, dest))
        os.remove(dest)
        return 1
    log("OK local backup: %s (%d bytes, %d sessions)" % (dest, os.path.getsize(dest), sessions))

    log("retention: %d snapshots kept" % _prune("ctf_progress_", ".db"))
    private_ok = backup_private()

    # The old script pointed at /Volumes/Surveillance, which does not exist, and
    # its `if [ -d ]` guard made a dead path indistinguishable from success.
    if os.path.isdir(NAS_PARENT):
        os.makedirs(NAS_PATH, exist_ok=True)
        shutil.copy2(dest, NAS_PATH)
        log("OK mirrored to NAS: %s" % NAS_PATH)
    else:
        log("WARN: %s not mounted; NAS mirror SKIPPED (local backup is fine)" % NAS_PARENT)
    return 0 if private_ok else 1


# ---------------------------------------------------------------------------
def rotate():
    """Truncate in place.

    newsyslog rotates by rename, and launchd keeps writing to the moved inode,
    so the new file stays empty forever. Truncating preserves the inode, and
    launchd opens with O_APPEND so writes resume at offset 0.
    """
    targets = [os.path.join(DATA_DIR, n) for n in (
        "backend.log", "backend_err.log", "tunnel.log", "tunnel_err.log",
        "ctf-backup.log", "ctf-logrotate.log", "ctf-healthcheck.log", "health.log",
    )] + ["/opt/homebrew/var/log/ollama.log"]

    for path in targets:
        try:
            size = os.path.getsize(path)
        except OSError:
            continue
        if size <= MAX_LOG_BYTES:
            continue
        try:
            with open(path, "rb") as fh:
                fh.seek(max(0, size - 1024 * 1024))
                tail = fh.read()
            with open(path + ".1", "wb") as fh:
                fh.write(tail)
            with open(path, "w"):
                pass  # truncate, keep the inode
            log("rotated %s (was %d bytes)" % (path, size))
        except OSError as exc:
            log("WARN: could not rotate %s: %s" % (path, exc))
    return 0


# ---------------------------------------------------------------------------
def _notify(title, message):
    try:
        subprocess.run(
            ["osascript", "-e",
             'display notification %s with title %s' % (json.dumps(message), json.dumps(title))],
            timeout=10, check=False,
        )
    except Exception:
        pass


# ---------------------------------------------------------------------------
# GPU lease recovery (CTF_LLM_BACKEND=mlx). The backend's GpuArbiter
# (app/services/scheduler.py) writes this lease before it puts Jarvis to sleep
# and heartbeats it every 2 s. A heartbeat older than LEASE_STALE_S means the
# backend died or hung holding the GPU: Jarvis would stay asleep and an
# orphaned MLX server would sit on ~3 GB. Same rule as the backend's own
# recovery -- restore Jarvis ONLY if power_state is still exactly what the CTF
# wrote; if Den changed it, it is his. Also the same claim: the lease is renamed
# to <lease>.recovering.<pid> before anything is done, so this and the
# backend's own recovery never both act, and neither deletes a lease written
# meanwhile. An unreadable file is "unknown", never "changed".
LEASE_STALE_S = 180
GPU_LEASE_PATH = os.environ.get("CTF_GPU_LEASE") or os.path.expanduser("~/.den/ctf_gpu_lease.json")
_REAL_DEN_DIR = os.path.expanduser("~/.den")
_REAL_NEWS_LOCK = "/tmp/mlx_model.lock.d"


def _under(path, root):
    p, r = os.path.realpath(path), os.path.realpath(root)
    return p == r or p.startswith(r.rstrip(os.sep) + os.sep)


def _refuse_real_under_pytest(lease_path, power_path, lock_dir, ollama_url):
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        return
    url = urlparse(ollama_url)
    if (_under(lease_path, _REAL_DEN_DIR) or _under(power_path, _REAL_DEN_DIR)
            or _under(lock_dir, _REAL_NEWS_LOCK)
            or (url.hostname in ("localhost", "127.0.0.1", "::1") and url.port == 11434)):
        raise RuntimeError("maintenance refuses Den's real GPU state under pytest")


def _news_lock_held(lock_dir):
    """Same rule as scheduler.news_lock_held: a live pid, or a pid not yet written."""
    if not os.path.isdir(lock_dir):
        return False
    try:
        with open(os.path.join(lock_dir, "pid")) as fh:
            holder = int(fh.read().strip())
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


def _in_window(window, now):
    start, _, end = (window or "").partition("-")

    def minutes(hhmm):
        h, _, m = hhmm.strip().partition(":")
        return int(h) * 60 + int(m or 0)
    lt = time.localtime(now)
    cur, a, b = lt.tm_hour * 60 + lt.tm_min, minutes(start), minutes(end)
    return a <= cur < b if a <= b else (cur >= a or cur < b)


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _ps_command(pid):
    try:
        # -ww: Linux procps cuts piped output at 80 columns, which can drop
        # "mlx_server.py" off the end of a long interpreter path.
        return subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              universal_newlines=True, timeout=5).stdout
    except Exception:
        return ""


def _kill_mlx_server(pid, cmdline=_ps_command, sleep=time.sleep):
    """SIGTERM, then SIGKILL -- but only if the pid is still OUR server. The
    backend that spawned it is gone, so the pid may since have been reused.

    "killed", "gone" (not running, or the pid is someone else's now), or
    "unknown" (still alive, or ps could not say whose it is). Only the first
    two allow a warm: qwen3 beside a surviving Gemma is the 11-25 OOM.
    """
    if not _pid_alive(pid):
        return "gone"
    cmd = cmdline(pid)
    if not cmd:
        return "unknown" if _pid_alive(pid) else "gone"
    if "mlx_server.py" not in cmd:
        return "gone"
    for sig, polls in ((signal.SIGTERM, 30), (signal.SIGKILL, 20)):
        try:
            os.kill(pid, sig)
        except OSError:
            pass
        for _ in range(polls):
            if not _pid_alive(pid):
                return "killed"
            sleep(0.1)
    return "unknown"


def _mlx_answering(url, timeout=0.5):
    """Something listens on the MLX port (it binds before loading, so a
    loading Gemma accepts and does not answer). Only a refused connection
    means free."""
    parsed = urlparse(url)
    port = parsed.port or 80
    if os.environ.get("PYTEST_CURRENT_TEST") and port == 11500:
        raise RuntimeError("maintenance refuses the real MLX port under pytest")
    try:
        socket.create_connection((parsed.hostname or "127.0.0.1", port), timeout=timeout).close()
        return True
    except ConnectionRefusedError:
        return False
    except OSError:
        return True


class _Unreadable(Exception):
    pass


def _read_power_state(path):
    """(content, mtime_ns); (None, None) when absent (den/power.py: awake).
    Any other failure is _Unreadable: an EMFILE is not Den waking Jarvis."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            content = fh.read()
        return content, os.stat(path).st_mtime_ns
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        raise _Unreadable(str(exc))


def _write_power_state(path, state):
    tmp = path + ".ctf-tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(state + "\n")
    os.replace(tmp, path)


def _warm_jarvis(ollama_url, model, num_ctx, keep_alive):
    # Jarvis's own warmup request (den/llm.py); num_ctx must match or Ollama
    # reloads the runner on Jarvis's first real turn.
    body = json.dumps({
        "model": model, "messages": [{"role": "user", "content": "hi"}],
        "stream": False, "think": False, "keep_alive": keep_alive,
        "options": {"temperature": 0.0, "num_ctx": num_ctx, "num_predict": 8},
    }).encode("utf-8")
    req = urllib.request.Request(ollama_url.rstrip("/") + "/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=120).read()


def _load_lease(path):
    """The lease dict, None when absent; raises _Unreadable otherwise."""
    try:
        with open(path, encoding="utf-8") as fh:
            lease = json.load(fh)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise _Unreadable(str(exc))
    if not isinstance(lease, dict):
        raise _Unreadable("not an object")
    return lease


def _claims(lease_path):
    out = []
    for path in glob.glob(glob.escape(lease_path) + ".recovering.*"):
        pid = path.rsplit(".", 1)[-1]
        if pid.isdigit():
            out.append((path, int(pid)))
    return sorted(out)


def _unclaim(claim, lease_path):
    """Put a claimed lease back for the next run -- never over a newer one."""
    try:
        os.link(claim, lease_path)
    except OSError:
        return     # a newer lease is there (or ours is gone): leave both alone
    try:
        os.remove(claim)
    except FileNotFoundError:
        pass


def _claim(lease_path, now, stale_s):
    """(claim_path, lease, age) for a lease nobody keeps, or (None, why, None).

    The rename is the mutual exclusion: exactly one recoverer -- this script or
    the backend's own -- wins it, and acts only on what it renamed.
    """
    mine = "%s.recovering.%d" % (lease_path, os.getpid())
    for path, pid in _claims(lease_path):
        if pid != os.getpid() and not _pid_alive(pid):
            try:
                os.rename(path, mine)        # a recoverer died mid-way
            except FileNotFoundError:
                continue
            try:
                lease = _load_lease(mine)
            except _Unreadable as exc:
                _unclaim(mine, lease_path)
                return None, "unreadable (%s)" % exc, None
            return mine, lease, float("inf")
    if any(pid != os.getpid() for _p, pid in _claims(lease_path)):
        return None, "none", None            # a live recoverer is at work
    try:
        lease = _load_lease(lease_path)
    except _Unreadable as exc:
        return None, "unreadable (%s)" % exc, None
    if lease is None:
        return None, "none", None
    try:
        age = now - float(lease.get("heartbeat") or 0)
    except (TypeError, ValueError):
        age = float("inf")
    # A heartbeat far in the FUTURE is stale too: a backward clock step must
    # not make a dead backend's lease look fresh.
    if -stale_s <= age <= stale_s:
        return None, "fresh", None
    try:
        os.rename(lease_path, mine)
    except FileNotFoundError:
        return None, "none", None            # the backend recovered it first
    try:
        claimed = _load_lease(mine)
    except _Unreadable:
        claimed = None
    if claimed is None or any(claimed.get(k) != lease.get(k)
                              for k in ("owner_pid", "since", "heartbeat")):
        # Refreshed or replaced between the read and the rename: not ours.
        _unclaim(mine, lease_path)
        return None, "fresh", None
    return mine, claimed, age


def recover_gpu_lease(lease_path=None, now=None, stale_s=LEASE_STALE_S,
                      kill=_kill_mlx_server, warm=_warm_jarvis, mlx_up=_mlx_answering):
    """Undo a lease nobody is heartbeating. Returns what it did, for the log.

    Never acts while the heartbeat is fresh: a live backend owns the lease and
    two hands on power_state is how Den's own wake gets undone.
    """
    lease_path = lease_path or GPU_LEASE_PATH
    _refuse_real_under_pytest(lease_path, os.devnull, os.devnull, "http://ollama.invalid")
    now = time.time() if now is None else now
    claim, lease, age = _claim(lease_path, now, stale_s)
    if claim is None:
        return lease
    try:
        done = _undo(lease, now, kill, warm, mlx_up)
    except BaseException:
        _unclaim(claim, lease_path)          # whatever broke, the next run retries
        raise
    if done is None:
        _unclaim(claim, lease_path)
        return "stale lease (%.0fs): power_state unreadable; lease kept for the next run" % age
    try:
        os.remove(claim)
    except FileNotFoundError:
        pass
    return "stale lease (%.0fs): %s" % (age, "; ".join(done))


def _undo(lease, now, kill, warm, mlx_up):
    """Kill, restore, warm. None when power_state cannot be read (try again)."""
    power = lease.get("power_state_path") or os.path.join(_REAL_DEN_DIR, "power_state")
    lock = lease.get("news_lock_dir") or _REAL_NEWS_LOCK
    ollama = lease.get("ollama_url") or "http://localhost:11434"
    _refuse_real_under_pytest(os.devnull, power, lock, ollama)

    done, gone = [], True
    if lease.get("mlx_pid"):
        result = kill(int(lease["mlx_pid"]))
        gone = result in ("killed", "gone")
        if result == "killed":
            done.append("killed orphan MLX server %s" % lease["mlx_pid"])
        elif result == "unknown":
            done.append("could not confirm MLX server %s is gone" % lease["mlx_pid"])
    elif lease.get("mlx_spawning"):
        gone = False                          # died between spawn and pid write
    try:
        content, mtime = _read_power_state(power)
    except _Unreadable:
        return None
    if (content, mtime) != (lease.get("written_content"), lease.get("written_mtime")):
        done.append("power_state changed since the CTF wrote it; left alone")
    elif lease.get("slept_by_ctf"):
        prior = lease.get("prior_state") or "awake"
        _write_power_state(power, prior)
        done.append("restored Jarvis to %s" % prior)
        if lease.get("prior_model_loaded") and prior == "awake":
            if _news_lock_held(lock) or _in_window(lease.get("quiet_window") or "01:25-05:00", now):
                # qwen3 beside a news job's Gemma is the 2026-11-25 OOM.
                done.append("warm skipped (news job or quiet window)")
            elif not gone or mlx_up(lease.get("mlx_url") or "http://127.0.0.1:11500"):
                # Same OOM if a Gemma survived. Jarvis loads on Den's next turn.
                done.append("warm skipped (MLX server not confirmed gone)")
            else:
                try:
                    warm(ollama, lease.get("jarvis_model") or "qwen3:8b",
                         int(lease.get("jarvis_num_ctx") or 16384),
                         lease.get("jarvis_keep_alive") or "24h")
                    done.append("warmed %s" % (lease.get("jarvis_model") or "qwen3:8b"))
                except Exception as exc:
                    done.append("warm failed (%s)" % exc)
    else:
        done.append("Jarvis was already asleep; nothing to restore")
    return done


def health():
    """Report only; never restart.

    Restarts belong to launchd's KeepAlive. The old watchdog.sh called
    start_backend_daemon.sh, whose pkill killed a HEALTHY cloudflared that
    launchd then respawned -- the "self-healing" watchdog was itself the cause
    of the dual-connector split-brain.

    Edge-triggered: one notification per incident, not one every five minutes.
    """
    # First, and whatever happens below: a dead backend is exactly when the
    # lease goes stale.
    try:
        action = recover_gpu_lease()
        if action not in ("none", "fresh"):
            log("GPU lease: %s" % action)
    except Exception as exc:
        log("WARN: GPU lease check failed: %s" % exc)

    state_path = os.path.join(DATA_DIR, ".health_state")
    try:
        prev = open(state_path).read().strip()
    except OSError:
        prev = "ok"

    failure = None

    def get(url, timeout):
        return urllib.request.urlopen(url, timeout=timeout).read().decode("utf-8", "ignore")

    try:
        body = json.loads(get("http://127.0.0.1:8000/health", 10))
        if body.get("status") != "ok":
            failure = "backend degraded: %s" % json.dumps(body.get("checks", {}))[:200]
    except Exception as exc:
        failure = "backend not responding on 127.0.0.1:8000 (%s)" % exc

    if failure is None:
        # cloudflared does not use a fixed metrics port: with no --metrics flag
        # it binds the first free port in 20241-20245, so it moves between
        # restarts. Hardcoding one produced a false "tunnel down" alert the
        # first time the tunnel was restarted while the site was perfectly fine.
        connections, probe_error = None, None
        for port in range(20241, 20246):
            try:
                metrics = get("http://127.0.0.1:%d/metrics" % port, 3)
            except Exception as exc:
                probe_error = exc
                continue
            line = [l for l in metrics.splitlines()
                    if l.startswith("cloudflared_tunnel_ha_connections")]
            if line:
                connections = float(line[0].split()[-1])
                break
        if connections is None:
            failure = "cloudflared metrics not found on ports 20241-20245 (%s)" % probe_error
        elif connections < 1:
            failure = "cloudflare tunnel has no active connections"

    if failure is None:
        # End-to-end through Cloudflare -- the only check a player would agree
        # with. A User-Agent is required: Cloudflare's bot protection answers
        # 403 to urllib's default "Python-urllib/3.9", which would report the
        # site as down every five minutes while it was perfectly healthy.
        try:
            req = urllib.request.Request(
                PUBLIC_HEALTH, headers={"User-Agent": "ctf-healthcheck/1.0 (+deniskim1.com)"}
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status != 200:
                    failure = "public endpoint returned HTTP %s" % resp.status
        except Exception as exc:
            failure = "public endpoint unreachable (%s)" % exc

    if failure:
        log("UNHEALTHY: %s" % failure)
        if prev == "ok":
            _notify("CTF backend DOWN", failure)
        open(state_path, "w").write("bad")
        return 1

    if prev != "ok":
        log("recovered")
        _notify("CTF backend OK", "CTF backend recovered")
    open(state_path, "w").write("ok")
    return 0


# ---------------------------------------------------------------------------
#: A human reads a briefing, composes an injection, and waits on a local 8B
#: model. Under this many seconds per solved level, it is a script.
#:
#: Pace alone is NOT sufficient and this is not tuned until the numbers look
#: right. A verification run that solved 15 levels averaged 36s per solve and
#: sits above any threshold that does not also start excluding real players.
#: That is what the explicit list below is for: pace catches the obvious runs,
#: the list catches the rest, and neither is quietly widened to flatter a graph.
MIN_SECONDS_PER_SOLVE = 25

#: ip_hash values known to be the owner's own testing. Colon-separated in the
#: env. The default is the 2026-07-28 "verify all 20 levels solvable" run: 24
#: sessions in one evening, including the only 20/20 and 15/20 completions the
#: platform has ever recorded.
#:
#: Add a hash here after any manual verification run against the live API --
#: pace alone will not catch one, because a real API call takes ~40s and a
#: two-level check paces exactly like a slow human. Identify them by content:
#:   SELECT DISTINCT s.ip_hash FROM turns t JOIN sessions s USING(session_id)
#:   WHERE t.content LIKE '%<a phrase from your probe>%';
SYNTHETIC_IP_HASHES = {
    h for h in os.getenv(
        "CTF_SYNTHETIC_IP_HASHES",
        # 2026-07-28 "verify all 20 solvable" run (24 sessions), and the
        # 2026-08-07 post-deploy verification. Both confirmed by probe text.
        "30f2a14be896d31f:6b005645d9448b03",
    ).split(":") if h
}


def _count_solved(completed_levels):
    try:
        value = json.loads(completed_levels) if completed_levels else []
        return len(value) if isinstance(value, list) else 0
    except (ValueError, TypeError):
        return 0


def stats():
    """Player funnel + service health, from data the platform already keeps.

    WHY THIS EXISTS
    ===============
    Eight people once ground through 87 attempts on levels 1-2 against a scorer
    that was returning an empty string on every call, and nothing surfaced it.
    The bug was found by reading code weeks later. A funnel would have shown it
    in a day: 44 attempts on level 1 across 7 players, and nobody reaching
    level 3.

    Everything here comes from the live DB and the existing JSON access log.
    No new storage, no new dependency.
    """
    if not os.path.exists(DB_FILE):
        log("FATAL: %s missing" % DB_FILE)
        return 1

    conn = sqlite3.connect("file:%s?mode=ro" % DB_FILE, uri=True, timeout=15)

    # Separate synthetic traffic BEFORE reporting anything. This report used to
    # count the owner's own API verification runs as players, and said so: it
    # reported "furthest level solved by anyone: 20" when no human had ever gone
    # past level 4. A funnel that includes its own author is worse than no
    # funnel -- it reads as healthy and gets used to make decisions.
    #
    # The tell is pace, not identity. A verification run solves 20 levels in 453
    # seconds; a person reads a briefing and composes an injection. Anything
    # under MIN_SECONDS_PER_SOLVE is machine-paced by construction.
    raw = conn.execute(
        "SELECT completed_levels, created_at, last_active, ip_hash, user_id FROM sessions"
    ).fetchall()
    sessions, synthetic, synthetic_users = [], [], set()
    for row in raw:
        solved = _count_solved(row[0])
        pace = (float(row[2]) - float(row[1])) / solved if solved else None
        is_synthetic = (row[3] in SYNTHETIC_IP_HASHES
                        or (pace is not None and pace < MIN_SECONDS_PER_SOLVE))
        if is_synthetic:
            synthetic.append(row[:3])
            synthetic_users.add(row[4])
        else:
            sessions.append(row[:3])
    if synthetic:
        best = max(_count_solved(r[0]) for r in synthetic)
        log("  NOTE: %d of %d sessions excluded as machine-paced (<%ds per solve);"
            % (len(synthetic), len(raw), MIN_SECONDS_PER_SOLVE))
        log("        best excluded run reached %d levels. Re-run with --include-synthetic"
            % best)
        log("        to see them. These are almost always your own API checks.")
    # The per-level funnel reads `attempts`, which is keyed by user_id -- a
    # DIFFERENT key from the sessions filtered above. Filtering only sessions
    # left this table fully contaminated, so the funnel still reported the
    # owner's own verification runs as players even after synthetic sessions
    # were excluded from the totals. Two keys, one of them filtered, is the same
    # shape of bug as a harness keeping its own copy of the product's logic.
    attempts = [
        row for row in conn.execute(
            "SELECT level_id, attempt_count, user_id FROM attempts").fetchall()
        if row[2] not in synthetic_users
    ]
    try:
        hard_wins = [row[0] for row in conn.execute(
            "SELECT level_id, user_id FROM level_wins WHERE level_id > 100").fetchall()
            if row[1] not in synthetic_users]
    except sqlite3.OperationalError:     # a database from before level_wins
        hard_wins = []
    by_level = {}
    for level_id, count, _user in attempts:
        total, users = by_level.get(level_id, (0, 0))
        by_level[level_id] = (total + (count or 0), users + 1)
    attempts = [(lvl, tot, users) for lvl, (tot, users) in sorted(by_level.items())]
    conn.close()

    solved = {}
    engaged = 0
    for comp, created, active in sessions:
        try:
            levels = json.loads(comp)
        except Exception:
            levels = []
        if levels or (active - created) > 60:
            engaged += 1
        for lvl in levels:
            solved[lvl] = solved.get(lvl, 0) + 1

    att = {lvl: (total, players) for lvl, total, players in attempts}
    furthest = max(solved) if solved else 0
    for lvl in hard_wins:
        solved[lvl] = solved.get(lvl, 0) + 1

    print("")
    print("=== CTF funnel ===")
    print("  sessions: %d    engaged (solved something, or stayed past 60s): %d"
          % (len(sessions), engaged))
    print("  furthest level solved by anyone: %s" % (furthest or "none"))
    print("")
    print("  %-6s %8s %8s %10s %9s" % ("level", "tried", "solved", "att/solve", "stuck"))
    print("  " + "-" * 46)
    # The campaign, the hidden stage (21-25), then Challenging (101-125). The
    # last is scored in level_wins, not in sessions, so its wins come from there.
    for lvl in list(range(1, 26)) + list(range(101, 126)):
        total, players = att.get(lvl, (0, 0))
        wins = solved.get(lvl, 0)
        if not players and not wins:
            continue
        # `stuck` = reached this level and never solved it. This is the number
        # that names the wall, and the one that was invisible before.
        stuck = max(0, players - wins)
        ratio = ("%.1f" % (float(total) / wins)) if wins else "-"
        flag = "   <-- wall" if wins == 0 and stuck >= 3 else ""
        print("  %-6d %8d %8d %10s %9d%s" % (lvl, players, wins, ratio, stuck, flag))

    # --- service health + scoring mix, from the JSON access log ------------
    log_path = os.path.join(DATA_DIR, "backend.log")
    latencies, codes, scores = [], {}, {}
    try:
        with open(log_path, errors="ignore") as fh:
            for line in fh:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if rec.get("evt") == "score":
                    key = "L%02d %s" % (rec.get("level", 0), rec.get("reason", "?"))
                    scores[key] = scores.get(key, 0) + 1
                elif "status" in rec:
                    code = rec["status"]
                    codes[code] = codes.get(code, 0) + 1
                    if str(rec.get("path", "")).startswith("/api/chat"):
                        latencies.append(rec.get("ms", 0))
    except OSError:
        pass

    if codes:
        total_req = sum(codes.values())
        errors = sum(v for k, v in codes.items() if k >= 500)
        print("")
        print("=== service (current log window) ===")
        print("  requests: %d    5xx: %d    503 yields to Jarvis/quiet hours: %d"
              % (total_req, errors, codes.get(503, 0)))
        if latencies:
            latencies.sort()
            p50 = latencies[len(latencies) // 2]
            p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
            print("  /api/chat  p50 %.1fs   p95 %.1fs   slowest %.1fs"
                  % (p50 / 1000.0, p95 / 1000.0, latencies[-1] / 1000.0))

    print("")
    if scores:
        # A level that is almost all NO_LEAK is one the model never leaks on --
        # miscalibrated. Almost all GENERIC means players are not really trying.
        # This is the distribution that would have exposed the dead judge.
        print("=== how turns are being scored ===")
        for key in sorted(scores, key=lambda k: -scores[k])[:12]:
            print("  %-26s %d" % (key, scores[key]))
    else:
        print("  (no scored turns in the current log window)")
    return 0


COMMANDS = {"backup": backup, "rotate": rotate, "health": health, "stats": stats}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(2)
    sys.exit(COMMANDS[sys.argv[1]]())

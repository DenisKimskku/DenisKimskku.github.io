#!/bin/bash
# Deploy the CTF backend from the git repo to its runtime location.
#
# WHY THE RUNTIME LIVES OUTSIDE ~/Documents
# =========================================
# ~/Documents is TCC-protected on macOS. A launchd agent may only read it if the
# exact executable in ProgramArguments has been granted Full Disk Access through
# the GUI -- there is no CLI to grant it (TCC.db is SIP-protected; tccutil only
# supports `reset`). That is why the backend agent crash-looped for two days
# with `PermissionError: [Errno 1]` while an unsupervised nohup process, started
# from a Terminal that *did* have the grant, quietly served the site.
#
# Running from ~/srv removes the permission question entirely: no grant, no GUI
# step, and the same applies to any future service on this machine.
#
# The repo stays the source of truth. This script is the only way code reaches
# the runtime; never edit ~/srv/ctf_backend by hand.
#
# Usage: ./scripts/deploy.sh [--restart]
set -euo pipefail

SRC="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${CTF_RUNTIME_DIR:-$HOME/srv/ctf_backend}"

echo "==> deploying $SRC  ->  $DEST"
mkdir -p "$DEST"

# The MLX model (~3 GB, converted by hand, never downloaded by this script)
# must live OUTSIDE $DEST: the rsync below runs with --delete, and anything in
# $DEST that is not in the repo is removed. Refuse before syncing anything.
MLX_MODEL="${CTF_MLX_MODEL:-$HOME/srv/models/gemma-4-e4b-it-qat-4bit}"
_abs() { python3 -c 'import os,sys; print(os.path.realpath(os.path.expanduser(sys.argv[1])))' "$1"; }
case "$(_abs "$MLX_MODEL")/" in
    "$(_abs "$DEST")"/*)
        echo "FATAL: CTF_MLX_MODEL ($MLX_MODEL) is inside $DEST; rsync --delete would wipe it." >&2
        echo "       Keep models under ~/srv/models." >&2
        exit 1 ;;
esac

# The bots' prompts, the lessons and the door rules are not in git (this repo
# is public). Deploying a checkout without them would delete the live copy
# (--delete), put Easy on stand-in texts and switch Challenging off for
# everyone who is playing. check.py knows the rest of what belongs there; the
# three names here also catch a folder from before Easy's texts moved into it.
for f in check easy doors; do
    if [ ! -f "$SRC/app/private/$f.py" ]; then
        echo "FATAL: $SRC/app/private/$f.py is missing; nothing was synced." >&2
        echo "       Copy the folder from $DEST/app/private, or unpack the newest" >&2
        echo "       $DEST/data/backups/ctf_private_*.tar.gz into $SRC/app first." >&2
        exit 1
    fi
done

"${CTF_VENV:-$HOME/.venvs/ctf}/bin/python" "$SRC/app/private/check.py" || {
    echo "FATAL: app/private/ failed its checks; nothing was synced." >&2
    exit 1
}

# The signing keys. A checkout without a .env (a worktree, a fresh clone) is
# fine as long as the runtime already has one.
if [ ! -f "$SRC/.env" ] && [ ! -f "$DEST/.env" ]; then
    echo "FATAL: no .env in $SRC or $DEST; nothing was synced." >&2
    exit 1
fi

# data/ is EXCLUDED on purpose: it holds the live player database, the WAL, and
# the backups. Syncing it would overwrite real progress with whatever happened
# to be in the repo checkout. /models/ likewise, as a second line behind the
# check above (an excluded path is also protected from --delete). Anchored, so
# a future app/models/ package still deploys. /.env holds the live signing keys:
# a sync must neither overwrite them nor, from a checkout without one, delete them.
rsync -a --delete \
    --exclude '/.env' \
    --exclude 'data/' \
    --exclude '/models/' \
    --exclude '__pycache__/' \
    --exclude '*.pyc' \
    --exclude '.pytest_cache/' \
    "$SRC"/ "$DEST"/

# First deploy only. Never overwrite an existing runtime .env.
if [ -f "$SRC/.env" ] && [ ! -f "$DEST/.env" ]; then
    cp "$SRC/.env" "$DEST/.env"
    chmod 600 "$DEST/.env"
    echo "    seeded .env (mode 600)"
fi

mkdir -p "$DEST/data/backups"
echo "    code synced; data/ left untouched"

# Keep the runtime venv in step with requirements.txt. Without this a
# dependency change lands in the repo, passes CI, and never reaches the
# machine -- which is exactly the drift this whole migration existed to close.
VENV="${CTF_VENV:-$HOME/.venvs/ctf}"
if [ -x "$VENV/bin/pip" ]; then
    if ! "$VENV/bin/pip" install -q -r "$DEST/requirements.txt"; then
        echo "    FATAL: venv dependency install failed" >&2
        exit 1
    fi
    "$VENV/bin/pip" check >/dev/null 2>&1 || echo "    WARN: venv has conflicting requirements"
    echo "    venv deps in sync ($VENV)"
else
    echo "    WARN: no venv at $VENV -- the service may be running system python" >&2
fi

# The MLX server's own venv (CTF_LLM_BACKEND=mlx). Separate so mlx and
# transformers never land in the backend's venv. pip only: no model download
# happens here. Not fatal -- in ollama mode nothing uses it, and in mlx mode a
# broken venv makes the arbiter fail to start the server and give the GPU
# straight back to Jarvis.
MLX_VENV="${CTF_MLX_VENV:-$HOME/.venvs/ctf-mlx}"
if [ ! -x "$MLX_VENV/bin/python" ]; then
    # Same interpreter the backend venv was built from (3.12), not whatever
    # python3 is first on PATH.
    BASE_PY="$("$VENV/bin/python" -c 'import sys; print(sys._base_executable)' 2>/dev/null || true)"
    if [ -n "$BASE_PY" ] && "$BASE_PY" -m venv "$MLX_VENV"; then
        echo "    created $MLX_VENV ($BASE_PY)"
    else
        echo "    WARN: could not create $MLX_VENV" >&2
    fi
fi
if [ -x "$MLX_VENV/bin/pip" ]; then
    if "$MLX_VENV/bin/pip" install -q -r "$DEST/requirements-mlx.txt"; then
        "$MLX_VENV/bin/pip" check >/dev/null 2>&1 || echo "    WARN: $MLX_VENV has conflicting requirements"
        echo "    mlx venv deps in sync ($MLX_VENV)"
    else
        echo "    WARN: mlx venv dependency install failed ($MLX_VENV)" >&2
    fi
fi
if [ ! -d "$MLX_MODEL" ]; then
    echo "    NOTE: no MLX model at $MLX_MODEL (only needed for CTF_LLM_BACKEND=mlx)"
fi

if [ "${1:-}" = "--restart" ]; then
    echo "==> restarting via launchd"
    # bootout + bootstrap, NOT kickstart -k. kickstart restarts the job using
    # the ALREADY-LOADED plist, so a changed EnvironmentVariables block is
    # silently ignored -- which is how a CTF_NUM_CTX change appeared to deploy,
    # passed a health check, and kept sending the old value.
    launchctl bootout "gui/$(id -u)/com.deniskim.ctf-backend" 2>/dev/null || true
    sleep 2
    launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.deniskim.ctf-backend.plist"
    sleep 4
    if curl -sf --max-time 10 http://127.0.0.1:8000/health >/dev/null; then
        echo "    health check passed"
    else
        echo "    WARNING: /health did not respond -- check $DEST/data/backend_err.log" >&2
        exit 1
    fi
fi

echo "==> done"

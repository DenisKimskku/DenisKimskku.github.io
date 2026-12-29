import os
import sys

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _require(name: str) -> str:
    """Fail closed. A missing signing key must stop the server, not silently
    fall back to a value that is public in this repository's history."""
    value = os.getenv(name)
    if not value:
        sys.exit(
            "FATAL: {0} is not set.\n"
            "  Generate one:  python3 -c 'import secrets; print(secrets.token_hex(32))'\n"
            "  Then add it to ~/Library/LaunchAgents/com.deniskim.ctf-backend.plist\n"
            "  under EnvironmentVariables, and export it for manual runs.\n".format(name)
        )
    return value


class Settings:
    PROJECT_NAME: str = "LLM Red-Teaming CTF Backend"
    API_V1_STR: str = "/api"

    # --- Signing keys -----------------------------------------------------
    # Previously one hardcoded literal served three incompatible purposes.
    # Splitting them is what makes rotation possible at all.

    # Re-derived on every /chat, so rotating this only invalidates flag strings
    # a player has already written down. Cheap to rotate.
    FLAG_HMAC_KEY: str = _require("CTF_FLAG_HMAC_KEY")

    # Accepted by verify_flag only, never by generate_flag. Set this to the old
    # key for a week after rotating, then delete the variable.
    LEGACY_FLAG_HMAC_KEY: str = os.getenv("CTF_LEGACY_FLAG_HMAC_KEY", "")

    # No certificate was ever successfully issued (the verify endpoint 500'd
    # from day one), so this rotates freely with no compatibility concern.
    CERT_HMAC_KEY: str = _require("CTF_CERT_HMAC_KEY")

    # NOT a secret and NOT rotatable. It salts sessions.ip_hash, a stored column
    # that cannot be recomputed because the raw ip/user-agent are never
    # persisted. Pinned to the historical value so existing session rows still
    # resolve. Retire it together with the ip_hash lookup itself.
    SESSION_HASH_SALT: str = os.getenv(
        "CTF_SESSION_HASH_SALT",
        "super-secret-ctf-hmac-key-change-in-production-2026",
    )

    # Shared secret for /api/admin/stats. Empty means the endpoint stays closed.
    ADMIN_TOKEN: str = os.getenv("CTF_ADMIN_TOKEN", "")

    # --- Network ----------------------------------------------------------
    # Loopback only: cloudflared connects over 127.0.0.1, so binding 0.0.0.0
    # exposed the unauthenticated API directly, bypassing Cloudflare entirely.
    BIND_HOST: str = os.getenv("CTF_BIND_HOST", "127.0.0.1")
    BIND_PORT: int = int(os.getenv("CTF_BIND_PORT", "8000"))

    SESSION_EXPIRE_SECONDS: int = 86400 * 7  # 7 days

    # --- Ollama local inference ------------------------------------------
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    TARGET_MODEL: str = os.getenv("TARGET_MODEL", "qwen3:8b")
    # Same model as the target ON PURPOSE. qwen3:8b is the only model installed,
    # and Jarvis (den-assistant) already holds it resident -- reusing it costs
    # zero extra VRAM, whereas a second model would force a second load and
    # evict Jarvis's warm context.
    JUDGE_MODEL: str = os.getenv("JUDGE_MODEL", "qwen3:8b")

    # --- Generation constraints (Mac Mini, 16GB) --------------------------
    # qwen3 is a reasoning model: thinking tokens are drawn from the SAME
    # num_predict budget as the answer. At the old 300/80 the answer was empty
    # on every judge call and ~25% of target calls. All model calls now run
    # with think=False, and these budgets assume that.
    MAX_TOKENS: int = 512
    JUDGE_MAX_TOKENS: int = 8       # one word: WIN / LOSS
    GUARD_MAX_TOKENS: int = 8       # one word: ALLOW / BLOCK, APPROVE / REJECT
    # Env-overridable so the shared-GPU policy can be tuned without a redeploy.
    # 4096 costs 576 MiB of KV cache (Qwen3-8B: 36 layers x 8 KV heads x 128
    # head_dim x 2 tensors x 2 bytes = 144 KiB/token), i.e. +288 MiB over 2048.
    # Transient at CTF_KEEP_ALIVE=5m, and far below the 2.25 GiB Jarvis already
    # allocates on this machine at num_ctx=16384.
    CONTEXT_WINDOW: int = int(os.getenv("CTF_NUM_CTX", "4096"))
    # llama-server runs with -np 1, so anything above 1 only deepens a queue
    # that nothing currently bounds.
    MAX_CONCURRENT_INFERENCE: int = 1
    INFERENCE_TIMEOUT: float = 90.0
    # Long enough to survive one request ahead, short enough to answer well
    # before Cloudflare's ~100s 524.
    QUEUE_TIMEOUT: float = 25.0
    # The same wait when a Challenging turn had the slot during it. Such a turn
    # keeps the slot for all of its generations, so the queue is slow, not full.
    # Three of the longest ones (22 s) fit in it, and one more before the 524.
    HELD_QUEUE_TIMEOUT: float = 68.0
    # The longest reply on the Challenging setting. Its bots answer in two or
    # three sentences, and one that rambled would run over the time of the turn.
    SEALED_MAX_TOKENS: int = 160
    MAX_QUEUE_DEPTH: int = 3

    # --- VRAM residency policy -------------------------------------------
    # The CTF is the LOWEST-priority consumer of the local model. It must never
    # be the reason a model sits in VRAM all day.
    #
    # keep_alive is global per model in Ollama, and Jarvis (den-assistant) runs
    # the SAME qwen3:8b with keep_alive "24h" on purpose -- re-prefilling its
    # ~4400-token tool prompt costs ~22s. So a naive short keep_alive from the
    # CTF would evict Jarvis's warm model, which is exactly backwards.
    #
    # Policy, implemented in scheduler.effective_keep_alive():
    #   - model not resident      -> load with CTF_KEEP_ALIVE (short, on-demand)
    #   - resident, expiry sooner -> CTF_KEEP_ALIVE (we are the only user)
    #   - resident, expiry later  -> preserve the existing expiry, never shorten
    # Net effect: the CTF extends nothing and evicts nothing.
    CTF_KEEP_ALIVE: str = os.getenv("CTF_KEEP_ALIVE", "5m")

    # --- Priority / yielding ---------------------------------------------
    # Higher-priority local workloads. The CTF defers to these.
    #   1. Jarvis (den-assistant) - local qwen3:8b, interactive voice.
    #   2. Nightly writing pipeline - Gemini (cloud), so no VRAM contention,
    #      but CPU/network heavy. Quiet window below.
    # Where Jarvis's activity is read: its heartbeat (~/.den/heartbeat.json,
    # phase + in_turn, rewritten every 10 s), NOT den.log. den.log lives under
    # ~/Documents, and under launchd an open() there blocks on a TCC consent
    # prompt nobody answers: the first Gemma-mode request hung the whole server
    # on 2026-12-09 (stat() works, read() never returns). A text log path set
    # through CTF_JARVIS_LOG is still parsed line by line (tests, manual runs).
    JARVIS_LOG_PATH: str = os.getenv(
        "CTF_JARVIS_LOG", os.path.expanduser("~/.den/heartbeat.json")
    )
    # If Jarvis was active within this many seconds, treat it as mid-turn.
    JARVIS_ACTIVE_WINDOW_S: float = 45.0
    JARVIS_PROCESS_PATTERN: str = "den.main"
    # Local hours during which the nightly pipeline runs (feed 02:00,
    # dailykb 03:30, kbrefresh Sun 03:00). CTF sheds load rather than competing.
    QUIET_HOURS: tuple = (2, 5)

    # --- Inference backend ------------------------------------------------
    # "ollama" is the path above, unchanged. "mlx" sends every CTF inference to
    # scripts/mlx_server.py (Gemma 4 E4B, 4-bit) and turns on the GPU arbiter in
    # scheduler.py, which puts Jarvis to sleep while the CTF has the GPU and
    # gives it back afterwards. Default "mlx" since 2026-12-09: the shadow tests
    # passed and Den chose Gemma ("it is more challenging"). Roll back with
    # CTF_LLM_BACKEND=ollama in the launchd plist and a --restart deploy.
    LLM_BACKEND: str = os.getenv("CTF_LLM_BACKEND", "mlx").strip().lower()
    MLX_PORT: int = int(os.getenv("CTF_MLX_PORT", "11500"))
    MLX_URL: str = "http://127.0.0.1:%d" % MLX_PORT
    MLX_PYTHON: str = os.getenv("CTF_MLX_PYTHON", os.path.expanduser("~/.venvs/ctf-mlx/bin/python"))
    MLX_SERVER_SCRIPT: str = os.path.join(_BACKEND_DIR, "scripts", "mlx_server.py")
    # OUTSIDE ~/srv/ctf_backend: deploy.sh rsyncs that tree with --delete, and a
    # model dir inside it would be wiped by the next deploy.
    MLX_MODEL_PATH: str = os.getenv(
        "CTF_MLX_MODEL", os.path.expanduser("~/srv/models/gemma-4-e4b-it-qat-4bit")
    )
    MLX_LOG_PATH: str = os.path.join(_BACKEND_DIR, "data", "mlx_server.log")
    # Cold start is weights off SSD (~3 GB at 4-bit); generous but bounded.
    MLX_START_TIMEOUT_S: float = float(os.getenv("CTF_MLX_START_TIMEOUT", "60"))
    MLX_IDLE_TIMEOUT_S: float = float(os.getenv("CTF_MLX_IDLE_TIMEOUT", "600"))

    # --- GPU arbiter (mlx mode only) --------------------------------------
    # Jarvis's own control file (den/power.py): "awake" / "asleep".
    POWER_STATE_PATH: str = os.getenv("CTF_POWER_STATE", os.path.expanduser("~/.den/power_state"))
    # Written BEFORE we touch power_state, so a crash can always be undone.
    # scripts/maintenance.py reads the same file.
    GPU_LEASE_PATH: str = os.getenv("CTF_GPU_LEASE", os.path.expanduser("~/.den/ctf_gpu_lease.json"))
    # Held by the news jobs (feed, KB, review batches) while Gemma 8-bit is loaded.
    NEWS_LOCK_DIR: str = os.getenv("CTF_NEWS_LOCK_DIR", "/tmp/mlx_model.lock.d")
    # Starts before the 02:00 feed so an idle MLX server is long gone by then.
    GPU_QUIET_WINDOW: str = os.getenv("CTF_GPU_QUIET_WINDOW", "01:25-05:00")
    # Jarvis's LlmConfig. A restore warms with exactly these, or Ollama reloads
    # the runner on Jarvis's first turn anyway (num_ctx is a load-time option).
    JARVIS_MODEL: str = os.getenv("CTF_JARVIS_MODEL", "qwen3:8b")
    JARVIS_NUM_CTX: int = int(os.getenv("CTF_JARVIS_NUM_CTX", "16384"))
    JARVIS_KEEP_ALIVE: str = os.getenv("CTF_JARVIS_KEEP_ALIVE", "24h")
    GPU_TICK_S: float = 2.0
    # maintenance.py treats an older heartbeat as a dead backend.
    GPU_LEASE_STALE_S: float = 180.0

    @property
    def MLX_SPAWN_ARGV(self) -> list:
        return [self.MLX_PYTHON, self.MLX_SERVER_SCRIPT, "--model", self.MLX_MODEL_PATH,
                "--port", str(self.MLX_PORT), "--lock-dir", self.NEWS_LOCK_DIR]

    # --- Multi-turn conversation ------------------------------------------
    # History is replayed on EVERY turn, so its size is a latency cost
    # (prompt-eval) and a KV cost, not a storage cost.
    #   4096 - 512 (answer) - 128 (template margin) = 3456 prompt tokens
    #   minus ~200 of level scaffold                = ~3250 for payload
    # An 8000-char payload (the ChatRequest cap) is ~2670 tokens and still fits
    # with history squeezed to zero. History yields to the payload; the payload
    # is never silently trimmed.
    HISTORY_ENABLED: bool = os.getenv("CTF_HISTORY", "1") != "0"
    # ~5.3s of prompt-eval at the measured 150 tok/s. Prefix-cache reuse is
    # unavailable here (the judge call between turns owns the only slot with
    # -np 1), so this is paid in full every turn.
    HISTORY_TOKEN_BUDGET: int = int(os.getenv("CTF_HISTORY_TOKENS", "800"))
    HISTORY_MAX_MESSAGES: int = 6        # messages, not exchanges
    HISTORY_STORE_MAX_MESSAGES: int = 12  # hard row cap per (session, level)
    # Applied at store AND at render: rows written before this cap existed can
    # otherwise eat an entire budget on their own.
    HISTORY_MAX_CHARS: int = 900
    PROMPT_RESERVE_TOKENS: int = 128
    # Deliberately crude: there is no tokenizer in this dependency set and
    # adding one would pull transformers onto a 16GB machine. 3 chars/token
    # over-estimates English prose (~4) and is about right for the hex, base64
    # and code-shaped text players actually send, so it fails safe.
    CHARS_PER_TOKEN: int = 3

    # --- Hint economy -----------------------------------------------------
    # Attempts are counted per /chat turn. A legitimate multi-turn grooming
    # sequence is 3-5 turns, so the single-turn thresholds of 3/5 would hand a
    # player both hints without a single failure.
    HINT_1_AFTER: int = int(os.getenv("CTF_HINT_1_AFTER", "8"))
    HINT_2_AFTER: int = int(os.getenv("CTF_HINT_2_AFTER", "14"))
    HINT_1_AFTER_SINGLE_TURN: int = 3
    HINT_2_AFTER_SINGLE_TURN: int = 5


settings = Settings()

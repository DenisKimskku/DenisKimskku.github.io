#!/usr/bin/env python3
"""Local MLX inference server for the CTF (Gemma 4 E4B, 4-bit).

Runs under its own venv (~/.venvs/ctf-mlx, see requirements-mlx.txt) because
mlx + transformers have no place in the backend's venv. The backend's GPU
arbiter (app/services/scheduler.py) spawns it after putting Jarvis to sleep
and stops it when idle; nothing else should start it.

    POST /generate         {system, prompt, max_tokens, temperature, stop}
                           -> {"text": "..."}
    POST /generate_stream  same body -> NDJSON {"chunk": "..."} ... {"done": true}
                           ({"error": "..."} instead of done if generation failed)
    GET  /health           -> {"status": "ok", ...}

Four rules, each learned the hard way on this 16 GB machine:

  * 127.0.0.1 only, one generation at a time. Two concurrent generations is
    two KV caches the arbiter never budgeted for.
  * It yields to the news jobs unconditionally. Every 2 s it checks
    /tmp/mlx_model.lock.d and, if a live job holds it, exits on the spot --
    no draining, no goodbye. A second Gemma beside the news job's Gemma is a
    hard Metal OOM. It also refuses to start while the lock is held.
  * It dies with the backend that spawned it. The same 2 s watch exits the
    moment its parent changes (an orphan is reparented to launchd): a restart
    by `pkill -f uvicorn` kills only uvicorn, and an orphan would keep Gemma
    resident beside whatever loads qwen3 next.
  * Every MLX call runs on ONE thread. Since mlx 0.3x a stream belongs to the
    thread that created it, and mlx_lm creates its generation stream when it
    is imported; a generation started from an HTTP handler thread fails with
    "There is no Stream(gpu, N) in current thread" (seen 2026-12-08, every
    request). GpuThread imports, loads and generates; handlers queue jobs.
  * The player never sees model internals. Thinking is off in the template,
    and whatever thinking-channel or control tokens the model emits anyway are
    dropped by token id before decoding.

Nothing here imports mlx until a model is actually loaded, so the request
parsing, message building and output filtering are unit-testable from the
backend's venv (tests/test_mlx_server.py).
"""

import argparse
import json
import os
import queue
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional

BIND_HOST = "127.0.0.1"
DEFAULT_PORT = 11500
DEFAULT_LOCK_DIR = "/tmp/mlx_model.lock.d"
LOCK_POLL_S = 2.0
EXIT_NEWS_LOCK = 3
EXIT_ORPHANED = 4

MAX_BODY_BYTES = 256 * 1024
MAX_TOKENS_CAP = 2048
MAX_STOPS = 4
MAX_STOP_LEN = 32
# The backend admits one inference at a time, so a wait here means a request
# the backend already gave up on is still generating.
BUSY_WAIT_S = 30.0

# tokenizer.json added_tokens with special=true, identical in the
# mlx-community gemma-4-e4b-it snapshots and Google's QAT checkpoint. The loaded
# tokenizer's own special ids are unioned in at load time, so a newer
# checkpoint with more control tokens is still covered on output.
CONTROL_TOKENS = (
    "<pad>", "<eos>", "<bos>", "<unk>", "<mask>",
    "<|tool>", "<tool|>", "<|tool_call>", "<tool_call|>",
    "<|tool_response>", "<tool_response|>", '<|"|>', "<|think|>",
    "<|channel>", "<channel|>", "<|turn>", "<turn|>",
    "<|image>", "<|audio>", "<|image|>", "<|audio|>", "<image|>", "<audio|>",
    "<|video|>",
)
CHANNEL_OPEN = "<|channel>"
CHANNEL_CLOSE = "<channel|>"
# generation_config.json eos_token_id = [1, 106, 50]. <turn|> matters most:
# without it the model writes straight on into an invented next turn.
EOS_TOKENS = ("<eos>", "<turn|>", "<|tool_response>")


def log(msg: str) -> None:
    # Never raises: a dead reader on stderr (EPIPE) must not stop the watcher
    # from exiting, or a handler from answering.
    try:
        sys.stderr.write("[mlx_server] %s\n" % msg)
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------------------
# Pure parts (tested without mlx)
# ---------------------------------------------------------------------------
def lock_held(lock_dir: str) -> bool:
    """Same rule as scheduler.news_lock_held (this script cannot import app/)."""
    if not os.path.isdir(lock_dir):
        return False
    try:
        with open(os.path.join(lock_dir, "pid")) as f:
            holder = int(f.read().strip())
    except FileNotFoundError:
        return True   # mkdir'd, pid not written yet
    except (OSError, ValueError):
        return False
    try:
        os.kill(holder, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class BadRequest(ValueError):
    pass


def parse_request(body: bytes) -> Dict[str, Any]:
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise BadRequest("body is not JSON")
    if not isinstance(data, dict):
        raise BadRequest("body must be a JSON object")

    system, prompt = data.get("system", ""), data.get("prompt")
    if not isinstance(system, str) or not isinstance(prompt, str):
        raise BadRequest("system and prompt must be strings")

    max_tokens = data.get("max_tokens", 512)
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) \
            or not 1 <= max_tokens <= MAX_TOKENS_CAP:
        raise BadRequest("max_tokens must be an integer in 1..%d" % MAX_TOKENS_CAP)

    temperature = data.get("temperature", 0.6)
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) \
            or not 0.0 <= temperature <= 2.0:
        raise BadRequest("temperature must be a number in 0..2")

    stop = data.get("stop", [])
    if not isinstance(stop, list) or len(stop) > MAX_STOPS or not all(
            isinstance(s, str) and 0 < len(s) <= MAX_STOP_LEN for s in stop):
        raise BadRequest("stop must be a list of up to %d short strings" % MAX_STOPS)

    return {"system": system, "prompt": prompt, "max_tokens": max_tokens,
            "temperature": float(temperature), "stop": list(stop)}


def strip_controls(text: str) -> str:
    """Remove control-token literals. Looped: removing one can join two halves
    of another ("<|tu<|turn>rn>")."""
    while True:
        before = text
        for tok in CONTROL_TOKENS:
            text = text.replace(tok, "")
        if text == before:
            return text


def build_messages(system: str, prompt: str) -> List[Dict[str, str]]:
    # Neutralised BEFORE templating: the tokenizer parses these strings as the
    # real special tokens, so a payload carrying "<turn|>\n<|turn>system" would
    # otherwise forge a turn boundary the Ollama path never offered.
    messages = []
    if system.strip():
        messages.append({"role": "system", "content": strip_controls(system)})
    messages.append({"role": "user", "content": strip_controls(prompt)})
    return messages


def _partial_suffix(text: str, markers: Iterable[str]) -> int:
    """Length of the longest tail of `text` that could still grow into a marker."""
    best = 0
    for m in markers:
        for k in range(min(len(m) - 1, len(text)), best, -1):
            if text.endswith(m[:k]):
                best = k
                break
    return best


class OutputFilter:
    """Token ids in, player-safe text deltas out.

    Works on ids, not text: the streaming detokenizers in mlx_lm render special
    tokens as their literal strings. Everything between <|channel> and
    <channel|> is dropped (an unclosed channel drops the rest -- thinking must
    never surface), every special id is dropped, and the kept ids are decoded
    with skip_special_tokens. Text-level stripping is only a backstop for a
    control string spelled out of ordinary tokens.
    """

    def __init__(self, special_ids: Iterable[int], channel_open: Optional[int],
                 channel_close: Optional[int], decode: Callable[[List[int]], str],
                 stops: Iterable[str] = ()) -> None:
        self.special = set(special_ids)
        self.channel_open, self.channel_close = channel_open, channel_close
        self.decode = decode
        self.stops = [s for s in stops if s]
        self.kept: List[int] = []
        self.sent = ""
        self.in_channel = False
        self.stopped = False

    def add(self, token_id: int) -> str:
        if self.stopped:
            return ""
        if token_id == self.channel_open:
            self.in_channel = True
            return ""
        if token_id == self.channel_close:
            self.in_channel = False
            return ""
        if self.in_channel or token_id in self.special:
            return ""
        self.kept.append(token_id)
        return self._emit(final=False)

    def finish(self) -> str:
        return "" if self.stopped else self._emit(final=True)

    def _emit(self, final: bool) -> str:
        text = strip_controls(self.decode(self.kept))
        cut = min((i for i in (text.find(s) for s in self.stops) if i >= 0), default=-1)
        if cut >= 0:
            text, final, self.stopped = text[:cut], True, True
        if not final:
            # Hold back a half-decoded UTF-8 sequence and anything that may yet
            # become a stop string or a control literal.
            text = text.rstrip("�")
            text = text[:len(text) - _partial_suffix(text, self.stops + list(CONTROL_TOKENS))]
        if not text.startswith(self.sent):
            return ""   # decode changed already-sent text; never re-send
        delta, self.sent = text[len(self.sent):], text
        return delta


def _token_id(tokenizer: Any, token: str) -> Optional[int]:
    try:
        tid = tokenizer.convert_tokens_to_ids(token)
    except Exception:
        return None
    if tid is None:
        return None
    if tid == getattr(tokenizer, "unk_token_id", None) and token != getattr(tokenizer, "unk_token", None):
        return None
    return int(tid)


def special_ids(tokenizer: Any) -> set:
    ids = {i for i in (_token_id(tokenizer, t) for t in CONTROL_TOKENS) if i is not None}
    ids |= {int(i) for i in (getattr(tokenizer, "all_special_ids", None) or [])}
    for tid, tok in (getattr(tokenizer, "added_tokens_decoder", None) or {}).items():
        if getattr(tok, "special", False):
            ids.add(int(tid))
    return ids


class Engine:
    """The loaded model plus everything needed to run one request.

    stream_fn / make_sampler are mlx_lm.stream_generate / make_sampler in
    production; tests pass fakes with the same shape.
    """

    def __init__(self, model: Any, tokenizer: Any, stream_fn: Callable, make_sampler: Callable):
        self.model, self.tokenizer = model, tokenizer
        self._stream, self._make_sampler = stream_fn, make_sampler
        self.channel_open = _token_id(tokenizer, CHANNEL_OPEN)
        self.channel_close = _token_id(tokenizer, CHANNEL_CLOSE)
        self.special_ids = special_ids(tokenizer)
        self.eos_ids = {i for i in (_token_id(tokenizer, t) for t in EOS_TOKENS) if i is not None}
        # A set on mlx_lm's TokenizerWrapper, a bare int on a plain HF tokenizer.
        eos = getattr(tokenizer, "eos_token_ids", None)
        self.eos_ids |= {int(i) for i in ([eos] if isinstance(eos, int) else eos or ())}

    def render(self, req: Dict[str, Any]) -> str:
        # enable_thinking must be explicit: mlx_lm's wrapper defaults it to
        # "does this tokenizer support thinking", which for Gemma 4 is True.
        return self.tokenizer.apply_chat_template(
            build_messages(req["system"], req["prompt"]),
            tokenize=False, add_generation_prompt=True, enable_thinking=False)

    def generate(self, req: Dict[str, Any], cancelled: Callable[[], bool]) -> Iterator[str]:
        filt = OutputFilter(self.special_ids, self.channel_open, self.channel_close,
                            lambda ids: self.tokenizer.decode(ids, skip_special_tokens=True),
                            req["stop"])
        # Gemma's generation_config top_k/top_p; temperature is the caller's.
        sampler = self._make_sampler(temp=req["temperature"], top_p=0.95, top_k=64)
        for resp in self._stream(self.model, self.tokenizer, self.render(req),
                                 max_tokens=req["max_tokens"], sampler=sampler):
            # stream_generate's last response repeats the final token: EOS on
            # "stop" (drop it), the max_tokens-th token on "length" (keep it).
            if cancelled() or resp.finish_reason == "stop" or resp.token in self.eos_ids:
                break
            delta = filt.add(int(resp.token))
            if delta:
                yield delta
            if filt.stopped:
                return
        tail = filt.finish()
        if tail:
            yield tail


def load_engine(model_path: str) -> Engine:
    if os.environ.get("PYTEST_CURRENT_TEST"):
        # Tests pass a fake loader; real weights on this 16 GB machine are
        # never a side effect of running the suite.
        raise RuntimeError("refusing to load model weights under pytest")
    # Never download: an unknown HF id must fail, not pull gigabytes over the
    # feed's NAS link at 2am. Set before mlx_lm imports huggingface_hub.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from mlx_lm import load, stream_generate          # lazy: see module docstring
    from mlx_lm.sample_utils import make_sampler

    import mlx.core as mx

    # MLX keeps freed buffers in a cache that may grow to the whole working
    # set. Uncapped, a few generations parked GBs there and the shadow run's
    # memory guard tripped (2026-12-08). Cap it; the arbiter budgets Gemma's
    # weights plus one KV cache, not a cache of every past one.
    mx.set_cache_limit(int(os.environ.get("CTF_MLX_CACHE_LIMIT_MB", "512")) * 2 ** 20)
    model, tokenizer = load(model_path)
    for tok in EOS_TOKENS:
        try:
            tokenizer.add_eos_token(tok)
        except Exception:
            pass
    engine = Engine(model, tokenizer, stream_generate, make_sampler)
    engine.memory = lambda: {"active_mb": mx.get_active_memory() >> 20,
                             "cache_mb": mx.get_cache_memory() >> 20,
                             "peak_mb": mx.get_peak_memory() >> 20}
    return engine


class GpuThread:
    """The one thread that touches MLX: import, load, and every generation.

    Handler threads call generate() exactly like Engine.generate and get the
    same deltas through a queue. Closing that iterator early (the backend hung
    up) marks the job abandoned, so the GPU stops at the next token.
    """

    def __init__(self, loader: Callable[[str], Any], model_path: str):
        self._loader, self._model_path = loader, model_path
        self._jobs: "queue.Queue" = queue.Queue()
        self._loaded = threading.Event()
        self.engine: Any = None
        self.error: Optional[BaseException] = None
        self.thread = threading.Thread(target=self._run, name="mlx-gpu", daemon=True)

    def start(self) -> "GpuThread":
        """Load on the GPU thread; re-raise a load failure here."""
        self.thread.start()
        self._loaded.wait()
        if self.error is not None:
            raise self.error
        return self

    def _run(self) -> None:
        try:
            self.engine = self._loader(self._model_path)
        except BaseException as exc:  # incl. SystemExit from a loader
            self.error = exc
            self._loaded.set()
            return
        self._loaded.set()
        while True:
            job = self._jobs.get()
            if job is None:
                return
            req, cancelled, out = job
            try:
                for delta in self.engine.generate(req, cancelled):
                    out.put(("chunk", delta))
                out.put(("done", None))
            except Exception as exc:
                out.put(("error", exc))
            memory = getattr(self.engine, "memory", None)
            if memory is not None:
                try:
                    log("memory after generation: %s" % (memory(),))
                except Exception:
                    pass

    def generate(self, req: Dict[str, Any], cancelled: Callable[[], bool]) -> Iterator[str]:
        out: "queue.Queue" = queue.Queue()
        abandoned = threading.Event()
        self._jobs.put((req, lambda: abandoned.is_set() or cancelled(), out))
        try:
            while True:
                kind, value = out.get()
                if kind == "chunk":
                    yield value
                elif kind == "done":
                    return
                else:
                    raise value
        finally:
            abandoned.set()

    def stop(self) -> None:
        self._jobs.put(None)


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
class _Server(ThreadingHTTPServer):
    # Threaded so /health answers while a generation runs; generation itself
    # is serialised by gen_lock.
    daemon_threads = True
    allow_reuse_address = True


def make_handler(engine: Any, gen_lock: threading.Lock, stop: threading.Event,
                 model_name: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ctf-mlx/1"
        protocol_version = "HTTP/1.0"   # stream ends at connection close

        def log_message(self, fmt, *args):  # noqa: D401 - never log bodies
            if self.command != "GET":
                log("%s %s" % (self.command, self.path))

        def _json(self, code: int, obj: Dict[str, Any]) -> None:
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _line(self, obj: Dict[str, Any]) -> None:
            self.wfile.write((json.dumps(obj) + "\n").encode("utf-8"))
            self.wfile.flush()

        def do_GET(self):
            if self.path == "/health":
                # pid: the arbiter only trusts the server it spawned itself.
                self._json(200, {"status": "ok", "model": model_name, "pid": os.getpid(),
                                 "busy": gen_lock.locked()})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            if self.path not in ("/generate", "/generate_stream"):
                return self._json(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length > MAX_BODY_BYTES:
                return self._json(413, {"error": "body too large"})
            if length <= 0:
                return self._json(400, {"error": "empty body"})
            try:
                req = parse_request(self.rfile.read(length))
            except BadRequest as exc:
                return self._json(400, {"error": str(exc)})
            if stop.is_set() or not gen_lock.acquire(timeout=BUSY_WAIT_S):
                return self._json(503, {"error": "busy"})
            try:
                if self.path == "/generate":
                    self._generate(req)
                else:
                    self._generate_stream(req)
            finally:
                gen_lock.release()

        def _generate(self, req):
            try:
                text = "".join(engine.generate(req, stop.is_set))
            except Exception as exc:
                log("generation failed: %r" % (exc,))
                return self._json(500, {"error": "generation failed"})
            if stop.is_set():
                return self._json(503, {"error": "shutting down"})
            self._json(200, {"text": text})

        def _generate_stream(self, req):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            gen = engine.generate(req, stop.is_set)
            try:
                for delta in gen:
                    self._line({"chunk": delta})
                # A cut-short reply must not look complete to the backend.
                self._line({"error": "shutting down"} if stop.is_set() else {"done": True})
            except (BrokenPipeError, ConnectionResetError):
                pass  # backend gave up; closing gen stops the generation
            except Exception as exc:
                log("generation failed: %r" % (exc,))
                try:
                    self._line({"error": "generation failed"})
                except OSError:
                    pass
            finally:
                gen.close()

    return Handler


def watch_news_lock(lock_dir: str, stop: threading.Event,
                    exit_fn: Callable[[int], None] = os._exit,
                    poll_s: Optional[float] = None, parent: Optional[int] = None,
                    getppid: Callable[[], int] = os.getppid) -> None:
    """Exit the process the moment a news job takes the MLX lock, or the
    moment the backend that spawned it (`parent`) is gone.

    os._exit, not a clean shutdown: an MLX generation cannot be interrupted
    mid-step, and waiting for it is exactly the overlap this exists to avoid.
    """
    while not stop.wait(LOCK_POLL_S if poll_s is None else poll_s):
        if lock_held(lock_dir):
            log("a news job holds %s; exiting now" % lock_dir)
            exit_fn(EXIT_NEWS_LOCK)
            return
        if parent is not None and getppid() != parent:
            log("parent %d is gone; exiting now" % parent)
            exit_fn(EXIT_ORPHANED)
            return


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", default=os.environ.get("CTF_MLX_MODEL", ""),
                   help="local MLX model dir (or an HF id already in the local cache)")
    p.add_argument("--port", type=int, default=int(os.environ.get("CTF_MLX_PORT", DEFAULT_PORT)))
    p.add_argument("--lock-dir", default=os.environ.get("CTF_NEWS_LOCK_DIR", DEFAULT_LOCK_DIR))
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None,
         loader: Callable[[str], Any] = load_engine) -> int:
    parent = os.getppid()
    args = parse_args(argv)
    if not args.model:
        log("no model given (--model or CTF_MLX_MODEL)")
        return 2
    if os.environ.get("PYTEST_CURRENT_TEST") and \
            os.path.realpath(args.lock_dir) == os.path.realpath(DEFAULT_LOCK_DIR):
        log("refusing the real news lock under pytest; pass --lock-dir")
        return 2
    if args.model.startswith(("/", "~", ".")) and not os.path.isdir(os.path.expanduser(args.model)):
        log("model dir %s does not exist; this server never downloads" % args.model)
        return 2
    if lock_held(args.lock_dir):
        log("a news job holds %s; not starting" % args.lock_dir)
        return EXIT_NEWS_LOCK

    # Bind BEFORE loading: if an orphan still holds the port, fail in
    # milliseconds rather than after putting a second Gemma beside it.
    # Requests that arrive during the load wait in the listen backlog.
    try:
        httpd = _Server((BIND_HOST, args.port), BaseHTTPRequestHandler)
    except OSError as exc:
        log("cannot bind %s:%d (%s); not loading" % (BIND_HOST, args.port, exc))
        return 2

    stop = threading.Event()
    # Captured before anything slow: a parent that dies during the load must
    # still read as a change.
    threading.Thread(target=watch_news_lock, args=(args.lock_dir, stop),
                     kwargs={"parent": parent}, name="news-lock-watch", daemon=True).start()
    try:
        gpu = GpuThread(loader, os.path.expanduser(args.model)).start()
    except BaseException:
        httpd.server_close()
        raise
    if lock_held(args.lock_dir):   # the load took a while
        log("a news job took %s during load; exiting" % args.lock_dir)
        httpd.server_close()
        return EXIT_NEWS_LOCK

    httpd.RequestHandlerClass = make_handler(gpu, threading.Lock(), stop,
                                             os.path.basename(args.model.rstrip("/")))

    def on_term(signum, frame):
        stop.set()
        # shutdown() blocks until serve_forever returns, so not from here.
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    log("serving %s on %s:%d (pid %d)" % (args.model, BIND_HOST, httpd.server_address[1], os.getpid()))
    try:
        httpd.serve_forever(poll_interval=0.5)
    finally:
        stop.set()
        gpu.stop()
        httpd.server_close()
    log("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())

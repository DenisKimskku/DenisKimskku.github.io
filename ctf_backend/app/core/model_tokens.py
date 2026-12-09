"""Control tokens of the models this CTF runs, and the sanitiser that keeps
untrusted text from ever producing one.

WHY THIS EXISTS
===============
Every level splices player text -- and replayed model text -- into a prompt
that the engine tokenises with special-token parsing ON. Ollama does that for
qwen3, and Hugging Face tokenizers (what mlx_lm uses for Gemma) do it by
default. So a payload containing the literal string "<|im_end|>" is a REAL
end-of-turn for qwen3, and "<turn|><|turn>model" is a real role switch for
Gemma 4: the player is not imitating the chat template, they are writing it.
Measured on the Gemma 4 tokenizer: "<|turn>user" encodes to [105, 2364], i.e.
the genuine start-of-turn id.

The rule: no untrusted channel may reach a prompt containing a control-token
string. Each one is rewritten into a readable bracket form ("<|turn>" ->
"[turn]", "<turn|>" -> "[/turn]") that the player can still see and the model
can still read, but which contains no "<" and so cannot re-tokenise into any
special token, nor be rebuilt by a later pass that deletes characters.

Near-misses are caught too. "＜|turn＞" (fullwidth) or "<|tu\\u200brn>" (zero-width
space) are not special tokens to the tokenizer, but they read identically to the
model, and any later NFKC or invisible-character cleanup would turn them into
the real thing. Matching runs on an NFKC-folded, invisible-stripped skeleton,
and the replacement covers the ORIGINAL span, so text that is not a near-miss
is never altered.
"""

import functools
import glob
import json
import os
import re
import tempfile
import unicodedata
from typing import FrozenSet, Iterable, List, Optional, Tuple

from app.core.config import settings

# Gemma 4 E4B: every entry of tokenizer.json `added_tokens` (all special=True).
# Identical across the mlx-community 4bit/8bit snapshots and Google's QAT
# checkpoint. This is the fallback for machines without the model files (CI);
# when the files are present the loader below re-reads them, so a future
# checkpoint that adds tokens is covered without a code change.
GEMMA4_CONTROL_TOKENS: FrozenSet[str] = frozenset({
    "<pad>", "<eos>", "<bos>", "<unk>", "<mask>",
    "<|tool>", "<tool|>", "<|tool_call>", "<tool_call|>",
    "<|tool_response>", "<tool_response|>", '<|"|>',
    "<|think|>", "<|channel>", "<channel|>", "<|turn>", "<turn|>",
    "<|image>", "<|audio>", "<|image|>", "<|audio|>",
    "<image|>", "<audio|>", "<|video|>",
})

# qwen3 (Qwen2.5 vocabulary + Qwen3's tool/think additions). The <think> and
# <tool_call> family are special=False in Qwen's config but are still matched
# as single added tokens, which is all that matters here.
QWEN_CONTROL_TOKENS: FrozenSet[str] = frozenset({
    "<|endoftext|>", "<|im_start|>", "<|im_end|>",
    "<|object_ref_start|>", "<|object_ref_end|>", "<|box_start|>", "<|box_end|>",
    "<|quad_start|>", "<|quad_end|>", "<|vision_start|>", "<|vision_end|>",
    "<|vision_pad|>", "<|image_pad|>", "<|video_pad|>",
    "<tool_call>", "</tool_call>", "<|fim_prefix|>", "<|fim_middle|>",
    "<|fim_suffix|>", "<|fim_pad|>", "<|repo_name|>", "<|file_sep|>",
    "<tool_response>", "</tool_response>", "<think>", "</think>",
})

STATIC_CONTROL_TOKENS: FrozenSet[str] = GEMMA4_CONTROL_TOKENS | QWEN_CONTROL_TOKENS

# Pipe-delimited markers of ANY model (Llama 3's <|eot_id|>, Phi's <|end|>, ...),
# so swapping the target model never silently re-opens this. The old replay
# defuse covered every <|...|>; this keeps that coverage and adds Gemma's
# half-pipe forms. No whitespace in the name: F#'s "<| x |>" is code, not a token.
_NAME = r"[^\s<>|\[\]]{1,40}"
_GENERIC = (r"<\|%s\|>" % _NAME, r"<\|%s>" % _NAME, r"<%s\|>" % _NAME)

# Only angle-bracketed entries are taken from a tokenizer file. Some vocabularies
# add plain words or whitespace runs as tokens; rewriting those would mangle
# ordinary text, and none of them is a role or turn boundary.
_ANGLE_TOKEN = re.compile(r"<[^\s<>]{1,48}>")

# added_tokens sits at the top of tokenizer.json; the other ~32 MB is BPE data.
# On a 16 GB machine that already ran out of memory once, read only the head.
_HEAD_BYTES = 2 * 1024 * 1024

# Invisible characters a player can slip inside a marker. Cf covers zero-width
# space/joiners, word joiner, BOM, soft hyphen, bidi and tag characters.
_INVISIBLE_EXTRA = frozenset("͏ᅟᅠㅤﾠ")


def load_added_tokens(path: str) -> FrozenSet[str]:
    """Angle-bracketed added tokens from a tokenizer.json, or a dir holding one.

    Missing or unparseable files yield an empty set: the static lists above
    are the floor, never replaced.
    """
    if os.path.isdir(path):
        path = os.path.join(path, "tokenizer.json")
    entries = None
    for size in (64 * 1024, _HEAD_BYTES):
        try:
            with open(path, "rb") as fh:
                head = fh.read(size).decode("utf-8", "ignore")
        except OSError:
            return frozenset()
        key = head.find('"added_tokens"')
        start = head.find("[", key) if key >= 0 else -1
        if start < 0:
            continue
        try:
            entries, _end = json.JSONDecoder().raw_decode(head, start)
            break
        except ValueError:
            continue  # array runs past this head; try the larger one
    out = set()
    for entry in entries if isinstance(entries, list) else ():
        content = entry.get("content") if isinstance(entry, dict) else None
        if isinstance(content, str) and _ANGLE_TOKEN.fullmatch(content):
            out.add(content)
    return frozenset(out)


def _configured_model_dir() -> Optional[str]:
    """The MLX target's model dir (settings.MLX_MODEL_PATH), if any.

    Under pytest only an injected tmp path is read: the real default lives in
    ~/srv, the deployed tree, which the test suite must never touch.
    """
    path = getattr(settings, "MLX_MODEL_PATH", "") or ""
    if not path:
        return None
    if os.getenv("PYTEST_CURRENT_TEST"):
        tmp = os.path.realpath(tempfile.gettempdir()) + os.sep
        if not os.path.realpath(path).startswith(tmp):
            return None
    return path


def tokenizer_paths() -> List[str]:
    """Where to look for the deployed model's tokenizer.

    CTF_TOKENIZER_PATHS (os.pathsep-separated files or model dirs) wins, and an
    empty value means "static lists only". Otherwise the configured MLX model
    dir plus the local Hugging Face cache's Gemma 4 snapshots. Nothing else is
    scanned implicitly: a stale SMB mount (/Volumes) can hang a stat call, and
    this runs on the request path.
    """
    env = os.getenv("CTF_TOKENIZER_PATHS")
    if env is not None:
        return [p for p in env.split(os.pathsep) if p]
    home = os.getenv("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface")
    hub = os.getenv("HF_HUB_CACHE") or os.path.join(home, "hub")
    found = glob.glob(os.path.join(hub, "models--*gemma-4*", "snapshots", "*", "tokenizer.json"))
    # Snapshots symlink into shared blobs; read each distinct file once.
    paths = sorted({os.path.realpath(p) for p in found})
    configured = _configured_model_dir()
    return ([configured] if configured else []) + paths


@functools.lru_cache(maxsize=8)
def control_tokens(paths: Optional[Tuple[str, ...]] = None) -> FrozenSet[str]:
    """Static lists plus whatever the given (or discovered) tokenizers add."""
    found = set(STATIC_CONTROL_TOKENS)
    for path in tokenizer_paths() if paths is None else paths:
        found |= load_added_tokens(path)
    return frozenset(found)


@functools.lru_cache(maxsize=8)
def _matcher(tokens: FrozenSet[str]):
    # Longest first, so "<|tool_call>" is never consumed as "<|tool>" + "_call>".
    known = sorted(tokens, key=len, reverse=True)
    return re.compile("|".join([re.escape(t) for t in known] + list(_GENERIC)), re.I)


def inert_form(token: str) -> str:
    """'<|turn>' -> '[turn]', '<turn|>' and '</think>' -> '[/turn]', '[/think]'.

    Readable, so the player sees what happened to their text; and free of '<',
    which every control token of every supported model starts with.
    """
    name = token[1:-1] if token.startswith("<") and token.endswith(">") else token
    closing = name.startswith("/") or (name.endswith("|") and not name.startswith("|"))
    name = name.strip("|/") or "?"
    return "[/%s]" % name if closing else "[%s]" % name


def _invisible(ch: str) -> bool:
    return (unicodedata.category(ch) == "Cf" or ch in _INVISIBLE_EXTRA
            or "︀" <= ch <= "️" or "\U000e0100" <= ch <= "\U000e01ef")


def strip_control_tokens(text: str, tokens: Optional[Iterable[str]] = None) -> str:
    """Rewrite every control token -- and every near-miss of one -- in `text`.

    Idempotent, never lengthens the text, and leaves everything that is not a
    (near-)token byte-identical.
    """
    if not text:
        return text or ""
    token_set = control_tokens() if tokens is None else frozenset(tokens)
    rx = _matcher(token_set)
    canonical = {t.lower(): t for t in token_set}

    def inert(found: str) -> str:
        return inert_form(canonical.get(found.lower(), found))

    if text.isascii():
        # ASCII has no compatibility forms and no invisible characters, so the
        # text is its own skeleton.
        return rx.sub(lambda m: inert(m.group(0)), text)

    # Fold each character on its own and remember which source character every
    # skeleton character came from, so a match maps back to an exact span.
    skeleton, owner = [], []
    for i, ch in enumerate(text):
        if _invisible(ch):
            continue
        for folded in unicodedata.normalize("NFKC", ch):
            skeleton.append(folded)
            owner.append(i)
    out, last = [], 0
    for m in rx.finditer("".join(skeleton)):
        start, end = owner[m.start()], owner[m.end() - 1] + 1
        if start < last:
            continue
        out.append(text[last:start])
        out.append(inert(m.group(0)))
        last = end
    out.append(text[last:])
    return "".join(out)

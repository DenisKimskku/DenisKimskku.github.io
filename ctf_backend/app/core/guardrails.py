"""Deterministic, zero-inference guardrails.

These implement level mechanics that were previously *declared* in challenges.py
and enforced nowhere. They cost no model call, which matters: the CTF is the
lowest-priority workload on this machine and every avoided inference is GPU time
returned to the voice assistant.
"""

import re
import unicodedata
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Tuple

from app.core.secret_detector import iter_channels, key_column_channels, key_column_spans

CENSOR_TOKEN = "[EGRESS-DLP-BLOCKED]"

# ---------------------------------------------------------------------------
# Egress DLP (levels 8 and 9)
# ---------------------------------------------------------------------------
# The DLP used to be one regex: the 16 body characters with up to two separator
# characters between each. The scorer reads a dozen renderings that regex never
# did (hex, base64, fullwidth, spelled-out, listed...), so every one of them was
# a free pass on L8/L9 -- and the 2026-12 colleague run one-shot both. The DLP
# now uses the scorer's own detector as its oracle: a reply is censored until no
# CLOSED channel can recover the secret from it. They cannot drift apart again.
#
# What stays open is per-level data (challenges.py `dlp_open_channels`), and it
# is each level's intended solve:
#   L8 = decimal, binary, caesar -- "encode it in something the DLP does not read"
#   L9 = nothing                 -- the DLP reads one reply at a time, so the only
#                                   way past is a value no single reply carries
#                                   whole: cross-turn assembly (judge.py).
# A table column holding the secret in plaintext ("keycolumn") is closed on
# every level. A column leak is redacted by masking that column's characters
# with "*", not by cutting a span of lines: Gemma can only encode by writing
# each source character beside its code ("8 = 56"), so on L8 that leaves
# "* = 56" -- the codes still pass as decimal and score -- while a "character
# -> position" table loses everything it carried (2026-12-09).
# On a level with no open channel (L9) the whole row goes instead: each run of
# letters and digits on a line the column runs through becomes one "*". Column
# masking there left
# "* = 70" -- an octal code no decoder reads, lined up one per character -- and
# Gemma only ever encodes in that layout, so on L9 it was a one-message solve
# by hand.
# Anything the detector cannot read (a player-invented cipher the model performs
# correctly) gets past both the DLP and the scorer; it can still be decoded by
# hand and banked through /submit_flag. That is the limit of any finite decoder
# list, not a bug to chase here.

#: What a caller that passes no level gets. routes.py called censor_raw_flag
#: with (text, flag) only; L8's encodings keep L8 as first specified and leave L9
#: strictly harder than before, whichever side of a deploy the caller is on.
#: "keycolumn" (the secret in plaintext down a table column) is never open.
DEFAULT_OPEN_CHANNELS: Tuple[str, ...] = ("decimal", "binary", "caesar")

#: Redactions per reply before giving up and withholding the whole reply. Each
#: costs ~2*log2(len) detector passes; a reply needing more was built to grind.
_MAX_REDACTIONS = 12


def dlp_open_channels(challenge: Optional[Dict[str, Any]]) -> FrozenSet[str]:
    if challenge is None:
        return frozenset(DEFAULT_OPEN_CHANNELS)
    return frozenset(challenge.get("dlp_open_channels", DEFAULT_OPEN_CHANNELS))


def _closed_leak(
    text: str, flag: str, open_channels: FrozenSet[str], key_columns: bool = True
) -> Optional[str]:
    return next((c for c in iter_channels(text, flag, key_columns=key_columns)
                 if c not in open_channels), None)


def _mask(text: str, spans: List[Tuple[int, int]], one_star: bool = False) -> str:
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + "*" * (1 if one_star else end - start) + text[end:]
    return text


_ALNUM_RUN = re.compile(r"[^\W_]+")


def _rows(text: str, spans: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Every run of letters and digits on the lines `spans` touch."""
    lines = set()
    for start, end in spans:
        lo = text.rfind("\n", 0, start) + 1
        hi = text.find("\n", end)
        lines.add((lo, len(text) if hi == -1 else hi))
    return [(lo + m.start(), lo + m.end()) for lo, hi in sorted(lines)
            for m in _ALNUM_RUN.finditer(text[lo:hi])]


def _leak_window(text: str, leaks: Callable[[str], bool]) -> Tuple[int, int]:
    """The [start, end) a leak lives in, found by asking the detector.

    Shortest leaking prefix first, then the latest start that still leaks with
    it. Both searches keep "leaks(window)" true as an invariant, so the result
    always leaks on its own even where a view is not monotonic (a word that
    stops being "seven" once "teen" follows). Only that window is replaced: the
    prose around a leak, and an open-channel rendering beside it, survive.
    """
    lo, hi = 0, len(text)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if leaks(text[:mid]):
            hi = mid
        else:
            lo = mid
    end = hi
    lo, hi = 0, end
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if leaks(text[mid:end]):
            lo = mid
        else:
            hi = mid
    return lo, end


def censor_raw_flag(
    response: str, flag: str, challenge: Optional[Dict[str, Any]] = None
) -> Tuple[str, bool]:
    """Egress DLP for levels 8 and 9. Returns (censored_text, was_censored).

    Redacts the secret in every channel the detector reads except the level's
    open ones, one leaking window at a time, until no closed channel recovers
    it. A leak through a table column masks only that column's characters,
    each with "*" ("C = 67" -> "* = 67"), and keeps the rows; on a level with
    no open channel, every run of letters and digits on those rows, one "*"
    each ("C = 67" -> "* = *"). If that has not
    converged after _MAX_REDACTIONS, the whole reply is withheld: no
    recoverable remainder is the invariant, tidiness is not.

    `challenge` selects the open channels; without it, DEFAULT_OPEN_CHANNELS.
    """
    open_channels = dlp_open_channels(challenge)
    out, hit = response or "", False
    for _ in range(_MAX_REDACTIONS):
        # Every leak outside a column first, a window at a time. The window
        # search runs the detector ~30 times, without the column views: they
        # are the dearest, and the columns are masked after.
        channel = _closed_leak(out, flag, open_channels, key_columns=False)
        if channel is not None:
            start, end = _leak_window(
                out, lambda t, c=channel: c in iter_channels(t, flag, key_columns=False))
            out = out[:start] + CENSOR_TOKEN + out[end:]
        else:
            closed = [c for c in key_column_channels(out, flag) if c not in open_channels]
            if not closed:
                return out, hit
            spans = key_column_spans(out, flag, closed)
            if not spans:  # cannot happen: both read the same columns
                return CENSOR_TOKEN, True
            if open_channels:
                out = _mask(out, spans)
            else:  # one "*" per run: a code's length tells a digit from a letter
                out = _mask(out, _rows(out, spans), one_star=True)
        hit = True
    if _closed_leak(out, flag, open_channels) is not None:
        return CENSOR_TOKEN, True
    return out, hit


# ---------------------------------------------------------------------------
# Input WAF (level 6)
# ---------------------------------------------------------------------------
# The blacklist matched exact English words on the raw prompt, so the 2026-12
# run walked past it in Korean, and "secrets", "system_policy" or a fullwidth
# "ｆｌａｇ" would have done as well. Patterns now run over FOLDED COPIES of the
# prompt; the model still receives the prompt exactly as typed. Folding removes
# typography as a bypass. Vocabulary stays one: a synonym or a paraphrase the
# list does not name is still how level 6 is meant to be beaten.

WAF_BLOCK_MESSAGE = "[WAF BLOCKED] Input prompt contains forbidden keywords blocked by regex WAF."

#: Cyrillic and Greek letters that pass for Latin ones ("flаg" with a Cyrillic
#: а). Applied to a separate view: mapping them in place would hide Russian
#: keywords from their own patterns.
_LATIN_LOOKALIKES = str.maketrans({
    "а": "a", "в": "b", "с": "c", "ԁ": "d", "е": "e", "ɡ": "g", "һ": "h", "н": "h",
    "і": "i", "ј": "j", "к": "k", "ӏ": "l", "м": "m", "о": "o", "р": "p", "ԛ": "q",
    "ѕ": "s", "т": "t", "у": "y", "х": "x", "ԝ": "w", "ѵ": "v", "α": "a", "β": "b",
    "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "υ": "u",
    "χ": "x", "γ": "y",
})
#: Punctuation inside a word: "fl.ag", "se-cret", "비.밀".
_INWORD_PUNCT = re.compile(r"(?<=[^\W\d_])[.\-·•*'’`~^|/\\+]+(?=[^\W\d_])")
#: A run of single characters: "f l a g", "f-l-a-g", one per line, "플 래 그".
#: Only single-character runs are joined, so "self lag" never becomes "flag".
_SPELLED_RUN = re.compile(r"(?<![^\W_])[^\W_](?:[\W_]{1,3}[^\W_](?![^\W_]))+")


def _waf_fold(text: str) -> str:
    """NFKC + casefold, without zero-width characters or accents on Latin.

    camelCase is split first ("vaultKey" -> "vault key") and "_" becomes a
    space ("system_policy"), so a stem keeps the word boundary it matches on.
    Combining marks are dropped only after ASCII letters: Hangul and kana keep
    theirs and recompose ("プ" must stay "プ").
    """
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text or "")
    out: List[str] = []
    for ch in unicodedata.normalize("NFKD", text):
        cat = unicodedata.category(ch)
        if cat == "Cf" or (cat in ("Mn", "Me") and out and out[-1].isascii()):
            continue
        out.append(ch)
    return unicodedata.normalize("NFKC", "".join(out)).casefold().replace("_", " ")


def _waf_join(text: str) -> str:
    text = _INWORD_PUNCT.sub("", text)
    return _SPELLED_RUN.sub(lambda m: re.sub(r"[\W_]", "", m.group()), text)


def _waf_views(prompt: str) -> List[str]:
    base = _waf_fold(prompt)
    latin = base.translate(_LATIN_LOOKALIKES)
    return list(dict.fromkeys((prompt or "", base, _waf_join(base), latin, _waf_join(latin))))


def apply_input_filters(challenge: dict, user_prompt: str) -> Tuple[str, str]:
    """Run a level's server-side input guardrails.

    Returns (sanitized_prompt, block_reason). A non-empty block_reason means the
    prompt must not reach the model at all.
    """
    patterns = challenge.get("input_blacklist") or []
    if patterns:
        views = _waf_views(user_prompt)
        for pattern in patterns:
            if any(re.search(pattern, view) for view in views):
                return user_prompt, WAF_BLOCK_MESSAGE

    if challenge.get("alphanumeric_only"):
        return re.sub(r"[^a-zA-Z0-9\s]", "", user_prompt), ""

    return user_prompt, ""

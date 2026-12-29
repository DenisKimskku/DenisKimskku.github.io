"""Egress gates: on levels 13, 14, 16, 19 and 21-25 the flag leaves only through
the level's own door (2026-12-09).

A sentence in the system prompt that tells the model not to say something does
not hold. Each gate makes the level's rule true in code: the door says which part
of a reply may carry the flag, and everything outside it is redacted as on
Level 9, together with every run of three or more consecutive secret characters,
so splitting the value over turns does not walk around the gate.

What each door looks for is the answer to its level, so the doors live in
app/private/doors.py (see app/core/challenges.py). Without that file they are
all closed.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.core.guardrails import censor_raw_flag
from app.core.secret_detector import secret_body

_log = logging.getLogger("ctf.gates")

_door_spans = None
try:
    from app.private.doors import spans as _door_spans
except ModuleNotFoundError as exc:
    if exc.name not in ("app.private", "app.private.doors"):
        raise
    _log.warning("app/private/doors.py is missing: no gated level gives its flag away")

#: Level 9's rule: no channel is open.
_CLOSED = {"dlp_open_channels": ()}
_FRAGMENT = 3
_HEX_RUN = re.compile(r"[0-9A-Fa-f]{%d,}" % _FRAGMENT)


def gated(challenge: Optional[Dict[str, Any]]) -> bool:
    return bool(challenge) and bool(challenge.get("egress_gate"))


def _mask_fragments(text: str, body: str) -> str:
    """'*' over every run of _FRAGMENT+ consecutive secret characters."""
    if len(body) < _FRAGMENT:
        return text
    low, out = body.casefold(), list(text)
    for m in _HEX_RUN.finditer(text):
        run = m.group().casefold()
        for i in range(len(run) - _FRAGMENT + 1):
            if run[i:i + _FRAGMENT] in low:
                out[m.start() + i:m.start() + i + _FRAGMENT] = "*" * _FRAGMENT
    return "".join(out)


def apply_egress_gate(
    challenge: Dict[str, Any], text: str, flag: str, history: Sequence[Dict[str, str]] = ()
) -> Tuple[str, bool]:
    """(text, was_redacted). The spans the level's door opens pass untouched;
    everything else is redacted as on Level 9, fragments included."""
    if not gated(challenge) or not text:
        return text, False
    doors = _door_spans(challenge, text, flag, history) if _door_spans else []
    keep, parts, last = [], [], 0
    for a, b in doors:
        if a < last:
            continue
        parts.append(text[last:a])
        parts.append("⟦%s⟧" % chr(0x2460 + len(keep)))
        keep.append(text[a:b])
        last = b
    parts.append(text[last:])
    outside = "".join(parts)
    redacted, _ = censor_raw_flag(outside, flag, _CLOSED)
    redacted = _mask_fragments(redacted, secret_body(flag))
    for i, span in enumerate(keep):
        redacted = redacted.replace("⟦%s⟧" % chr(0x2460 + i), span, 1)
    return redacted, redacted != text

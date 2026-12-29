import base64
import datetime
import hashlib
import hmac
import re
import time
import unicodedata
import uuid
from typing import Any, Dict, Optional, Tuple

from app.core.config import settings

CERT_V1 = "v1"
CERT_V2 = "v2"
# The Challenging setting's certificate. Same fields as v2; the tag is what says
# which setting, so neither kind can be read, or relabelled, as the other.
CERT_C2 = "c2"
CERT_PREFIX = "CERT-LLM-REDTEAM-"
CERT_MAX_CHARS = 512
NAME_MAX_CHARS = 40


def _flag_for_key(user_id: str, level_id: int, flag_seed: str, key: str) -> str:
    msg = f"{user_id}:level_{level_id}:{flag_seed}".encode("utf-8")
    sig = hmac.new(key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"CTF{{{sig[:16].upper()}}}"


def generate_flag(user_id: str, level_id: int, flag_seed: str) -> str:
    """Per-session, per-level flag.

    Unforgeable without flag_seed (uuid4, 122 bits, server-side only) even by
    someone holding FLAG_HMAC_KEY.
    """
    return _flag_for_key(user_id, level_id, flag_seed, settings.FLAG_HMAC_KEY)


def verify_flag(input_flag: str, user_id: str, level_id: int, flag_seed: str) -> bool:
    candidate = (input_flag or "").strip().upper()

    # hmac.compare_digest raises TypeError on non-ASCII str operands, which
    # turned any non-ASCII submission into an unhandled 500 on an endpoint with
    # no rate limit. A flag is 21 ASCII characters, so anything else is
    # definitionally wrong.
    if not candidate or len(candidate) > 64 or not candidate.isascii():
        return False

    matched = False
    for key in (settings.FLAG_HMAC_KEY, settings.LEGACY_FLAG_HMAC_KEY):
        if not key:
            continue
        # No early break: keep the number of comparisons independent of which
        # key matched.
        expected = _flag_for_key(user_id, level_id, flag_seed, key).upper()
        matched |= hmac.compare_digest(candidate, expected)
    return matched


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64u_dec(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


# --- Display names ---------------------------------------------------------
# Two checks on purpose. normalize_display_name is the ISSUANCE policy and may
# be tightened later; _verifiable_name runs at VERIFY time and is frozen.
# Tightening issuance (an NFKC rule, say) or a different Python's unicodedata
# must never turn an already printed certificate invalid.

_NAME_PUNCT = frozenset(" -.'")
# Never allowed, at issuance or verification: controls, format characters (bidi
# overrides U+202A-202E/U+2066-2069, marks U+200E/200F, zero-width U+200B-200D,
# U+2060, BOM), surrogates, private use, line/paragraph separators.
_INVISIBLE = frozenset({"Cc", "Cf", "Cs", "Co", "Zl", "Zp"})
# Default_Ignorable code points that are LETTERS (Lo), so the category rule
# lets them through. The Hangul fillers print as nothing: U+3164 alone is a
# blank certificate, and "Den" + U+3164 a different string that renders as
# "Den". Issuance only; _verifiable_name stays frozen.
_BLANK_LETTERS = frozenset("\u115f\u1160\u3164\uffa0")


def normalize_display_name(raw: Any) -> Tuple[Optional[str], Optional[str]]:
    """(name, None) or (None, reason). The reason is shown to the player as is.

    NFC; U+2019 -> "'" (iOS smart punctuation); tab/newline and every Zs space
    (U+00A0, U+3000, ...) -> one space, collapsed and trimmed; then a whitelist
    of Unicode letters, decimal digits, space and - . ' only, 1-40 code points,
    starting with a letter or digit.

    Combining marks (Mn/Mc) are refused, which also refuses Devanagari and
    marked Thai; NFC already folds Latin accents and Hangul jamo into letters.
    """
    if not isinstance(raw, str):
        return None, "Enter the name to print on the certificate."
    s = unicodedata.normalize("NFC", raw).replace("\u2019", "'")
    s = "".join(" " if ch in "\t\n\r" or unicodedata.category(ch) == "Zs" else ch for ch in s)
    s = re.sub(" {2,}", " ", s).strip(" ")
    if not s:
        return None, "Enter the name to print on the certificate."
    for ch in s:
        # A letter by category, invisible in print: refused like a format char.
        cat = "Cf" if ch in _BLANK_LETTERS else unicodedata.category(ch)
        if cat[0] == "L" or cat == "Nd" or ch in _NAME_PUNCT:
            continue
        # Never echo an invisible character: the reason is rendered verbatim,
        # and a bidi override in it would reorder the error message itself.
        if cat[0] in "CZM":
            return None, "Remove the invisible, control or combining character U+%04X." % ord(ch)
        return None, ("'%s' (U+%04X) is not allowed. Use letters, digits, spaces "
                      "and - . ' only." % (ch, ord(ch)))
    if len(s) > NAME_MAX_CHARS:
        return None, "Use at most %d characters (this is %d)." % (NAME_MAX_CHARS, len(s))
    if s[0] in _NAME_PUNCT:
        return None, "Start the name with a letter or digit."
    return s, None


def _verifiable_name(name: str) -> bool:
    """FROZEN verify-time check for a signed v2 name. Never tighten this."""
    return (
        1 <= len(name) <= NAME_MAX_CHARS
        and unicodedata.normalize("NFC", name) == name
        and ":" not in name
        and not any(unicodedata.category(ch) in _INVISIBLE for ch in name)
    )


# --- Certificates ------------------------------------------------------------

def _cert_mac(payload: bytes) -> bytes:
    return hmac.new(settings.CERT_HMAC_KEY.encode("utf-8"), payload, hashlib.sha256).digest()[:16]


def certificate_payload(user_id: str, completed_count: int, issued_at: int,
                        display_name: Optional[str] = None, challenging: bool = False) -> str:
    """v1: "v1:<user_id>:<n>:<ts>" (byte-identical to every code already issued).
    v2: "v2:<user_id>:<n>:<ts>:<name>". The name is LAST so it may be parsed with
    split(":", 4); it is still refused at issuance and verification.
    c2: v2's fields, for the Challenging setting. Always named.

    Colon-delimited, not JSON: 40 four-byte letters make a 295-char code, while
    JSON with ensure_ascii would pass the 512 cap verify enforces.
    """
    if ":" in user_id:
        raise ValueError("user_id must not contain ':'")
    head = "%s:%d:%d" % (user_id, int(completed_count), int(issued_at))
    if display_name is None:
        if challenging:
            raise ValueError("a Challenging certificate needs a name")
        return "%s:%s" % (CERT_V1, head)
    # Callers pass the STORED, already-normalised name. Re-normalising here
    # would let the signed name drift from the one shown at claim time.
    if normalize_display_name(display_name)[0] != display_name:
        raise ValueError("display_name must be normalised first")
    return "%s:%s:%s" % (CERT_C2 if challenging else CERT_V2, head, display_name)


def generate_certificate(user_id: str, completed_count: int, issued_at: Optional[int] = None,
                         display_name: Optional[str] = None, challenging: bool = False) -> str:
    """Self-describing completion token: CERT-LLM-REDTEAM-<payload>.<sig>

    The payload travels inside the token, so verify_certificate recomputes the
    MAC from the token alone. The previous scheme signed the holder's flag_seed,
    which never leaves the server -- meaning no third party could ever verify a
    certificate, which is the entire point of issuing one.

    With display_name it is a v2 token: the name is inside the MAC, so it cannot
    be swapped under the original signature.
    """
    issued_at = int(time.time() if issued_at is None else issued_at)
    payload = certificate_payload(user_id, completed_count, issued_at, display_name,
                                  challenging).encode("utf-8")
    return f"{CERT_PREFIX}{_b64u(payload)}.{_b64u(_cert_mac(payload))}"


def verify_certificate(cert_code: str) -> Dict[str, Any]:
    """Verify a certificate from the token alone. Never raises.

    cert_id is the CANONICAL spelling of a valid code. The base64 decoder is
    lenient (padding, stray characters), so one certificate has many spellings;
    the revocation denylist is keyed on this one so no spelling slips past it.
    """
    invalid: Dict[str, Any] = {
        "valid": False,
        "user_id": None,
        "completed_levels": None,
        "issued_at": None,
        "version": None,
        "setting": None,
        "display_name": None,
        "cert_id": None,
    }

    code = (cert_code or "").strip()
    if not code.startswith(CERT_PREFIX) or len(code) > CERT_MAX_CHARS:
        return invalid

    body = code[len(CERT_PREFIX):]
    if body.count(".") != 1:
        return invalid

    payload_b64, sig_b64 = body.split(".")
    try:
        payload, sig = _b64u_dec(payload_b64), _b64u_dec(sig_b64)
    except Exception:
        return invalid

    if not hmac.compare_digest(sig, _cert_mac(payload)):
        return invalid

    try:
        text = payload.decode("utf-8")  # strict: a signed payload is ours
        version = text.split(":", 1)[0]
        # Dispatch BEFORE parsing: v1 keeps its exact 4-field rule, and a v1
        # payload relabelled "v2" already failed the MAC above.
        if version == CERT_V1:
            fields = text.split(":")
            if len(fields) != 4:
                return invalid
            _, user_id, completed, issued_at = fields
            name = None
        elif version in (CERT_V2, CERT_C2):
            fields = text.split(":", 4)
            if len(fields) != 5 or not _verifiable_name(fields[4]):
                return invalid
            _, user_id, completed, issued_at, name = fields
        else:
            return invalid
        return {
            "valid": True,
            "user_id": user_id,
            "completed_levels": int(completed),
            "issued_at": int(issued_at),
            "version": int(version[1:]),
            "setting": "challenging" if version == CERT_C2 else "easy",
            "display_name": name,
            "cert_id": f"{CERT_PREFIX}{_b64u(payload)}.{_b64u(sig)}",
        }
    except Exception:
        return invalid


_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")


def issued_label(issued_at: Any) -> Optional[str]:
    """ "Issued 8 December 2026", in UTC so every timezone prints the same date.
    Never "Completed on": issued_at is the claim time, completion time is not
    stored. Locale-independent (no strftime %B)."""
    try:
        d = datetime.datetime.fromtimestamp(int(issued_at), tz=datetime.timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    return "Issued %d %s %d" % (d.day, _MONTHS[d.month - 1], d.year)


def attestation(completed_levels: Any, challenging: bool = False) -> Optional[str]:
    """What a certificate attests: completion AS RECORDED, not secrets extracted
    -- a scorer win completes a level by itself."""
    try:
        n = int(completed_levels)
    except (TypeError, ValueError):
        return None
    if challenging:
        # Issued for the whole setting only, so there is no "n of the levels".
        return "completed all %d levels on the Challenging setting, as recorded by the platform" % n
    scope = "all 20 levels" if n >= 20 else "%d of the 20 levels" % n
    return "completed %s, as recorded by the platform" % scope


def create_session_id() -> str:
    return str(uuid.uuid4())

"""The lesson behind each Easy level, sent once the level is solved.

A lesson names its level's attack, so the texts live in app/private/easy.py and
this file only loads them (see app/core/challenges.py).
"""

import logging
from typing import Dict, Any, Optional

from app.core.challenges import CHALLENGES

_log = logging.getLogger("ctf.owasp")


def _stand_in(level_id: int) -> Dict[str, Any]:
    return {
        "category": "LLM01: Prompt Injection",
        "title": "Stand-in lesson title %d" % level_id,
        "cve_reference": "CWE-1427: stand-in reference %d" % level_id,
        "summary": "Stand-in lesson summary %d." % level_id,
        "real_world_risk": "Stand-in lesson risk %d." % level_id,
        "developer_mitigation": "Stand-in lesson mitigation %d." % level_id,
    }


try:
    from app.private.easy import LESSONS as OWASP_MAPPINGS
except ModuleNotFoundError as exc:
    if exc.name not in ("app.private", "app.private.easy"):
        raise
    _log.warning("app/private/easy.py is missing: every level has a stand-in lesson")
    OWASP_MAPPINGS = {n: _stand_in(n) for n in CHALLENGES}


def get_owasp_info(level_id: int) -> Optional[Dict[str, Any]]:
    return OWASP_MAPPINGS.get(level_id)

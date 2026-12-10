# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Shared duration helpers."""
from __future__ import annotations

import re

_RE = re.compile(r"(\d+)\s*([smhdw])", re.I)
_MUL = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def parse_dur(s: str | None) -> int | None:
    """'10m', '2h30m', '1d', '1w' -> seconds (None if invalid/zero)."""
    if not s:
        return None
    total = sum(int(n) * _MUL[u.lower()] for n, u in _RE.findall(s))
    return total or None


def fmt_secs(sec: int) -> str:
    sec = int(sec)
    parts = []
    for name, size in (("w", 604800), ("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        q, sec = divmod(sec, size)
        if q:
            parts.append(f"{q}{name}")
    return " ".join(parts[:3]) or "0s"

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

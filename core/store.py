# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""Tiny JSON persistence layer (atomic writes)."""
from __future__ import annotations

import json
import os
import threading


class Store:
    def __init__(self, path: str = "data/store.json"):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._lock = threading.Lock()
        try:
            with open(path, "r", encoding="utf-8") as f:
                self.data: dict = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.data = {}

    def ns(self, name: str) -> dict:
        return self.data.setdefault(name, {})

    def guild(self, gid: int) -> dict:
        return self.ns("guilds").setdefault(str(gid), {})

    def noprefix(self) -> dict:
        d = self.ns("noprefix")
        d.setdefault("users", [])
        d.setdefault("guilds", [])
        return d

    def save(self) -> None:
        with self._lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=1)
            os.replace(tmp, self.path)

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

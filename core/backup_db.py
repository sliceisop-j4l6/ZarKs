# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

"""SQLite storage for server backups and public templates.

Data blobs are zlib-compressed JSON. Summary counts live in their own columns so
listing never needs to decompress anything.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
import zlib


def _pack(data: dict) -> bytes:
    return zlib.compress(json.dumps(data).encode("utf-8"), 6)


def _unpack(blob: bytes) -> dict:
    return json.loads(zlib.decompress(blob).decode("utf-8"))


def _counts(data: dict) -> tuple[int, int, int]:
    return len(data.get("roles", [])), len(data.get("channels", [])), len(data.get("emojis", []))


class BackupDB:
    def __init__(self, path: str = "data/backups.db"):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path = path
        with self._conn() as c:
            c.execute(
                """CREATE TABLE IF NOT EXISTS backups (
                    id TEXT PRIMARY KEY,
                    owner_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    guild_name TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    roles INTEGER NOT NULL,
                    channels INTEGER NOT NULL,
                    emojis INTEGER NOT NULL,
                    data BLOB NOT NULL
                )"""
            )
            c.execute(
                """CREATE TABLE IF NOT EXISTS templates (
                    id TEXT PRIMARY KEY,
                    owner_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    guild_name TEXT NOT NULL,
                    name TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    roles INTEGER NOT NULL,
                    channels INTEGER NOT NULL,
                    emojis INTEGER NOT NULL,
                    data BLOB NOT NULL
                )"""
            )

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def _new_id(self, table: str, c: sqlite3.Connection) -> str:
        while True:
            i = secrets.token_hex(4)
            if not c.execute(f"SELECT 1 FROM {table} WHERE id=?", (i,)).fetchone():
                return i

    # ---------------- backups ----------------
    def create_backup(self, owner_id: int, guild_id: int, guild_name: str, data: dict) -> str:
        r, ch, em = _counts(data)
        with self._conn() as c:
            bid = self._new_id("backups", c)
            c.execute(
                "INSERT INTO backups VALUES (?,?,?,?,?,?,?,?,?)",
                (bid, owner_id, guild_id, guild_name, int(time.time()), r, ch, em, _pack(data)),
            )
        return bid

    def get_backup(self, backup_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute(
                "SELECT id, owner_id, guild_id, guild_name, created_at, data FROM backups WHERE id=?",
                (backup_id.strip().lower(),),
            ).fetchone()
        if not row:
            return None
        return {"id": row[0], "owner_id": row[1], "guild_id": row[2], "guild_name": row[3],
                "created_at": row[4], "data": _unpack(row[5])}

    def list_backups(self, owner_id: int, guild_id: int, limit: int = 40) -> list[dict]:
        """Backups the user made OR that were made from this guild."""
        with self._conn() as c:
            rows = c.execute(
                """SELECT id, owner_id, guild_id, guild_name, created_at, roles, channels, emojis
                   FROM backups WHERE owner_id=? OR guild_id=?
                   ORDER BY created_at DESC LIMIT ?""",
                (owner_id, guild_id, limit),
            ).fetchall()
        return [{"id": r[0], "owner_id": r[1], "guild_id": r[2], "guild_name": r[3],
                 "created_at": r[4], "roles": r[5], "channels": r[6], "emojis": r[7]} for r in rows]

    def count_backups(self, owner_id: int) -> int:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM backups WHERE owner_id=?", (owner_id,)).fetchone()[0]

    def delete_backup(self, backup_id: str, owner_id: int, guild_id: int) -> bool:
        with self._conn() as c:
            cur = c.execute(
                "DELETE FROM backups WHERE id=? AND (owner_id=? OR guild_id=?)",
                (backup_id.strip().lower(), owner_id, guild_id),
            )
        return cur.rowcount > 0

    # ---------------- templates ----------------
    def create_template(self, owner_id: int, guild_id: int, guild_name: str, name: str, data: dict) -> str:
        r, ch, em = _counts(data)
        with self._conn() as c:
            tid = self._new_id("templates", c)
            c.execute(
                "INSERT INTO templates VALUES (?,?,?,?,?,?,?,?,?,?)",
                (tid, owner_id, guild_id, guild_name, name[:80], int(time.time()), r, ch, em, _pack(data)),
            )
        return tid

    def get_template(self, template_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute(
                "SELECT id, owner_id, guild_id, guild_name, name, created_at, data FROM templates WHERE id=?",
                (template_id.strip().lower(),),
            ).fetchone()
        if not row:
            return None
        return {"id": row[0], "owner_id": row[1], "guild_id": row[2], "guild_name": row[3],
                "name": row[4], "created_at": row[5], "data": _unpack(row[6])}

    def list_templates(self, query: str = "", limit: int = 25) -> list[dict]:
        q = f"%{query.strip().lower()}%"
        with self._conn() as c:
            rows = c.execute(
                """SELECT id, owner_id, guild_id, guild_name, name, created_at, roles, channels, emojis
                   FROM templates WHERE lower(name) LIKE ? OR id LIKE ?
                   ORDER BY created_at DESC LIMIT ?""",
                (q, q, limit),
            ).fetchall()
        return [{"id": r[0], "owner_id": r[1], "guild_id": r[2], "guild_name": r[3], "name": r[4],
                 "created_at": r[5], "roles": r[6], "channels": r[7], "emojis": r[8]} for r in rows]

    def delete_template(self, template_id: str, owner_id: int, guild_id: int) -> bool:
        with self._conn() as c:
            cur = c.execute(
                "DELETE FROM templates WHERE id=? AND (owner_id=? OR guild_id=?)",
                (template_id.strip().lower(), owner_id, guild_id),
            )
        return cur.rowcount > 0

# /**
#  * Project: ZarKs
#  * Author: holdsworld (v e x o)
#  * Organization: FerenX Development
#  * GitHub: https://github.com/sliceisop-j4l6
#  * License: Custom
#  *
#  * © 2026 FerenX Development. All rights reserved.
#  */

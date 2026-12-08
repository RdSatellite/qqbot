# logger.py (sqlite.event_logger.logger) 定义事件日志的读写

import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from app.event import Event

from .codec import decode, encode
from .schema import EventStatus, ensure_schema
from .snapshot import SnapshotMixin


@dataclass(frozen=True)
class EventEntry:
    """日志中的一条事件及其当前状态"""

    event: Event
    status: EventStatus
    attempts: int
    created_at: float
    updated_at: float


class EventLogger(SnapshotMixin):
    """事件日志，即记录进入 Inbox 的 Events 和对它的改动"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self._lock = threading.Lock()

    @classmethod
    def open(cls, path: Path) -> "EventLogger":
        """打开或创建日志文件，完成 PRAGMA 与建表"""

        path.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA foreign_keys = ON")

        ensure_schema(conn)
        return cls(conn)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- Write --- #

    def append(self, event: Event) -> bool:
        """记录一条进入 Inbox 的事件；event_id 已存在时返回 False"""

        event_id, event_type, key, at, payload = encode(event)
        now = time.time()

        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                INSERT OR IGNORE INTO events
                    (event_id, type, key, at, payload,
                     status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
                """,
                (event_id, event_type, key, at, payload, now, now),
            )
            return cursor.rowcount == 1

    def change(
        self,
        event_id: str,
        change: str,
        *,
        status: EventStatus | None = None,
        attempts: int | None = None,
    ) -> None:
        """记录一次对事件的状态改动，并同步更新投影列"""

        now = time.time()

        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO event_changes (event_id, at, change) VALUES (?, ?, ?)",
                (event_id, now, change),
            )
            self._conn.execute(
                """
                UPDATE events
                SET status = COALESCE(?, status),
                    attempts = COALESCE(?, attempts),
                    updated_at = ?
                WHERE event_id = ?
                """,
                (status, attempts, now, event_id),
            )

    # --- Read --- #

    def get(self, event_id: str) -> EventEntry | None:
        """按 event_id 读取一条事件"""

        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM events WHERE event_id = ?", (event_id,)
            ).fetchone()

        return _entry_of(row) if row is not None else None

    def pending(self, limit: int | None = None) -> list[EventEntry]:
        """按 at 从早到晚返回尚未处理的事件"""

        sql = "SELECT * FROM events WHERE status = 'pending' ORDER BY at"
        params: tuple = ()

        if limit is not None:
            sql += " LIMIT ?"
            params = (limit,)

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()

        return [_entry_of(row) for row in rows]

    def changes(self, event_id: str) -> list[tuple[float, str]]:
        """按写入顺序返回某事件的全部改动"""

        with self._lock:
            rows = self._conn.execute(
                """
                SELECT at, change FROM event_changes
                WHERE event_id = ?
                ORDER BY id
                """,
                (event_id,),
            ).fetchall()

        return [(row["at"], row["change"]) for row in rows]


def _entry_of(row: sqlite3.Row) -> EventEntry:
    return EventEntry(
        event=decode(row["type"], row["payload"]),
        status=cast(EventStatus, row["status"]),
        attempts=row["attempts"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )

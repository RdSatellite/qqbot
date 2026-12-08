# snapshot.py (sqlite.event_logger.snapshot) 定义事件日志的快照压缩

import json
import sqlite3
import threading
import time
import zlib
from dataclasses import dataclass
from typing import cast

from app.event import Event

from .codec import decode
from .schema import EventStatus


@dataclass(frozen=True)
class Snapshot:
    """一条快照的元信息"""

    id: int
    created_at: float
    up_to_at: float
    event_count: int
    change_count: int


@dataclass(frozen=True)
class SnapshotEntry:
    """从快照恢复出的一条事件"""

    event: Event
    status: EventStatus
    attempts: int
    changes: list[tuple[float, str]]


class SnapshotMixin:
    """事件日志的快照压缩；与 EventLogger 共享连接与锁。"""

    _conn: sqlite3.Connection
    _lock: threading.Lock

    # --- Write --- #

    def snapshot(self, before: float) -> Snapshot | None:
        """压缩 at < before 的终态事件；没有可压缩事件时返回 None"""

        with self._lock, self._conn:
            rows = self._conn.execute(
                """
                SELECT * FROM events
                WHERE status IN ('done', 'failed') AND at < ?
                ORDER BY id
                """,
                (before,),
            ).fetchall()

            if not rows:
                return None

            event_ids = [row["event_id"] for row in rows]
            placeholders = ",".join("?" * len(event_ids))

            change_rows = self._conn.execute(
                f"""
                SELECT event_id, at, change FROM event_changes
                WHERE event_id IN ({placeholders})
                ORDER BY id
                """,
                event_ids,
            ).fetchall()

            changes: dict[str, list[list]] = {}
            for row in change_rows:
                changes.setdefault(row["event_id"], []).append(
                    [row["at"], row["change"]]
                )

            payload = json.dumps(
                {
                    "events": [dict(row) for row in rows],
                    "changes": changes,
                },
                ensure_ascii=False,
            ).encode("utf-8")

            now = time.time()
            up_to_at = max(row["at"] for row in rows)

            cursor = self._conn.execute(
                """
                INSERT INTO snapshots
                    (created_at, up_to_at, event_count, change_count, data)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    now,
                    up_to_at,
                    len(rows),
                    len(change_rows),
                    zlib.compress(payload, level=9),
                ),
            )

            self._conn.execute(
                f"DELETE FROM event_changes WHERE event_id IN ({placeholders})",
                event_ids,
            )
            self._conn.execute(
                f"DELETE FROM events WHERE event_id IN ({placeholders})",
                event_ids,
            )

            return Snapshot(
                id=cursor.lastrowid,
                created_at=now,
                up_to_at=up_to_at,
                event_count=len(rows),
                change_count=len(change_rows),
            )

    def prune_snapshots(self, keep: int) -> int:
        """只保留最新的 keep 条快照，返回删除数量"""

        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                DELETE FROM snapshots
                WHERE id NOT IN (
                    SELECT id FROM snapshots ORDER BY id DESC LIMIT ?
                )
                """,
                (keep,),
            )
            return cursor.rowcount

    # --- Read --- #

    def snapshots(self) -> list[Snapshot]:
        """按时间顺序列出快照元信息"""

        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, created_at, up_to_at, event_count, change_count
                FROM snapshots
                ORDER BY id
                """
            ).fetchall()

        return [Snapshot(**dict(row)) for row in rows]

    def load_snapshot(self, snapshot_id: int) -> list[SnapshotEntry]:
        """解压一条快照，恢复其中的事件与改动"""

        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM snapshots WHERE id = ?", (snapshot_id,)
            ).fetchone()

        if row is None:
            raise KeyError(snapshot_id)

        data = json.loads(zlib.decompress(row["data"]).decode("utf-8"))
        changes: dict[str, list[list]] = data["changes"]

        return [
            SnapshotEntry(
                event=decode(event_row["type"], event_row["payload"]),
                status=cast(EventStatus, event_row["status"]),
                attempts=event_row["attempts"],
                changes=[
                    (at, change)
                    for at, change in changes.get(event_row["event_id"], [])
                ],
            )
            for event_row in data["events"]
        ]

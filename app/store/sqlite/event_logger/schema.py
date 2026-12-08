# schema.py (sqlite.event_logger.schema) 定义事件日志的 sqlite schema

import sqlite3
from typing import Literal


type EventStatus = Literal["pending", "processing", "done", "failed"]
"""事件在日志中的处理状态"""


SCHEMA_VERSION = 2

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id    TEXT    NOT NULL UNIQUE,
    type        TEXT    NOT NULL,
    key         TEXT    NOT NULL,
    at          REAL    NOT NULL,
    payload     TEXT    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'pending',
    attempts    INTEGER NOT NULL DEFAULT 0,
    created_at  REAL    NOT NULL,
    updated_at  REAL    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_status_at
    ON events (status, at);

CREATE TABLE IF NOT EXISTS event_changes (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id  TEXT NOT NULL REFERENCES events(event_id),
    at        REAL NOT NULL,
    change    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_event_changes_event
    ON event_changes (event_id, id);

CREATE TABLE IF NOT EXISTS snapshots (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   REAL    NOT NULL,
    up_to_at     REAL    NOT NULL,   -- 被压缩事件的最大 at
    event_count  INTEGER NOT NULL,
    change_count INTEGER NOT NULL,
    data         BLOB    NOT NULL    -- zlib(JSON)
);
"""


def ensure_schema(conn: sqlite3.Connection) -> None:
    """创建缺失的表与索引，并记录 schema 版本"""

    conn.executescript(_SCHEMA)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()

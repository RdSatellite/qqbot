# lib.py (app.store.lib) 提供存储实例与持久化能力

from pathlib import Path

from sgllm.embed import BaseEmbeddingFunction
from sgllm.message import Role
from sgllm.store import KvStore

from app.event import MessageEvent

from .lancedb.client import LanceDBStore
from .lancedb.history_messages import (
    TABLE_NAME,
    HistoryMessage,
    HistoryMessageData,
)


def get_lancedb_store(path: Path) -> LanceDBStore:
    """
    获取指定路径下的 LanceDB 存储实例。

    实际数据目录为 ``<path>/.lancedb``，不存在时会自动创建。
    """
    return LanceDBStore.default(Path(path))


def persist_user(
    store: KvStore,
    embed: BaseEmbeddingFunction,
    event: MessageEvent,
) -> None:
    """持久化一条用户消息"""

    row = HistoryMessage(
        chat_scope=event.chat_scope,
        chat_id=event.chat_id,
        message_id=event.message_id or None,
        role=Role.USER,
        content=event.content,
        at=event.at,
        user_id=event.user_id or None,
        user_name=event.user_name,
        attachments=event.attachments,
    )
    _write_rows(store, embed, [row])


def persist_assistant(
    store: KvStore,
    embed: BaseEmbeddingFunction,
    *,
    chat_scope: str,
    chat_id: str,
    content: str,
    at: float,
    reply_to: str | None = None,
) -> None:
    """持久化一条已发送的 assistant 消息。"""

    row = HistoryMessage(
        chat_scope=chat_scope,
        chat_id=chat_id,
        message_id=None,
        role=Role.ASSISTANT,
        content=content,
        at=at,
        reply_to=reply_to,
    )
    _write_rows(store, embed, [row])


def _write_rows(
    store: KvStore,
    embed: BaseEmbeddingFunction,
    rows: list[HistoryMessage],
) -> None:
    if not rows:
        return

    vectors = embed([row.content for row in rows])
    for row, vector in zip(rows, vectors):
        row.vector = vector

    store.batch_set(
        TABLE_NAME,
        [HistoryMessageData(None, row) for row in rows],
    )

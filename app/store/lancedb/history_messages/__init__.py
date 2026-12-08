# package history_messages (app.store.lancedb.history_messages) 提供历史消息的存储层

from .data import HistoryMessage, HistoryMessageData
from .schema import (
    EMBED_DIM,
    HISTORY_MESSAGES_SCHEMA,
    TABLE_NAME,
    ensure_history_messages_table,
)

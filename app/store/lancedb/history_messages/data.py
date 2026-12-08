# data.py (app.store.lancedb.history_messages.data) 定义 history_messages 的存储数据

from dataclasses import asdict, dataclass, field
from typing import Any

from sgllm.message import Role
from sgllm.store import HybridData, Vector

from .schema import EMBED_DIM


@dataclass
class HistoryMessage:
    """一条历史消息的 payload。"""

    chat_scope: str
    chat_id: str
    message_id: str | None
    role: Role
    content: str
    at: float
    user_id: str | None = None
    user_name: str | None = None
    reply_to: str | None = None
    attachments: list[dict[str, Any]] = field(default_factory=list)

    # 嵌入向量只用于写入；不进入 payload JSON（由 vector 列单独保存）
    vector: Vector = field(default_factory=list, repr=False, compare=False)


@dataclass
class HistoryMessageData(HybridData[HistoryMessage]):
    """LanceDB 中的 history_messages 行。"""

    id: int | None
    payload: HistoryMessage

    # --- Impl VectorData --- #

    @classmethod
    def serialize_payload(cls, payload: HistoryMessage) -> dict[str, Any]:
        raw = asdict(payload)
        raw.pop("vector", None)     # 向量由 vector 列保存
        return raw

    @classmethod
    def deserialize_payload(cls, raw: dict[str, Any]) -> HistoryMessage:
        return HistoryMessage(
            **{
                **raw,
                # payload 中存的是普通字符串，读回时恢复为 sgllm.Role
                "role": Role(raw["role"]),
            }
        )

    @classmethod
    def get_vector(cls, payload: HistoryMessage) -> Vector:
        if len(payload.vector) != EMBED_DIM:
            raise ValueError(
                f"vector must have {EMBED_DIM} dims, got {len(payload.vector)}"
            )
        return payload.vector

    # --- Impl HasText --- #

    @classmethod
    def text_column(cls) -> str:
        return "text"

    @classmethod
    def get_text(cls, payload: HistoryMessage) -> str:
        return payload.content

    # --- Chat Meta --- #

    @classmethod
    def time_column(cls) -> str:
        return "time"

    @classmethod
    def get_time(cls, payload: HistoryMessage) -> float:
        """消息时间（epoch 秒，与 payload.at 一致）"""
        return payload.at

    @classmethod
    def chat_scope_column(cls) -> str:
        return "chat_scope"

    @classmethod
    def get_chat_scope(cls, payload: HistoryMessage) -> str:
        return payload.chat_scope

    @classmethod
    def chat_id_column(cls) -> str:
        return "chat_id"

    @classmethod
    def get_chat_id(cls, payload: HistoryMessage) -> str:
        return payload.chat_id

    @classmethod
    def user_id_column(cls) -> str:
        return "user_id"

    @classmethod
    def get_user_id(cls, payload: HistoryMessage) -> str | None:
        return payload.user_id

    @classmethod
    def user_name_column(cls) -> str:
        return "user_name"

    @classmethod
    def get_user_name(cls, payload: HistoryMessage) -> str | None:
        return payload.user_name

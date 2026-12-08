# message.py (event.message) 定义消息时间领域模型

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import ClassVar

from qqbot_agent_sdk import InboundEvent, parse_qq_timestamp

from .base import Event, EventType, Key
from app.qq.utils import speaker_of


@dataclass(frozen=True)
class MessageEvent(Event):
    """MessageEvent 表示收到消息的事件"""

    type: ClassVar[EventType] = "message"

    # chat
    chat_scope: str     # 会话范围 ( c2c | group | guild | dm )
    chat_id: str

    # message's sender (user)
    user_id: str
    user_name: str

    content: str

    message_id: str     # 平台消息id，用于被动回复

    _at: float          # 发送时间；通过 at property 暴露

    attachments: list[dict] = field(default_factory=list)   # 附件

    # --- Impl Event --- #

    @property
    def at(self) -> float:
        return self._at

    @property
    def key(self) -> Key:
        return (self.chat_id, self.chat_scope)

    @classmethod
    def event_type(cls) -> EventType:
        return cls.type

    @classmethod
    def from_sdk(cls, event: InboundEvent) -> "MessageEvent":
        """把 SDK 的 ``InboundEvent`` 转换为领域事件。"""

        return cls(
            chat_scope=event.chat_scope,
            chat_id=event.chat_id,
            user_id=event.user_id,
            user_name=speaker_of(event),
            content=event.content,
            message_id=event.message_id,
            _at=parse_qq_timestamp(event.timestamp).timestamp(),
            attachments=[asdict(item) for item in event.attachments],
        )

    @property
    def at_datetime(self) -> datetime:
        """本地时区的消息时间，用于拼接提示词前缀。"""

        return datetime.fromtimestamp(self.at).astimezone()

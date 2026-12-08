# message.py (app.qq.send.message) 定义一条待发送的 QQ 消息

import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class OutboundMessage:
    """一条待发送的消息"""

    chat_type: str
    chat_id: str
    content: str
    reply_to: Optional[str] = None
    at: float = field(default_factory=time.time)

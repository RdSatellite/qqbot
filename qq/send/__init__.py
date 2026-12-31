# package send (qq.send) 提供 QQ 消息的发送语义、出站队列与发送工具

from .message import OutboundMessage
from .outbox import Outbox


__all__ = [
    "OutboundMessage",
    "Outbox",
]

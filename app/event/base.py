# base.py (app.event.base) 定义 event package 的基础类型

from abc import ABC, abstractmethod
from typing import Hashable, Literal


type EventType = Literal["message", "reko_extract", "wait"]
"""逻辑事件类"""

type Key = Hashable
"""事件分发的 key；由具体事件派生，必须可哈希"""


class Event(ABC):
    """Event 是所有逻辑事件的基础类"""

    @classmethod
    @abstractmethod
    def event_type(cls) -> EventType:
        """事件类型"""
        ...

    @property
    @abstractmethod
    def at(self) -> float:
        """事件产生的时间"""

    @property
    @abstractmethod
    def key(self) -> Key:
        """事件的分发 key；同一会话的事件得到相同 key"""

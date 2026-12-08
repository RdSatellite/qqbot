# handler.py (event.handler) 定义事件处理器

from abc import abstractmethod
from typing import Protocol

from .base import Event


class EventHandler[E: Event](Protocol):
    """EventHandler 即事件处理器"""

    @classmethod
    @abstractmethod
    def event_cls(cls) -> type[E]:
        ...

    async def handle(self, event: E) -> None:
        """处理单个事件"""
        ...

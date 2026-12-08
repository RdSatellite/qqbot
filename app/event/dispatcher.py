# dispatcher.py (event.dispatcher) 定义事件调度器

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from .base import Event, EventType, Key
from .handler import EventHandler
from .inbox import Inbox


log = logging.getLogger("qqbot.event")

type Handler = EventHandler[Any]


class EventDispatcher:
    """分发 Inbox 中的事件"""

    def __init__(self) -> None:
        self._handlers: dict[EventType, Handler] = {}
        self._queues: dict[Key, asyncio.Queue[Event]] = {}
        self._workers: dict[Key, asyncio.Task[None]] = {}
        self._closed = False

    # --- Apis --- #

    def register(self, event_type: EventType, handler: Handler) -> None:
        """为事件类型注册 handler"""
        declared = handler.event_cls().event_type()
        if declared != event_type:
            raise ValueError(
                f"handler declares {declared!r}, but registered as {event_type!r}"
            )
        
        self._handlers[event_type] = handler

    async def run(self, inbox: Inbox) -> None:
        """持续从 Inbox 中取事件，并路由到对应会话队列"""

        while True:
            event = await inbox.get()

            try:
                self._dispatch(event)
            except Exception:
                # 单条事件无法分发时不终止 pump
                log.exception("Failed to dispatch event %s", event)

    async def close(self) -> None:
        """停止分发，丢弃正在排队的事件，并等待正在处理的事件结束"""

        if self._closed:
            return
        self._closed = True

        workers = list(self._workers.values())

        # 清空会话队列并放入哨兵
        for queue in self._queues.values():
            while not queue.empty():
                queue.get_nowait()
            queue.put_nowait(None)

        if workers:
            await asyncio.gather(*workers)

    # --- Internal --- #

    def _dispatch(self, event: Event) -> None:
        """将事件放入 key 对应的队列，在必要时创建 worker"""

        event_type = event.event_type()
        if event_type not in self._handlers:
            log.error("No handler for event type %r", event_type)
            return

        key = event.key

        queue = self._queues.get(key)
        if queue is None:
            queue = asyncio.Queue()
            self._queues[key] = queue
            self._workers[key] = asyncio.create_task(self._work(key, queue))

        queue.put_nowait(event)

    async def _work(self, key: Key, queue: asyncio.Queue[Event]) -> None:
        """串行处理某个 key 的事件，在队列为空时，注销自己"""
        
        while True:
            event = await queue.get()

            if event is None:       # 关闭哨兵：丢弃剩余事件并退出
                self._queues.pop(key, None)
                self._workers.pop(key, None)
                return

            try:
                await self._handlers[event.event_type()].handle(event)
            except asyncio.CancelledError:
                raise
            except Exception:
                # 单个事件失败时，保留此 worker
                log.exception("Event handling failed for key %r", key)

            if queue.empty():
                self._queues.pop(key, None)
                self._workers.pop(key, None)
                return

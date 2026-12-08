# inbox.py (app.event.inbox) 定义入站事件队列

import asyncio
import time
from dataclasses import dataclass

from .base import Event


@dataclass
class _Entry:
    """按 `at` 排序的入队条目；相同 `at` 不保证先后。"""

    at: float
    event: Event

    def __lt__(self, other: "_Entry") -> bool:
        return self.at < other.at


class Inbox:
    """入站事件队列，按 `at` 从早到晚取出"""

    def __init__(self) -> None:
        self._queue: asyncio.PriorityQueue[_Entry] = asyncio.PriorityQueue()

    def put(self, event: Event) -> None:
        """放入一条待处理事件，非阻塞"""
        self._queue.put_nowait(_Entry(event.at, event))

    async def get(self) -> Event:
        """取出 at 已到的最早一条，如果队头事件来自未来，就等待"""

        while True:
            entry = await self._queue.get()

            delay = entry.at - time.time()
            if delay <= 0:
                return entry.event

            try:
                other = await asyncio.wait_for(
                    self._queue.get(), timeout=delay
                )
            except TimeoutError:
                self._queue.put_nowait(entry)      # 已到点，放回后立即重新取
            else:
                self._queue.put_nowait(entry)      # 新事件到达：两者都放回，
                self._queue.put_nowait(other)      # 下一轮取 at 最小者
            continue

    def empty(self) -> bool:
        return self._queue.empty()

    def qsize(self) -> int:
        return self._queue.qsize()

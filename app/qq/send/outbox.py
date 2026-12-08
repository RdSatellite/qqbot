# outbox.py (app.qq.send.outbox) 定义出站消息队列

import itertools
import queue
from typing import Any, Optional

from .message import OutboundMessage


class Outbox:
    """
    出站消息队列，按 `at` 从早到晚取出。

    追加的递增序号作为相同 `at` 的 tiebreaker
    heapq 本身不稳定，利用 (at, seq) 让同一批消息保持入队顺序
    """

    def __init__(self) -> None:
        self._queue: "queue.PriorityQueue[tuple[float, int, OutboundMessage]]" = (
            queue.PriorityQueue()
        )
        self._seq = itertools.count()

    def put(self, message: OutboundMessage) -> None:
        """放入一条待发送消息"""
        self._queue.put((message.at, next(self._seq), message))

    def get(self, timeout: Optional[float] = None) -> OutboundMessage:
        """按 at 取出最早的一条；超时会抛 `queue.Empty`"""
        _at, _seq, message = self._queue.get(timeout=timeout)
        return message

    def task_done(self) -> None:
        """标记取出的消息已处理"""
        self._queue.task_done()

    def empty(self) -> bool:
        return self._queue.empty()

    def join(self) -> None:
        """等待所有已取出的消息被 `task_done`"""
        self._queue.join()

    # don't deepcopy

    def __deepcopy__(self, memo: dict[int, Any]) -> "Outbox":
        """Outbox 是共享资源，禁止深拷贝"""
        return self

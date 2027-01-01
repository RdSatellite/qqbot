# guard.py (core.concurrency) 定义简单的 Mutex Guard Pattern

from asyncio.locks import Lock
from copy import deepcopy
from types import TracebackType


class MutexGuard[T]:
    """受到互斥锁保护的数据"""

    def __init__(self, inner: T) -> None:
        """
        Args:
            inner: 被保护的数据，必须可以被 deepcopy
        """
        
        self._inner = inner
        self._lock = Lock()

        self._sync()

    def _sync(self) -> None:
        self._snapshot: T = deepcopy(self._inner)

    async def __aenter__(self) -> T:
        await self._lock.acquire()
        return self._inner

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            self._sync()
        finally:
            self._lock.release()

    def inspect(self) -> T:
        """获得被保护数据上一次提交时的快照"""
        return deepcopy(self._snapshot)

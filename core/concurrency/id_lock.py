# id_lock.py 定义 id 锁结构

from asyncio import Lock
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from .rc import Rc


type Id = str
type LockPool = dict[Id, Rc[Lock]]


class IdLockPool:
    
    def __init__(self) -> None:
        self._pool: LockPool = {}
        self._pool_lock = Lock()

    async def acquire(self, id: Id) -> Lock:
        async with self._pool_lock:
            rc = self._pool.get(id)
            if rc is None:
                rc = Rc(Lock())
                self._pool[id] = rc
            return await rc.get()

    async def release(self, id: Id) -> None:
        async with self._pool_lock:
            rc = self._pool.get(id)
            if rc is None:
                return
            remaining = await rc.drop()
            if remaining == 0:
                del self._pool[id]

    @asynccontextmanager
    async def lock(self, id: Id) -> AsyncIterator[Lock]:
        inner_lock = await self.acquire(id)
        try:
            async with inner_lock:
                yield inner_lock
        finally:
            await self.release(id)


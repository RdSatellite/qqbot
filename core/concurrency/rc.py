# rc.py 定义引用计数结构

import asyncio
from dataclasses import dataclass, field


@dataclass
class Rc[T]:
    _inner: T
    _cnt: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def get(self) -> T:
        async with self._lock:
            self._cnt += 1
        return self._inner
    
    async def drop(self) -> None:
        async with self._lock:
            self._cnt -= 1
            if self._cnt <= 0:
                self._cnt = 0

    async def get_ref_count(self) -> int:
        async with self._lock:
            return self._cnt

# manager.py (bot.agent) 管理中的 Agent 实例

import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from bot.chat import ChatInfo

from .base import ChatAgent


log = logging.getLogger("qqbot.agent")

type AgentKey = tuple[str, str]          # (chat_id, chat_scope)
type AgentFactory = Callable[[ChatInfo], Awaitable[ChatAgent]]


@dataclass
class AgentGuard:
    """AgentGuard 即 AgentManager 持有的单个会话的 Agent 与状态"""

    agent: ChatAgent
    chat_info: ChatInfo
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class AgentManager:
    """AgentManager 维护每个会话的 Agent 实例"""

    def __init__(self, factory: AgentFactory) -> None:
        self._factory = factory
        self._agents: dict[AgentKey, AgentGuard] = {}
        self._create_lock = asyncio.Lock()
        self._closed = False

    @asynccontextmanager
    async def acquire(
        self,
        key: AgentKey,
        *,
        reply_to: str | None = None,
    ) -> AsyncGenerator[ChatAgent]:
        """获取 key 对应的 Agent 实例"""

        guard = await self._guard(key)
        async with guard.lock:
            guard.chat_info.reply_to = reply_to
            yield guard.agent
    
    async def close(self) -> None:
        """停止全部 Agent，并拒绝后续的 acquire"""

        self._closed = True
        async with self._create_lock:
            guards = list(self._agents.values())
            self._agents.clear()
        await asyncio.gather(
            *(g.agent.close() for g in guards),
            return_exceptions=True,
        )
    
    # --- Internal --- #

    async def _guard(self, key: AgentKey) -> AgentGuard:
        """获取 key 对应的 AgentGuard，并在不存在时创建"""

        async with self._create_lock:
            if self._closed:
                raise RuntimeError("AgentManager is closed")
            guard = self._agents.get(key)
            if guard is None:
                chat_info = ChatInfo(
                    chat_scope=key[1],
                    chat_id=key[0],
                )
                agent = await self._create(chat_info)
                await agent.start()
                guard = AgentGuard(agent, chat_info)
                self._agents[key] = guard
            return guard

    async def _create(self, chat_info: ChatInfo) -> ChatAgent:
        """
        通过注入的工厂创建 Agent

        Args:
            chat_info: 需要绑定的会话信息
        """

        return await self._factory(chat_info)

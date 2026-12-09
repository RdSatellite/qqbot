# manager.py (agent.manager) 管理 Agent 实例

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from sgllm.agent import Agent
from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.provider.deepseek import DeepSeek
from sgllm.llm.tool import ToolCallLLM

from app.agent.chatbot.lib import get_chat_agent
from app.agent.reko.cache import RekoConceptCache
from app.agent.system.lib import get_system_agent
from app.chat import ChatInfo
from app.qq.send import Outbox
from app.store import LanceDBStore
from app.store.tool import always_remember

_SEED_MESSAGES = 64     # 在会话创建之初回填的最近消息条数

log = logging.getLogger("qqbot.agent")

type AgentKey = tuple[str, str]     # (chat_id, chat_scope)


@dataclass
class AgentGuard:
    """
    AgentGuard 即 AgentManager 持有的 Agent
    
    实例、实例锁、会话数据
    """

    agent: Agent
    chat_info: ChatInfo
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class AgentManager:
    """AgentManager 维护程序中存在的 Agent 实例"""

    def __init__(
        self,
        api_key: str,
        store: LanceDBStore,
        embed: BaseEmbeddingFunction,
        outbox: Outbox,
        concept_cache: RekoConceptCache,
    ) -> None:
        if not api_key:
            raise ValueError("api_key cannot be empty.")

        self._outbox = outbox
        self._store = store
        self._embed = embed
        self._concept_cache = concept_cache
        self._llm = DeepSeek(api_key=api_key)

        self._agents: dict[AgentKey, AgentGuard] = {}

        # Async
        self._create_lock = asyncio.Lock()

    # --- Apis --- #

    @property
    def llm(self) -> ToolCallLLM:
        return self._llm

    @asynccontextmanager
    async def acquire(
        self, 
        key: AgentKey,
        *,
        reply_to: str | None = None,    # 绑定回复对象
    ) -> AsyncGenerator[Agent]:
        """独占获取使用该会话的 Agent；在退出时释放"""
        guard = await self._guard(key)
        async with guard.lock:
            guard.chat_info.reply_to = reply_to
            yield guard.agent

    # --- Internal --- #

    async def _guard(self, key: AgentKey) -> AgentGuard:
        """获取对应于 AgentKey 的 Agent，并在不存在时创建"""

        async with self._create_lock:
            guard = self._agents.get(key)
            if guard is None:
                chat_info = ChatInfo(
                    chat_scope=key[1],
                    chat_id=key[0],
                )
                guard = AgentGuard(await self._create(chat_info), chat_info)
                self._agents[key] = guard
            return guard

    async def _create(self, chat_info: ChatInfo) -> Agent:

        agent = get_chat_agent(
            self._llm,
            self._store,
            self._embed,
            self._outbox,
            chat_info,
            self._concept_cache,
        )

        # 立即尝试找回 Agent 记忆
        try:
            await asyncio.to_thread(
                always_remember,
                self._store,
                chat_scope=chat_info.chat_scope,
                chat_id=chat_info.chat_id,
                at_least=_SEED_MESSAGES,
                memory=agent.memory,
            )
        except Exception:
            log.exception(
                "Failed to seed memory for %s:%s, start from empty",
                chat_info.chat_scope,
                chat_info.chat_id,
            )

        return agent

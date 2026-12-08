# manager.py (agent.manager) 管理 Agent 实例

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from sgllm.agent import Agent
from sgllm.agent.memory import AgentMemory
from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.provider.deepseek import DeepSeek
from sgllm.llm.tool import Function, ToolCallLLM

from core.agent.sleep import get_sleep_hooks, make_sleep_tool
from core.agent.wait import get_wait_hooks, make_wait_tool
from core.tool.ctx_args import get_ctx_args_hooks

from app.agent.polisher.empty_reply import make_empty_reply_tool
from app.agent.polisher.impls.laconic import LaconicPolisher
from app.agent.polisher.impls.qq_guy import QQGuyPolisher
from app.agent.polisher.lib import get_polisher_hooks
from app.agent.system.agent import SystemAgent
from app.agent.system.prompt import SYSTEM_PROMPT as SYSTEM_PROMPT_FOR_SYSTEM_AGENT
from app.chat.time import CurrentTimeBlock
from app.chat import ChatInfo, get_chat_hooks
from app.agent.log import get_log_hooks
from app.agent.reko import make_reko_fetch_tool
from app.qq.send import Outbox, SEND_TOOL_NAME, make_send_tool
from app.store import LanceDBStore
from app.store.tool import always_remember, make_recall_tool, make_remember_tool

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
    ) -> None:
        if not api_key:
            raise ValueError("api_key cannot be empty.")

        self._outbox = outbox
        self._store = store
        self._embed = embed
        self._llm = DeepSeek(api_key=api_key)
        self._polishers = [
            LaconicPolisher(self._llm),
            QQGuyPolisher(self._llm),
        ]

        # 跨会话共享、且无状态的工具
        self._static_tools: list[Function] = [
            make_empty_reply_tool(),
        ]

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

        agent = SystemAgent(
            AgentMemory.default(
                SYSTEM_PROMPT_FOR_SYSTEM_AGENT,
                context_blocks=[CurrentTimeBlock()]
            ),
            self._llm,
            max_steps=32,
        )

        agent.set_tools([
            make_sleep_tool(agent),
            make_wait_tool(agent),
            make_send_tool(self._outbox),
            make_remember_tool(self._store, self._embed),
            make_recall_tool(self._store, self._embed, self._llm),
            make_reko_fetch_tool(self._store, self._embed, self._llm),
            *self._static_tools,
        ])

        agent.hook_manager.register(
            *get_chat_hooks(chat_info),      # BeforeLoop(-1): 发布 chat_info
            *get_ctx_args_hooks(),           # BeforeLoop(0) / BeforeExec(0): 工具读取 ctx
            *get_sleep_hooks(agent),         # BeforeLoop(0) 重置 / BeforeRound(3) 停止
            *get_wait_hooks(agent),          # BeforeRound(3) 等待中停止
            *get_log_hooks(),                # AllHooks(0): 日志
            *get_polisher_hooks(             # AfterDecide(0): 润色 send
                self._polishers,
                tool_name=SEND_TOOL_NAME,
            ),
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

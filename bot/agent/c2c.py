# c2c.py (bot.agent) 定义了 c2c 会话中使用的 Agent 模型

import asyncio
import logging
import random
from contextvars import ContextVar
from typing import Any, AsyncIterator, cast
from contextlib import asynccontextmanager
from collections import deque

import httpx
from pydantic import BaseModel, Field
from sgllm.agent import Agent
from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import BeforeLoop
from sgllm.llm import StructuredLLM, StructuredReq
from sgllm.llm.structured.lib import send_structured
from sgllm.message import BaseMessage, SystemMessage, UserMessage

from bot.polisher import polish
from bot.polisher.base import PolishContext, Polisher
from bot.server.send import client as send_client
from bot.server.send.schema import SendReq
from core.message import QQUserMessage

from .atmosphere import Atmosphere
from .base import AgentState, ChatAgent


log = logging.getLogger("qqbot.agent")


# --- C2C Atmosphere --- #

class _C2CAtmosphereFields(BaseModel):
    """C2CAtmosphere 的结构化输出字段"""

    answer_to: str = Field(description="Agent 正要回应什么样的意图？")
    demand: str = Field(description="Agent 自身可能会有什么诉求？")
    emotion: str = Field(description="对话双方目前的情绪状态怎么样？")


_ATMOSPHERE_PROMPT = """
你正在观察对话进行中的氛围：

请根据当前对话记录，填写以下字段：

- answer_to: Agent 正要回应什么样的意图？
- demand: Agent 自身可能会有什么诉求？
- emotion: 对话双方目前的情绪状态怎么样？

规则：

1. 每个字段用一句简短的话概述
2. 禁止使用 Markdown
"""


ATMOSPHERE_KEY = "atmosphere"

# 当前正在进行的 managing 所持有的 Atmosphere
_atmosphere_var: ContextVar[Atmosphere | None] = ContextVar(
    "atmosphere", default=None
)


def get_atmosphere_hooks() -> list[BeforeLoop]:
    """获得把当前 Atmosphere 注入 LoopCtx.extra 的 Hook"""

    def publish(ctx: ReactContext) -> None:
        atmosphere = _atmosphere_var.get()
        if atmosphere is not None:
            ctx.extra[ATMOSPHERE_KEY] = atmosphere

    return [BeforeLoop(publish)]


def atmosphere_of(ctx: ReactContext) -> Atmosphere | None:
    """从 LoopCtx 中取出当前 Atmosphere"""

    return ctx.extra.get(ATMOSPHERE_KEY)


class C2CAtmosphere(Atmosphere):

    def update(self, llm: StructuredLLM, **kwargs: Any) -> None:
        """通过 StructuredReq 更新自身字段

        Keyword Args:
            history: 对话历史（list[BaseMessage]）
            msgs: 本轮待回应的消息（list[QQUserMessage]）
        """
        history: list[BaseMessage] = kwargs.get("history", [])
        msgs: list[QQUserMessage] = kwargs.get("msgs", [])
        scene = "\n".join(
            msg.format() for msg in [*history, *msgs]
        ) or "(None)"

        req: StructuredReq[_C2CAtmosphereFields] = {
            "messages": [
                SystemMessage(_ATMOSPHERE_PROMPT),
                UserMessage(f"[当前对话记录]\n{scene}"),
            ],
            "schema": _C2CAtmosphereFields,
        }
        fields = send_structured(llm, req)
        self._answer_to = fields.answer_to
        self._demand = fields.demand
        self._emotion = fields.emotion


# --- C2C Agent --- #


class C2CAgent(ChatAgent):

    def __init__(
        self,
        agent: Agent,
        *,
        chat_id: str,
        client: httpx.AsyncClient,
        url: str,
        polishers: list[Polisher],
    ) -> None:
        self._agent = agent
        self._state: AgentState = "idle"
        self._lock = asyncio.Lock()

        # Runtime Task
        self._task: asyncio.Task[None] | None = None

        # Async Events
        self._wakeup = asyncio.Event()
        self._arrived = asyncio.Event()

        # Msgbox
        self._inbox: deque[QQUserMessage] = deque()

        # Thinking
        self._deadline: float = 0.0

        # Speaking
        self._chat_id = chat_id
        self._client = client
        self._url = url
        self._polishers = polishers

        # 把 Atmosphere 注入 LoopCtx
        agent.hook_manager.register(*get_atmosphere_hooks())

    async def receive(self, msg: QQUserMessage) -> None:
        """接收一条消息，并尝试唤醒 Agent"""
        self._inbox.append(msg)
        async with self._lock:
            if self._state == "thinking":
                self._reset_deadline()
        self._arrived.set()
        await self._wake()

    async def _wake(self) -> None:
        """将 Agent 唤醒"""
        async with self._lock:
            if self._state != "idle":
                return
            self._state = "thinking"
            self._reset_deadline()
            self._wakeup.set()

    # --- Impl ChatAgent --- #

    @property
    def state(self) -> AgentState:
        return self._state

    @property
    def agent(self) -> Agent:
        return self._agent

    async def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def close(self) -> None:
        task = self._task
        if task is None:
            return
        self._task = None
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    # --- Template --- #

    async def _run(self) -> None:
        """主循环"""
        while True:
            await self._wakeup.wait()
            self._wakeup.clear()
            cancelled = False
            try:
                while not self._thinking_done():
                    await self._thinking()

                # 锁定消费区间
                end = len(self._inbox)
                msgs = list(self._inbox) # SAFETY: end 与 msgs 的操作之间没有 await，视图一致 (GIL)

                await self._settle("managing")
                reply = await self._managing(msgs)
                self._consume(end)  # 仅在成功时消费
                if not reply:
                    continue

                await self._settle("speaking")
                await self._speaking(reply)

            except asyncio.CancelledError:
                cancelled = True
                raise
            except Exception:
                log.exception("failed to handle turn for c2c:%s", self._chat_id)
            finally:
                await self._settle("idle")
                if not cancelled and self._has_pending():
                    await self._wake()

    async def _settle(self, state: AgentState) -> None:
        """转换 Agent 状态"""
        async with self._lock:
            self._state = state

    # --- Thinking --- #

    def _reset_deadline(self) -> None:
        """重新计算 thinking 的倒计时截止时刻"""
        n = len(self._inbox)
        tn = min(9+n, 15)           # 假设：对方连续发送的消息越多，等待的时间应当越长
        tr = random.uniform(0, 5)   # 附加随机等待时间
        self._deadline = asyncio.get_running_loop().time() + tn + tr

    async def _thinking(self) -> None:
        """thinking 状态的循环体"""
        remaining = self._deadline - asyncio.get_running_loop().time()

        if remaining <= 0:
            return
        try:
            await asyncio.wait_for(self._arrived.wait(), timeout=remaining)
            self._arrived.clear()
        except TimeoutError:
            pass

    def _thinking_done(self) -> bool:
        """thinking 的退出条件"""
        
        # 取 deadline 到期
        return asyncio.get_running_loop().time() >= self._deadline

    async def _managing(self, msgs: list[QQUserMessage]) -> str:
        """managing 状态对应的处理流程"""
        atmosphere = C2CAtmosphere()
        history = list(self._agent.get_memory().render())
        try:
            await asyncio.to_thread(
                atmosphere.update,
                cast(StructuredLLM, self._agent.llm),
                history=history,
                msgs=msgs,
            )
        except Exception:
            log.exception(
                "failed to update atmosphere for c2c:%s", self._chat_id
            )

        _appending = cast(list[BaseMessage], msgs[:-1])    # NOTE: list[QQUserMessage] 满足 list[BaseMessage] 的要求
        self._agent.get_memory().append(_appending)

        # 仅对最后一条消息作 invoke
        token = _atmosphere_var.set(atmosphere)
        try:
            return await asyncio.to_thread(self._agent.invoke, msgs[-1])
        finally:
            _atmosphere_var.reset(token)

    async def _speaking(self, reply: str) -> None:
        """speaking 状态对应的处理流程"""
        history = list(self._agent.get_memory().render())
        ctx = PolishContext(history=history, extra={})
        try:
            parts = await asyncio.to_thread(
                polish, [reply], ctx, self._polishers
            )
        except Exception:
            log.exception(
                "failed to polish reply for c2c:%s, send raw",
                self._chat_id,
            )
            parts = [reply]

        for part in parts:
            part = part.strip()
            if not part:
                continue
            await send_client.send_message(
                self._client,
                self._url,
                SendReq(
                    chat_type="c2c",
                    chat_id=self._chat_id,
                    content=part,
                ),
            )

    def _consume(self, n: int) -> None:
        """消费 n 条消息"""
        for _ in range(n):
            self._inbox.popleft()

    def _has_pending(self) -> bool:
        """判断是否有未消费的消息"""
        return bool(self._inbox)

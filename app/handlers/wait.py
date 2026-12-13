# wait.py (app.handlers.wait) 定义等待事件的处理器

import asyncio
import logging
import time

from typing import Callable

from app.agent.reko import RekoExtractEvent
from app.agent.reko.extract.event import build_reko_extract_event
from app.agent.manager import AgentManager
from app.agent.system.event import WaitEvent
from app.event import Event, EventHandler

from core.agent.sleep import Sleep
from core.agent.wait import Wait


log = logging.getLogger("qqbot.handler.wait")


_WAKE_PROMPT = (
    "[System] You are awakened from Wait. "
    "The received messages have been saved to your work memory. "
    "(auto generated, do not reply to this message)"
)


def settle_wait(agent: Wait) -> float | None:
    """
    结算等待状态

    已过期的等待直接清除；其余保持等待并返回唤醒时间，
    由调用方重复投递唤醒事件。
    """

    until = agent.until
    if until is None:
        return None

    if until < time.time():
        agent.set_until(None)
        return None

    return until


def settle_and_emit(
    agent: Wait,
    emit: Callable[[Event], None],
    chat_scope: str,
    chat_id: str,
) -> None:
    """结算等待，并在仍有效时（重复）投递唤醒事件"""

    wait_at = settle_wait(agent)
    if wait_at is None:
        return

    try:
        emit(WaitEvent(chat_scope=chat_scope, chat_id=chat_id, _at=wait_at))
    except Exception:
        log.exception("Failed to emit wait event for %s:%s", chat_scope, chat_id)


class WaitHandler(EventHandler[WaitEvent]):
    """WaitHandler 即 Wait 事件处理器"""

    def __init__(
        self,
        agents: AgentManager,
        emit_fn: Callable[[Event], None],
    ) -> None:
        self._agents = agents
        self._emit = emit_fn

    @classmethod
    def event_cls(cls) -> type[WaitEvent]:
        return WaitEvent

    # --- Impl EventHandler --- #

    async def handle(self, event: WaitEvent) -> None:
        try:
            await self._wake(event)
        except asyncio.CancelledError:
            raise
        except Exception:
            # 唤醒失败，直接丢弃
            log.exception(
                "Failed to wake agent for %s:%s",
                event.chat_scope,
                event.chat_id,
            )

    # --- Wake --- #

    async def _wake(self, event: WaitEvent) -> None:
        """执行一次唤醒"""

        reko_event: RekoExtractEvent | None = None

        async with self._agents.acquire(event.key) as agent:
            # 事件已经过期：等待被消费或被新的 wait 覆盖
            if agent.until != event.at:
                return

            agent.set_until(None)       # 先消费，唤醒期间的消息恢复正常处理
            try:
                await asyncio.to_thread(agent.invoke, _WAKE_PROMPT)
            finally:
                # 唤醒回合中可能再次调用 wait；异常路径也要结算
                settle_and_emit(
                    agent, self._emit, event.chat_scope, event.chat_id
                )

            # 若以 sleep 结束，结算一次 reko
            if isinstance(agent, Sleep) and agent.slept:
                reko_event = build_reko_extract_event(
                    event.chat_scope,
                    event.chat_id,
                    agent.memory.work.get_messages(),
                )

        if reko_event is not None:
            try:
                self._emit(reko_event)
            except Exception:
                log.exception(
                    "Failed to emit reko event for %s:%s",
                    event.chat_scope,
                    event.chat_id,
                )

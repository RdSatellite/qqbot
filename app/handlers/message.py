# message.py (app.handlers.message) 定义消息事件处理器

import asyncio
import logging

from typing import Callable

from sgllm.agent import Agent
from sgllm.embed import BaseEmbeddingFunction
from sgllm.message import BaseMessage, ToolCallMessage

from app.agent.manager import AgentManager
from app.agent.reko import RekoExtractEvent
from app.agent.system.agent import SystemAgent
from app.agent.chatbot.agent import ChatAgent
from app.event import Event, EventHandler, MessageEvent
from app.handlers.wait import settle_and_emit
from app.qq.send import SEND_TOOL_NAME
from app.store import LanceDBStore, persist_user
from app.store.sqlite import EventLogger, event_id
from core.message import QQUserMessage


log = logging.getLogger("qqbot.handler")

_ALLOWED_AGENT_TYPE = (SystemAgent, ChatAgent)


class MessageHandler(EventHandler[MessageEvent]):
    """消息事件处理器：查询记忆、执行 Agent 回合、落盘与状态记录。"""

    def __init__(
        self,
        agents: AgentManager,
        logger: EventLogger,
        store: LanceDBStore,
        embed: BaseEmbeddingFunction,
        emit_fn: Callable[[Event], None]
    ) -> None:
        self._agents = agents
        self._logger = logger
        self._store = store
        self._embed = embed
        self._emit = emit_fn

    @classmethod
    def event_cls(cls) -> type[MessageEvent]:
        return MessageEvent

    # --- Impl EventHandler --- #

    async def handle(self, event: MessageEvent) -> None:
        key = event_id(event)

        await asyncio.to_thread(
            self._logger.change, key, "processing", status="processing"
        )

        try:
            await self._run_turn(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await asyncio.to_thread(
                self._logger.change, key, str(exc), status="failed"
            )
            raise
        else:
            await asyncio.to_thread(
                self._logger.change, key, "done", status="done"
            )

    # --- Turn --- #

    async def _run_turn(self, event: MessageEvent) -> None:
        """核心逻辑"""

        msg = QQUserMessage(
            event.content,
            user_id=event.user_id,
            user_name=event.user_name,
            message_id=event.message_id,
            at=event.at,
        )

        reko_event: RekoExtractEvent | None = None

        async with self._agents.acquire(
            event.key,
            reply_to=_reply_to_of(event)
        ) as agent:
            if not isinstance(agent, _ALLOWED_AGENT_TYPE):
                raise TypeError(
                    f"expected agent type in {_ALLOWED_AGENT_TYPE}, got {type(agent).__name__}"
                )

            work = agent.memory.work
            before = len(work.get_messages())

            try:
                await asyncio.to_thread(agent.invoke_with_message, msg)
            finally:
                try:
                    await asyncio.to_thread(
                        persist_user, self._store, self._embed, event
                    )
                    # NOTE: Assistant Message 的发送、确认和持久化都在 Sender 中处理
                except Exception:
                    log.exception("Failed to persist user turn %s", event)

                # 异常路径同样要结算，避免等待状态悬挂
                settle_and_emit(
                    agent, self._emit, event.chat_scope, event.chat_id
                )

            # assistant 没有真正发出消息时，认为回合没有正常结束，跳过本次 reko
            if _has_sent_message(work.get_messages()[before:]):
                reko_event = get_reko_event(event, agent)

        if reko_event is not None:
            try:
                self._emit(reko_event)
            except Exception:
                log.exception("Failed to emit reko event for %s", event)


def _reply_to_of(event: MessageEvent) -> str | None:
    """c2c 不需要被动回复；group / guild 则使用入站消息 id"""

    if event.chat_scope == "c2c":
        return None

    return event.message_id or None


def _has_sent_message(messages: list[BaseMessage]) -> bool:
    """本回合是否真正通过 send 工具发出了消息"""

    for message in messages:
        if not isinstance(message, ToolCallMessage):
            continue

        for call in message.tool_calls:
            function = call.get("function") or {}
            if function.get("name") == SEND_TOOL_NAME:
                return True

    return False


def get_reko_event(event: MessageEvent, agent: Agent) -> RekoExtractEvent:
    """生成一个 RekoExtractEvent"""
    
    concepts = [f"user:{event.user_id}"]
    if event.chat_scope == "group":
        concepts.append(f"group:{event.chat_id}")

    return RekoExtractEvent(
        chat_scope=event.chat_scope,
        chat_id=event.chat_id,
        memory=tuple(agent.memory.work.get_messages()),
    )

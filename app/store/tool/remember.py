# remember.py (tool.remember) 定义获取过去 messages 的 agentool

import copy
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from lancedb.query import ColumnOrdering
from sgllm.agent.loop import ReactContext
from sgllm.agent.memory import AgentMemory
from sgllm.agent.tool import ToolCallContext
from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.tool.provider.openai import OpenAIFunction
from sgllm.message import AssistantMessage, BaseMessage, Role
from sgllm.store import HybridStore

from app.chat import chat_binding_of
from app.store.lancedb.client import LanceDBStore
from app.store.lancedb.history_messages import TABLE_NAME, HistoryMessageData, HistoryMessage
from core.tool.ctx_args import ContextArgs
from core.message import QQUserMessage

from .utils import chat_where


_LIMIT = 8


def always_remember(
    store: LanceDBStore,
    *,
    chat_scope: str,
    chat_id: str,
    at_least: int,
    memory: AgentMemory,
) -> None:
    """
    创建 Agent 时回填该会话最近的上下文，用于恢复对话记忆

    Args:
        store: 历史消息存储库
        chat_scope: 会话范围
        chat_id: 会话标识
        at_least: 至少回填的消息条数（不作保证，而是尽力尝试）
        memory: 接收召回消息的工作记忆；必须为空
    """

    if at_least <= 0:
        return

    existing = memory.work.get_messages()
    if len(existing) > 0:
        raise RuntimeError("always_remember() expected empty agent memory.")

    results = store.get_by_filter(
        TABLE_NAME,
        HistoryMessageData,
        where=chat_where(chat_scope, chat_id),
        order_by=[ColumnOrdering(column_name=HistoryMessageData.time_column(), ascending=False)],
        limit=at_least,
    )
    if not results:
        return

    recalled: list[BaseMessage] = []
    for data in reversed(results):     # 最新在前 -> 时间正序
        payload = data.payload

        # 1. type
        if payload.role == Role.ASSISTANT:
            msg_type = AssistantMessage
        elif payload.role == Role.USER:
            msg_type = QQUserMessage
        else:
            raise ValueError("Unknown role type.")

        # 2. deserialize
        if msg_type is AssistantMessage:
            msg = _deserialize_assistant_message(payload)
        else:
            msg = _deserialize_qq_user_message(payload)

        recalled.append(msg)

    memory.adopt(recalled)


@dataclass
class RememberTool(OpenAIFunction, ContextArgs):
    """记忆检索工具；会话约束由 ContextArgs Hook 注入"""

    store: HybridStore | None = field(default=None, repr=False, compare=False)
    embed: BaseEmbeddingFunction | None = field(default=None, repr=False, compare=False)

    chat_scope: str = ""
    chat_id: str = ""

    # --- Impl ContextArgs --- #

    def read_loop_ctx(self, ctx: ReactContext) -> None:
        binding = chat_binding_of(ctx)
        if binding is None:
            return

        self.chat_scope = binding.chat_scope
        self.chat_id = binding.chat_id

    def read_round_ctx(self, ctx: ToolCallContext) -> None:
        return None

    # --- Override Function --- #

    def __deepcopy__(self, memo: dict[int, Any]) -> "RememberTool":
        """浅拷贝：静态依赖共享，标量字段按 invoke 隔离"""
        return copy.copy(self)

    def __call__(self, args: dict[str, Any]) -> str:
        if self.store is None or self.embed is None:
            raise RuntimeError("RememberTool has no store/embed")

        if not self.chat_scope or not self.chat_id:
            raise RuntimeError("RememberTool is invoked without a chat binding")

        query = str(args["query"])
        if not query.strip():
            return "[Memory System] You sent an empty query."

        results = self.store.get_by_hybrid(
            TABLE_NAME,
            query,
            self.embed(query),
            HistoryMessageData,
            limit=_LIMIT,
            where=chat_where(self.chat_scope, self.chat_id),
        )

        if not results:
            return "[Memory System] Oops, nothing found."

        lines = ["[Memory System] Recalled: "]

        # 按照时间顺序从早到晚排列
        for data, _score in sorted(results, key=lambda item: item[0].payload.at):
            payload = data.payload
            stamp = datetime.fromtimestamp(payload.at).strftime("%Y-%m-%d %H:%M:%S")

            if payload.role == Role.ASSISTANT:
                speaker = "You"
            else:
                speaker = payload.user_name or payload.user_id or "Unknown"

            lines.append(f"[{stamp}] {speaker}: {payload.content}")

        return "\n".join(lines)


def make_remember_tool(
    store: HybridStore,
    embed: BaseEmbeddingFunction,
) -> RememberTool:
    """构造记忆检索工具（remember）"""

    def schema(query: str) -> str:
        """检索相关的历史消息，并作为工具结果返回"""
        raise RuntimeError("RememberTool executes through __call__")

    tool = RememberTool.from_callable(
        schema,
        tool_description=(
            "尝试快速取回过去发生的事情（聊天记录）。"
            "从过去保存的历史消息中检索与 query 相关的内容，并作为结果返回。"
            "想知道在会话中曾经发生过的事时，优先使用此工具。如果依然无法解决问题，就使用 ReCall。"
        ),
        param_descriptions={
            "query": "用于语义检索的查询文本"
        },
        tool_name="remember",
    )
    tool.store = store
    tool.embed = embed

    return tool


# --- Deserializer --- #


def _deserialize_qq_user_message(payload: HistoryMessage) -> QQUserMessage:
    """反序列化 QQUserMessage"""

    msg_id = payload.message_id
    user_id = payload.user_id
    user_name = payload.user_name

    if msg_id is None or user_id is None or user_name is None:
        raise ValueError(
            "user history message lacks required meta: "
            f"chat={payload.chat_scope}:{payload.chat_id} at={payload.at}"
        )

    return QQUserMessage(
        payload.content,
        user_id=user_id,
        user_name=user_name,
        message_id=msg_id,
        at=payload.at,
    )


def _deserialize_assistant_message(payload: HistoryMessage) -> AssistantMessage:
    stamp = datetime.fromtimestamp(payload.at).strftime("%Y-%m-%d %H:%M:%S")
    return AssistantMessage(f"[{stamp}] You: {payload.content}")

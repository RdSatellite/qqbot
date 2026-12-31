# recall.py (agent.recall) 提供更强的记忆取回机制

import copy
from datetime import datetime
from typing import Any, Self

from lancedb.query import ColumnOrdering
from sgllm.agent import Agent
from sgllm.agent.exts import ContextArgs
from sgllm.agent.loop import ReactContext
from sgllm.agent.memory import AgentMemory
from sgllm.agent.tool import ToolCallContext
from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.tool import Function, ToolCallLLM
from sgllm.llm.tool.provider.openai import OpenAIFunction
from sgllm.message import UserMessage

from bot.chat import chat_binding_of
from bot.store.lancedb.client import LanceDBStore
from bot.store.lancedb.history_messages import TABLE_NAME, HistoryMessageData
from core.tool.lock import Lock

from .utils import chat_where, format_message, time_where


_SUB_AGENT_STEPS = 32       # 内层 Agent 的最大 React 步数

_SEARCH_LIMIT = 16          # search 固定返回条数
_TIMELINE_LIMIT = 32        # timeline 固定返回条数
_EXPAND_BEFORE = 16         # expand 向前固定条数
_EXPAND_AFTER = 16          # expand 向后固定条数
_EXPAND_SCAN = 200          # expand 每方向筛选同会话的候选上限

_RECALL_SYSTEM = (
    "你是一个 Sub Agent，你的任务是使用工具从历史聊天记录中查找相关信息，"
    "并给出简洁、准确的检索报告。"
    "- 只依据工具返回的内容作答，不要编造。\n"
    "- 报告包含结论与引用（时间、说话人）。\n"
    "- 找不到时明确说明没有找到。\n"
    "- 不要复述工具调用过程。\n"
    "当前时间：{now}"
)


# --- Sub Agent Tool --- #


def _make_search_tool(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    chat_scope: str,
    chat_id: str,
) -> OpenAIFunction:
    """使用混合检索寻找，只检索当前会话"""

    def search(
        query: str,
        start: str = "",
        end: str = "",
    ) -> str:
        where = chat_where(chat_scope, chat_id)
        time_cond = time_where(start, end)
        if time_cond:
            where = f"{where} AND {time_cond}"

        results = store.get_by_hybrid(
            TABLE_NAME,
            query,
            embed(query),
            HistoryMessageData,
            limit=_SEARCH_LIMIT,
            where=where,
        )

        if not results:
            return "Oops, nothing found."

        return "\n".join(format_message(data) for data, _score in results)

    return OpenAIFunction.from_callable(
        search,
        tool_description=(
            "利用混合检索 (BM25 + Cosine + RRF) 寻找历史消息"
        ),
        param_descriptions={
            "query": "检索文本",
            "start": "起始时间（ISO 8601，Optional）",
            "end": "结束时间（ISO 8601，Optional）",
        },
        tool_name="search",
    )


def _make_timeline_tool(
    store: LanceDBStore,
    chat_scope: str,
    chat_id: str,
) -> OpenAIFunction:
    """按时间扫描消息，只扫描当前会话"""

    def timeline(
        start: str = "",
        end: str = "",
    ) -> str:
        where = chat_where(chat_scope, chat_id)
        time_cond = time_where(start, end)
        if time_cond:
            where = f"{where} AND {time_cond}"

        results = store.get_by_filter(
            TABLE_NAME,
            HistoryMessageData,
            where=where,
            order_by=[ColumnOrdering(column_name="time", ascending=False)],
            limit=_TIMELINE_LIMIT,
        )

        if not results:
            return "Oops, nothing found."

        return "\n".join(format_message(data) for data in results)

    return OpenAIFunction.from_callable(
        timeline,
        tool_description=(
            "以时间倒序查看历史消息，使用 start/end 限定范围"
        ),
        param_descriptions={
            "start": "起始时间（ISO 8601，Optional）",
            "end": "结束时间（ISO 8601，Optional）",
        },
        tool_name="timeline",
    )


def _make_expand_tool(
    store: LanceDBStore,
    chat_scope: str,
    chat_id: str,
) -> OpenAIFunction:
    """取一条命中消息前后若干条上下文，只限当前会话"""

    def expand(id: int) -> str:
        try:
            anchor = store.get_by_id(TABLE_NAME, int(id), HistoryMessageData)
        except KeyError:
            return f"No such id: {id}"

        payload = anchor.payload

        if (payload.chat_scope, payload.chat_id) != (chat_scope, chat_id):
            return f"No such id in this conversation: {id}"

        where = chat_where(chat_scope, chat_id)

        before_rows = store.get_by_filter(
            TABLE_NAME,
            HistoryMessageData,
            where=f"{where} AND time <= {payload.at}",
            order_by=[ColumnOrdering(column_name="time", ascending=False)],
            limit=_EXPAND_SCAN,
        )
        after_rows = store.get_by_filter(
            TABLE_NAME,
            HistoryMessageData,
            where=f"{where} AND time >= {payload.at}",
            order_by=[ColumnOrdering(column_name="time", ascending=True)],
            limit=_EXPAND_SCAN,
        )

        before = list(before_rows)[:_EXPAND_BEFORE]
        after = list(after_rows)[:_EXPAND_AFTER]

        window = list(reversed(before)) + [anchor] + after
        return "\n".join(format_message(data) for data in window)

    return OpenAIFunction.from_callable(
        expand,
        tool_description=(
            "获取某条消息前后的上下文，以了解连续上下文"
        ),
        param_descriptions={
            "id": "消息行号（search / timeline 结果中的 #id）",
        },
        tool_name="expand",
    )


# --- Recall Tool--- #


def _run_recall(
    task: str,
    llm: ToolCallLLM,
    tools: list[Function],
) -> str:
    """构造子代理并执行多步检索"""

    if not task.strip():
        return "You sent an empty query."

    memory = AgentMemory.default(
        _RECALL_SYSTEM.format(
            now=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
    )
    agent = Agent(
        memory,
        llm,
        tools=tools,
        max_steps=_SUB_AGENT_STEPS,
    )

    answer = agent.invoke(UserMessage(task))
    return answer.strip() or "Oops, nothing found."


class _LockedRecallTool(OpenAIFunction):
    """锁定态的 recall"""

    @classmethod
    def build(cls) -> Self:
        def unlock() -> str:
            return "Recall tool unlocked."

        return cls.from_callable(
            unlock,
            tool_description=(
                "努力想起以前发生过的事情。"
                "锁定中：调用此工具后，在下一轮将会解锁并可见。"
                "在 Remember Tool 无法解决问题时尝试解锁并使用此工具。"
            ),
            param_descriptions={},
            tool_name="recall"
        )


class _UnlockedRecallTool(OpenAIFunction):
    """解锁后的 recall（只提供 schema）"""

    @classmethod
    def build(cls) -> "_UnlockedRecallTool":
        def schema(task: str) -> str:
            """提交一个记忆检索任务"""
            raise RuntimeError("RecallTool executes through __call__")

        return cls.from_callable(
            schema,
            tool_description=(
                "努力想起以前发生过的事情。"
                "这将会启动一个子代理，检索历史聊天记录并返回检索报告。"
                "注意：子代理将不会与你分享记忆，因此，你应该在参数 ``task`` 中完全描述任务，而不要采用上下文指代。"
                "会陷入一小段时间的思考"
            ),
            param_descriptions={
                "task": "检索任务描述",
            },
            tool_name="recall",
        )


class RecallTool(
    OpenAIFunction,
    ContextArgs,
    Lock[_LockedRecallTool, _UnlockedRecallTool],
):
    """可锁定的 recall 代理：通过反射切换锁定/解锁表示"""

    def __init__(
        self,
        locked: _LockedRecallTool,
        unlocked: _UnlockedRecallTool,
        store: LanceDBStore,
        embed: BaseEmbeddingFunction,
        llm: ToolCallLLM,
    ) -> None:
        self.is_locked = True

        self.name = unlocked.name
        self.fn = unlocked.fn

        self._locked_description = locked.description
        self._locked_parameters = locked.parameters
        self._unlocked_description = unlocked.description
        self._unlocked_parameters = unlocked.parameters

        self._store = store
        self._embed = embed
        self._llm = llm

        self.chat_scope = ""
        self.chat_id = ""

    # --- Impl ContextArgs --- #

    def read_loop_ctx(self, ctx: ReactContext) -> None:
        binding = chat_binding_of(ctx)
        if binding is None:
            return

        self.chat_scope = binding.chat_scope
        self.chat_id = binding.chat_id

    def read_round_ctx(self, ctx: ToolCallContext) -> None:
        return None

    # --- Impl Lock --- #

    def unlock(self) -> None:
        self.is_locked = False

    @classmethod
    def locked_type(cls) -> type[_LockedRecallTool]:
        return _LockedRecallTool

    @classmethod
    def unlocked_type(cls) -> type[_UnlockedRecallTool]:
        return _UnlockedRecallTool

    # --- Reflect --- #

    @property
    def description(self) -> str:
        if self.is_locked:
            return self._locked_description
        return self._unlocked_description

    @property
    def parameters(self):
        if self.is_locked:
            return self._locked_parameters
        return self._unlocked_parameters

    # --- Override Function --- #

    def __deepcopy__(self, memo: dict[int, Any]) -> "RecallTool":
        """浅拷贝：静态依赖共享，锁定态/会话字段按 invoke 隔离"""
        return copy.copy(self)

    def __call__(self, args: dict[str, Any]) -> str:
        if self.is_locked:
            self.unlock()
            return (
                "You've just unlocked Recall tool. "
                "Call it again to run the retrieval."
            )

        if not self.chat_scope or not self.chat_id:
            raise RuntimeError("RecallTool is invoked without a chat binding")

        tools = [
            _make_search_tool(
                self._store,
                self._embed,
                self.chat_scope,
                self.chat_id,
            ),
            _make_timeline_tool(
                self._store,
                self.chat_scope,
                self.chat_id,
            ),
            _make_expand_tool(
                self._store,
                self.chat_scope,
                self.chat_id,
            ),
        ]

        return _run_recall(str(args["task"]), self._llm, tools)


def make_recall_tool(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    llm: ToolCallLLM,
) -> Function:
    """构造锁定态的 RecallTool。"""

    return RecallTool(
        _LockedRecallTool.build(),
        _UnlockedRecallTool.build(),
        store,
        embed,
        llm,
    )

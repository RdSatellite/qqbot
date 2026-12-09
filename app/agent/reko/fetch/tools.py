# tools.py (app.agent.reko.fetch.tools) 定义 ChatAgent 侧的 reko 检索工具

from dataclasses import dataclass
from datetime import datetime

from sgllm.agent import Agent
from sgllm.agent.exts import Limit
from sgllm.agent.memory import AgentMemory
from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.tool import ToolCallLLM
from sgllm.llm.tool.provider.openai import OpenAIFunction

from app.agent.reko.fetch.prompt import FETCH_SYSTEM_PROMPT
from app.store import LanceDBStore
from app.store.lancedb.reko_claims import (
    ClaimData,
    claims_of,
    search_claims,
)


_FETCH_MAX_STEPS = 16
_FETCH_LIMIT = 3
_FETCH_SEARCH_LIMIT = 8


# --- reko_fetch sub agent tools --- #


def _format_claim(data: ClaimData) -> str:
    claim = data.payload
    stamp = datetime.fromtimestamp(claim.at).strftime("%Y-%m-%d %H:%M:%S")

    return (
        f"[{claim.concept}] [{claim.status}, {claim.confidence}, {stamp}] "
        f"{claim.text}"
    )


def _make_search_claims_tool(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
) -> OpenAIFunction:
    def search_claims_tool(query: str, concept: str = "") -> str:
        """检索长期 claim 记忆"""

        results = search_claims(
            store,
            embed,
            concept or None,
            query,
            limit=_FETCH_SEARCH_LIMIT,
        )
        if not results:
            return "Oops, nothing found."

        return "\n".join(
            _format_claim(data) for data, _score in results
        )

    return OpenAIFunction.from_callable(
        search_claims_tool,
        tool_description=(
            "检索长期 claim 记忆；concept 为空时跨全部 concept 检索"
        ),
        param_descriptions={
            "query": "检索文本",
            "concept": "可选的 concept，如 user:<id> / group:<id>；留空表示全局",
        },
        tool_name="search_claims",
    )


def _make_list_claims_tool(store: LanceDBStore) -> OpenAIFunction:
    def list_claims_tool(concept: str) -> str:
        """列出某个 concept 下的 claim"""

        data = claims_of(store, concept)
        if not data:
            return "Oops, nothing found."

        return "\n".join(_format_claim(item) for item in data)

    return OpenAIFunction.from_callable(
        list_claims_tool,
        tool_description="按时间倒序列出某个 concept 下的 claim",
        param_descriptions={
            "concept": "concept，如 user:<id> / group:<id>",
        },
        tool_name="list_claims",
    )


# --- Fetch Tool (for main agent) --- #


@dataclass
class RekoFetchTool(OpenAIFunction, Limit):
    """ChatAgent 侧的 reko 工具；调用次数受 Limit 约束"""

    _limit: int = _FETCH_LIMIT

    def set_limit(self, limit: int) -> None:
        self._limit = limit

    def get_limit(self) -> int:
        return self._limit


def make_reko_fetch_tool(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    llm: ToolCallLLM,
) -> OpenAIFunction:
    """构造 reko fetch tool；每次调用启动一个检索子代理"""

    def reko(task: str) -> str:
        """检索长期记忆并以自然语言回答"""

        if not task.strip():
            return "Empty task."

        agent = Agent(
            AgentMemory.default(FETCH_SYSTEM_PROMPT),
            llm,
            tools=[
                _make_search_claims_tool(store, embed),
                _make_list_claims_tool(store),
            ],
            max_steps=_FETCH_MAX_STEPS,
        )

        return agent.invoke(task)

    return RekoFetchTool.from_callable(
        reko,
        tool_description=(
            "想起关于用户（他人）、群聊（会话）的事情，取回它们的画像。"
            "会启动一个子代理，每回合最多调用 3 次。"
            "你需要在 task 中直接写清楚想了解的内容和对象，task 不会继承你现在的任何上下文！"
        ),
        param_descriptions={
            "task": "用自然语言完整描述你想了解的内容",
        },
        tool_name="reko",
    )

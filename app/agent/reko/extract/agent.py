# agent.py (app.agent.reko.extract.agent) 构造 reko 抽取子代理

from sgllm.agent import Agent
from sgllm.agent.memory import AgentMemory
from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.tool import ToolCallLLM

from app.agent.reko.extract.event import RekoExtractEvent
from app.agent.reko.extract.prompt import EXTRACT_SYSTEM_PROMPT
from app.agent.reko.extract.tools import (
    make_commit_claim_tool,
    make_list_claims_tool,
    make_search_claims_tool,
    make_search_history_tool,
)
from app.store import LanceDBStore
from core.reko.aliases import AliasRegistry


_EXTRACT_MAX_STEPS = 32


def get_reko_extract_subagent(
    llm: ToolCallLLM,
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    event: RekoExtractEvent,
) -> Agent:
    """构建 Reko extract 子代理"""

    registry = AliasRegistry()      # 用于代称替换

    tools = [
        make_search_claims_tool(store, embed, event, registry),
        make_list_claims_tool(store, event, registry),
        make_commit_claim_tool(store, embed, event, registry),
        make_search_history_tool(store, embed, event),
    ]

    return Agent(
        AgentMemory.default(EXTRACT_SYSTEM_PROMPT),
        llm,
        tools=tools,
        max_steps=_EXTRACT_MAX_STEPS,
    )

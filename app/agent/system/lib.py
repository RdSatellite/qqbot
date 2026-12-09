# lib.py (system.lib) 定义对外暴露的函数

from typing import Protocol, runtime_checkable

from sgllm.agent.memory import AgentMemory
from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.tool import ToolCallLLM
from sgllm.llm.structured import StructuredLLM

from app.agent.log import get_log_hooks
from app.agent.polisher.empty_reply import make_empty_reply_tool
from app.agent.polisher.impls.laconic import LaconicPolisher
from app.agent.polisher.impls.qq_guy import QQGuyPolisher
from app.agent.polisher.lib import get_polisher_hooks
from app.agent.reko import make_reko_fetch_tool
from app.chat import ChatInfo, get_chat_hooks
from app.chat.time import CurrentTimeBlock
from app.qq.send import Outbox, SEND_TOOL_NAME, make_send_tool
from app.store import LanceDBStore
from app.store.tool import make_recall_tool, make_remember_tool
from core.agent.sleep import get_sleep_hooks, make_sleep_tool
from core.agent.wait import get_wait_hooks, make_wait_tool
from core.tool.ctx_args import get_ctx_args_hooks

from .agent import SystemAgent
from .prompt import SYSTEM_PROMPT


_MAX_STEPS = 32         # 每次 Loop 允许的最大工具 Round 数


@runtime_checkable
class SystemLLM(ToolCallLLM, StructuredLLM, Protocol):
    ...


def get_system_agent(
    llm: SystemLLM,
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    outbox: Outbox,
    chat_info: ChatInfo,
) -> SystemAgent:
    """
    构造一个 System Agent

    Args:
        llm: 使用的 llm client
        store: 持久化层，用于记忆、认知系统等
        embed: 持久化层采用的向量化方法
        outbox: 绑定的出站消息队列
        chat_info: 绑定的会话信息

    Returns:
        带有完整工具组的 SystemAgent 实例
    """

    if not isinstance(llm, SystemLLM):
        raise ValueError("arg `llm` doesn't implement SystemLLM (Structured output + Tool calling)")

    agent = SystemAgent(
        AgentMemory.default(
            SYSTEM_PROMPT,
            context_blocks=[CurrentTimeBlock()],
        ),
        llm,
        max_steps=_MAX_STEPS,
    )

    polishers = [
        LaconicPolisher(llm),
        QQGuyPolisher(llm),
    ]

    agent.set_tools([
        make_sleep_tool(agent),
        make_wait_tool(agent),
        make_send_tool(outbox),
        make_remember_tool(store, embed),
        make_recall_tool(store, embed, llm),
        make_reko_fetch_tool(store, embed, llm),
        make_empty_reply_tool(),
    ])

    agent.hook_manager.register(
        *get_chat_hooks(chat_info),      # BeforeLoop(-1): 发布 chat_info
        *get_ctx_args_hooks(),           # BeforeLoop(0) / BeforeExec(0): 工具读取 ctx
        *get_sleep_hooks(agent),         # BeforeLoop(0) 重置 / BeforeRound(3) 停止
        *get_wait_hooks(agent),          # BeforeRound(3) 等待中停止
        *get_log_hooks(),                # AllHooks(0): 日志
        *get_polisher_hooks(             # AfterDecide(0): 润色 send
            polishers,
            in_tool_name=SEND_TOOL_NAME,
        ),
    )

    return agent

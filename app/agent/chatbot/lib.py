# lib.py (chatbot.lib) 定义对外导出的代码部分

from typing import Protocol, runtime_checkable

from sgllm.agent.memory import AgentMemory
from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.structured import StructuredLLM
from sgllm.llm.tool import ToolCallLLM

from app.agent.log import get_log_hooks
from app.agent.polisher.empty_reply import make_empty_reply_tool
from app.agent.polisher.impls.laconic import LaconicPolisher
from app.agent.polisher.impls.levelt import LeveltPolisher
from app.agent.polisher.impls.qq_guy import QQGuyPolisher
from app.agent.polisher.impls.smiley import SmileyPolisher
from app.agent.polisher.lib import get_polisher_hooks
from app.agent.reko import make_reko_fetch_tool
from app.agent.reko.cache import (
    RekoConceptCache,
    get_who_is_hooks,
    make_who_is_tool,
)
from app.chat import ChatInfo, get_chat_hooks
from app.chat.time import CurrentTimeBlock
from app.qq.send import Outbox, SEND_TOOL_NAME
from app.store import LanceDBStore
from app.store.tool import make_recall_tool, make_remember_tool
from core.agent.sleep import get_sleep_hooks, make_sleep_tool
from core.agent.wait import get_wait_hooks, make_wait_tool
from core.tool.ctx_args import get_ctx_args_hooks

from .agent import ChatAgent
from .prompt import SYSTEM_PROMPT
from .tools.send import get_send_once_hooks, make_chat_send_tool


_MAX_STEPS = 32         # 每次 Loop 允许的最大工具 Round 数


@runtime_checkable
class ChatBotLLM(ToolCallLLM, StructuredLLM, Protocol):
    """ChatBotLLM 即聊天机器人所需的 LLM 能力：工具调用 + 结构化输出"""


def get_chat_agent(
    llm: ChatBotLLM,
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    outbox: Outbox,
    chat_info: ChatInfo,
    concept_cache: RekoConceptCache,
) -> ChatAgent:
    """
    构造一个 ChatAgent

    Args:
        llm: 使用的 llm client
        store: 持久化层，用于记忆、认知系统等
        embed: 持久化层采用的向量化方法
        outbox: 绑定的出站消息队列
        chat_info: 绑定的会话信息
        concept_cache: 用于 WhoIs 工具的 concept 卡片缓存

    Returns:
        带有完整工具组的 ChatAgent 实例
    """

    if not isinstance(llm, ChatBotLLM):
        raise ValueError(
            "arg `llm` doesn't implement ChatBotLLM "
            "(Structured output + Tool calling)"
        )

    agent = ChatAgent(
        AgentMemory.default(
            SYSTEM_PROMPT,
            context_blocks=[CurrentTimeBlock()],
        ),
        llm,
        max_steps=_MAX_STEPS,
    )

    polishers = [
        LeveltPolisher(llm, concept_cache, SYSTEM_PROMPT),
        QQGuyPolisher(llm),
        LaconicPolisher(llm),
        SmileyPolisher(llm),
    ]

    who_is_tool = make_who_is_tool(concept_cache)

    send_tool = make_chat_send_tool(outbox)

    agent.set_tools([
        make_sleep_tool(agent),
        make_wait_tool(agent),
        send_tool,
        make_remember_tool(store, embed),
        make_recall_tool(store, embed, llm),
        make_reko_fetch_tool(store, embed, llm),
        who_is_tool,
        make_empty_reply_tool(),
    ])

    agent.hook_manager.register(
        *get_chat_hooks(chat_info),      # BeforeLoop(-1): 发布 chat_info
        *get_ctx_args_hooks(),           # BeforeLoop(0) / BeforeExec(0): 工具读取 ctx
        *get_who_is_hooks(),             # BeforeRound(0): 从 history 收集 username
        *get_sleep_hooks(agent),         # BeforeLoop(0) 重置 / BeforeRound(3) 停止
        *get_wait_hooks(agent),          # BeforeRound(3) 等待中停止
        *get_log_hooks(),                # AllHooks(0): 日志
        *get_polisher_hooks(             # AfterDecide(0): 润色 send
            polishers,
            in_tool_name=SEND_TOOL_NAME,
        ),
        *get_send_once_hooks(),          # AfterExec(0): 本轮发送后结束 Loop
    )

    return agent

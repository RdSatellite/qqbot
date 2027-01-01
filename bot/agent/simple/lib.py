# lib.py (bot.agent.simple) 定义最简 Agent 的构造工厂

import os

import httpx
from sgllm.agent import Agent
from sgllm.agent.memory import AgentMemory
from sgllm.llm.provider.deepseek import DeepSeek

from bot.agent.base import ChatAgent
from bot.agent.c2c import C2CAgent
from bot.agent.director.agent import DEFAULT_PERSONA, load_persona
from bot.chat import ChatInfo, get_chat_hooks
from bot.polisher.base import Polisher


async def create_simple_agent(
    chat_info: ChatInfo,
    *,
    client: httpx.AsyncClient,
    url: str,
    polishers: list[Polisher],
    persona: str = DEFAULT_PERSONA,
) -> ChatAgent:
    """简单 Agent 构造"""

    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少 DEEPSEEK_API_KEY")

    agent = Agent(
        AgentMemory.default(load_persona(persona)),
        DeepSeek(api_key=api_key),
    )
    agent.hook_manager.register(*get_chat_hooks(chat_info))
    return C2CAgent(
        agent,
        chat_id=chat_info.chat_id,
        client=client,
        url=url,
        polishers=polishers,
    )

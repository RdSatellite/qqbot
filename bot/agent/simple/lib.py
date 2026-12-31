# lib.py (bot.agent.simple) 定义最简 Agent 的构造工厂

import os

from sgllm.agent import Agent
from sgllm.agent.memory import AgentMemory
from sgllm.llm.provider.deepseek import DeepSeek

from bot.agent.director.agent import DEFAULT_PERSONA, load_persona
from bot.chat import ChatInfo, get_chat_hooks


async def create_simple_agent(
    chat_info: ChatInfo,
    persona: str = DEFAULT_PERSONA,
) -> Agent:
    """创建最简单的 Agent：以 persona.md 作为 system prompt，仅绑定会话信息"""

    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少 DEEPSEEK_API_KEY")

    agent = Agent(
        AgentMemory.default(load_persona(persona)),
        DeepSeek(api_key=api_key),
    )
    agent.hook_manager.register(*get_chat_hooks(chat_info))
    return agent

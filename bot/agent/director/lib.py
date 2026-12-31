# lib.py (bot.agent.director) 定义 DirectorAgent 的构造工厂

import os

from sgllm.agent import Agent
from sgllm.agent.memory import AgentMemory
from sgllm.llm.provider.deepseek import DeepSeek

from bot.chat import ChatInfo, get_chat_hooks

from .agent import (
    DEFAULT_PERSONA,
    build_director_prompt,
    load_persona,
    load_scene,
)


async def create_director_agent(
    chat_info: ChatInfo,
    persona: str = DEFAULT_PERSONA,
) -> Agent:
    """创建 DirectorAgent：以 persona + scene 组装 system prompt，并绑定会话 hooks"""

    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少 DEEPSEEK_API_KEY")

    prompt = build_director_prompt(
        load_persona(persona),
        load_scene(persona),
    )

    agent = Agent(
        AgentMemory.default(prompt),
        DeepSeek(api_key=api_key),
    )
    agent.hook_manager.register(*get_chat_hooks(chat_info))
    return agent

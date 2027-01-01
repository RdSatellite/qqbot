# base.py (bot.agent) 给出聊天机器人的基础定义


from typing import Literal, Protocol, runtime_checkable
from sgllm.agent import Agent

from core.message import QQUserMessage


type AgentState = Literal[
    "idle",         # 闲置状态
    "thinking",     # 正在观察和思考
    "managing",     # 正在组织语言
    "speaking",     # 正在表达
]


@runtime_checkable
class ChatAgent(Protocol):

    @property
    def state(self) -> AgentState:
        ...

    @property
    def agent(self) -> Agent:
        ...

    async def receive(self, msg: QQUserMessage) -> None:
        """接收一条消息"""
        ...

    async def start(self) -> None:
        """启动 Agent"""
        ...

    async def close(self) -> None:
        """停止 Agent"""

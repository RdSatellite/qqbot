# event.py (app.agent.reko.extract.event) 定义 reko 抽取事件的输入

import time
from dataclasses import dataclass

from sgllm.message import BaseMessage

from app.event import Event, EventType, Key
from core.message import QQUserMessage


MEMORY_LIMIT = 128  # 子代理记忆窗口


@dataclass(frozen=True)
class RekoExtractEvent(Event):
    """
    RekoExtractEvent 代表 Reko 模块的 Claim 抽取事件。

    将对 Agent 的实时记忆进行总结并尝试抽取 claims。
    """

    chat_scope: str
    chat_id: str

    memory: tuple[BaseMessage, ...]

    # --- Impl Event --- #

    @property
    def at(self) -> float:
        return time.time()

    @property
    def key(self) -> Key:
        return "reko_extract"   # 全局单 key，避免 claims table 的并发写

    @property
    def concepts(self) -> tuple[str, ...]:
        """对话中出现过的 concept: 即窗口内所有用户，以及 group"""
        
        users = dict.fromkeys(
            message.user_id
            for message in self.memory[-MEMORY_LIMIT:]
            if isinstance(message, QQUserMessage) and message.user_id
        )

        concepts = [f"user:{user_id}" for user_id in users]
        if self.chat_scope == "group":
            concepts.append(f"group:{self.chat_id}")

        return tuple(concepts)

    @classmethod
    def event_type(cls) -> EventType:
        return "reko_extract"

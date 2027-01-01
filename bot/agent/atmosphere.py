# atmosphere.py (bot.agent) 定义会话过程中的氛围变量（semantic）

from abc import ABC, abstractmethod
from typing import Any

from sgllm.llm import StructuredLLM


class Atmosphere(ABC):
    def __init__(self) -> None:
        self._answer_to: str
        self._demand: str
        self._emotion: str

    @property
    def answer_to(self) -> str:
        """Agent 正要回应什么样的意图？"""
        return self._answer_to

    @property
    def demand(self) -> str:
        """Agent 自身可能会有什么诉求？"""
        return self._demand

    @property
    def emotion(self) -> str:
        """对话双方目前的情绪状态怎么样？"""
        return self._emotion

    @abstractmethod
    def update(
        self,
        llm: StructuredLLM,
        **kwargs: Any,
    ) -> None:
        """
        更新自身变量。
        
        Args:
            llm: 支持结构化输出的 llm client
            kwargs: 任何可能对于更新可能有帮助的上下文信息
        """
        raise NotImplementedError

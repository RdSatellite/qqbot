# base.py (app.agent.polisher.base) 定义 polisher module 的基础契约

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from sgllm.message import BaseMessage


@dataclass
class PolishContext:
    """PolisherContext 是 Polish 流程中的上下文"""

    history: list[BaseMessage]
    running: True               # 执行中
    extra: dict[str, Any]       # 任何在过程中产生的其它信息


@runtime_checkable
class Polisher(Protocol):
    """Polisher 表示类能够执行 polish 操作"""

    def polish(self, text: list[str], ctx: PolishContext) -> list[str]:
        """
        对传入的 text 执行润色

        Args:
            text: 原始文本
            ctx: Polisher 上下文
        
        Returns:
            润色后的文本
        """
        ...


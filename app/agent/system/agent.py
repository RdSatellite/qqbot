# agent.py (app.agent.system.agent) 定义 System Agent

from copy import deepcopy
from typing import Any

from sgllm.agent import Agent
from sgllm.agent.loop import ReactContext, react_loop
from sgllm.message import BaseMessage

from core.agent.sleep import Sleep
from core.agent.wait import Wait


class SystemAgent(Agent, Sleep, Wait):
    """System Agent 是用于维护的 ChatAgent"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._slept = False
        self._until: float | None = None

        super().__init__(*args, **kwargs)

    def invoke_with_message(self, msg: BaseMessage) -> str:
        """
        以 Message 唤醒。
        
        即绕过库 UserMessage 的构造，以自定义消息类开始。
        """

        self.memory.append([msg])

        ctx = ReactContext.default(self.llm, deepcopy(self.tools))
        ctx.max_steps = self.max_steps

        react_loop(ctx, self.hook_manager)

        return ctx.reply_text

    # --- Impl Sleep --- #

    def set_slept(self, slept: bool) -> None:
        self._slept = slept

    def get_slept(self) -> bool:
        return self._slept

    # --- Impl Wait --- #

    def set_until(self, until: float | None) -> None:
        self._until = until

    def get_until(self) -> float | None:
        return self._until

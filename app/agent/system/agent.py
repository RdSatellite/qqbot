# agent.py (app.agent.system.agent) 定义 System Agent

from copy import deepcopy
from typing import Any

from sgllm.agent import Agent
from sgllm.agent.loop import ReactContext, react_loop

from core.agent.sleep import Sleep
from core.agent.wait import Wait
from core.message import QQUserMessage


class SystemAgent(Agent, Sleep, Wait):
    """System Agent 是用于维护的 ChatAgent"""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._slept = False
        self._until: float | None = None

        super().__init__(*args, **kwargs)

    def invoke_with_message(self, message: QQUserMessage) -> str:
        """以携带用户 meta 的消息执行一次回合。

        与继承自库的 ``invoke(prompt: str)`` 并列：后者用于合成消息（如 Wait 唤醒），
        本方法用于真实的入站用户消息。
        """

        self.memory.append([message])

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

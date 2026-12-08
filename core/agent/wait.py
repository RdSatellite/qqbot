# wait.py (core.agent.wait) 定义主动等待的 Agent feature

import time
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import AfterExec, BeforeRound, Hook
from sgllm.agent.tool import ToolCallContext
from sgllm.llm.tool.provider.openai import OpenAIFunction

from core.tool.ctx_args import ContextArgs


_WAIT_SECONDS = 8       # 8 sec
_REQUEST_KEY = "wait.requested"


@runtime_checkable
class Wait(Protocol):
    """Wait 表示 Agent 能够主动等待

    实例只保存领域状态（唤醒时间），不参与事件投递与消费。
    """

    def set_until(self, until: float | None) -> None:
        """设定唤醒时间；None 表示结束等待"""
        ...

    def get_until(self) -> float | None:
        """获取唤醒时间"""
        ...

    @property
    def until(self) -> float | None:
        """唤醒时间；None 表示当前没有等待"""
        return self.get_until()

    @property
    def waiting(self) -> bool:
        """是否仍在等待中（用于短路 Agent Loop）"""
        until = self.get_until()
        return until is not None and until > time.time()


@dataclass
class WaitTool(OpenAIFunction, ContextArgs):
    """wait 工具

    调用时只登记意图，实际生效由 ``AfterExec`` hook 在所有工具执行完之后完成：
    唤醒时间从那一刻起算，因此 wait 永远排在同一轮的其它工具调用之后。
    """

    round_ctx: ToolCallContext | None = None

    # --- Impl ContextArgs --- #

    def read_loop_ctx(self, ctx: ReactContext) -> None:
        pass

    def read_round_ctx(self, ctx: ToolCallContext) -> None:
        self.round_ctx = ctx

    # --- Override Function --- #

    def __call__(self, args: dict[str, Any]) -> str:
        if self.round_ctx is None:
            raise RuntimeError("WaitTool is invoked without round context")

        self.round_ctx.extra[_REQUEST_KEY] = True
        return f"You decided to wait {_WAIT_SECONDS:.0f} seconds."


def make_wait_tool(agent: Wait) -> WaitTool:
    """构造等待一定时间的 Function Tool"""

    if not isinstance(agent, Wait):
        raise ValueError("agent doesn't implement Wait protocol.")

    def schema(reason: str = "") -> str:
        """schema 函数，仅用于 tool 的 schema 生成"""
        raise RuntimeError("Trying to execute WaitTool's schema function")

    return WaitTool.from_callable(
        schema,
        tool_description=(
            f"主动等待 {_WAIT_SECONDS:.0f} 秒。"
            "等待期间，你依然会收到对方的消息，但不会立即回应，直到等待结束统一处理。"
            "如果你认为对方没有说完，暂时不想打断对方，调用此工具。"
            "你可以多次调用 Wait，也可以穿插 Send 后再次调用 Wait 继续等待。"
            "但不要仅仅是因为 Wait 随意调用 Send，造成没有信息量的无效发言。"
            "在确认对方和你均表达完毕时，请使用 Sleep，而不是 Wait。"
        ),
        param_descriptions={
            "reason": "决定等待的原因，可选",
        },
        tool_name="wait",
    )


def get_wait_hooks(agent: Wait) -> list[Hook]:
    """获得 Wait 需要的 Hooks"""

    if not isinstance(agent, Wait):
        raise ValueError("agent doesn't implement Wait protocol.")

    def stop_if_waiting(ctx: ReactContext) -> None:
        if agent.waiting:
            ctx.running = False

    def apply_request(ctx: ReactContext, round_ctx: ToolCallContext) -> None:
        # 本轮所有工具执行完毕后，才真正设定唤醒时间
        if round_ctx.extra.pop(_REQUEST_KEY, False):
            agent.set_until(time.time() + _WAIT_SECONDS)

    stop_hook = BeforeRound(stop_if_waiting)
    stop_hook.set_priority(3)   # 与 sleep 一致，早于内置取消 Hooks（4）

    return [stop_hook, AfterExec(apply_request)]

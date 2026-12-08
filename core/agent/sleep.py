# sleep.py (core.agent.sleep) 定义主动结束本轮对话的 Agent feature

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import AfterExec, BeforeLoop, BeforeRound, Hook
from sgllm.agent.tool import ToolCallContext
from sgllm.llm.tool.provider.openai import OpenAIFunction

from core.tool.ctx_args import ContextArgs


_REQUEST_KEY = "sleep.requested"


@runtime_checkable
class Sleep(Protocol):
    """Sleep 表示 Agent 能够主动终止行动"""

    def set_slept(self, slept: bool) -> None:
        """设定终止请求标记"""
        ...

    def get_slept(self) -> bool:
        """获取终止请求标记"""
        ...

    @property
    def slept(self) -> bool:
        """请求是否已被主动终止"""
        return self.get_slept()


@dataclass
class SleepTool(OpenAIFunction, ContextArgs):
    """sleep 工具

    调用时只登记意图，实际生效由 ``AfterExec`` hook 在所有工具执行完之后完成，
    因此 sleep 永远排在同一轮的其它工具调用之后。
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
            raise RuntimeError("SleepTool is invoked without round context")

        self.round_ctx.extra[_REQUEST_KEY] = True
        return "已结束本轮对话"


def make_sleep_tool(agent: Sleep) -> SleepTool:
    """构造主动结束本轮对话的 Function Tool"""

    if not isinstance(agent, Sleep):
        raise ValueError("agent doesn't implemented Sleep protocol.")

    def schema() -> str:
        """schema 函数，仅用于 tool 的 schema 生成"""
        raise RuntimeError("Trying to execute SleepTool's schema function")

    return SleepTool.from_callable(
        schema,
        tool_description=(
            "结束本轮对话。"
            "请在发送完本轮需要表达的所有消息后调用此函数。"
        ),
        param_descriptions={},
        tool_name="sleep",
    )


def get_sleep_hooks(agent: Sleep) -> list[Hook]:
    """获得 Sleep 需要的 Hooks"""

    if not isinstance(agent, Sleep):
        raise ValueError("agent doesn't implemented Sleep protocol.")

    def reset(ctx: ReactContext) -> None:
        agent.set_slept(False)

    def stop_if_requested(ctx: ReactContext) -> None:
        if agent.slept:
            ctx.running = False

    def apply_request(ctx: ReactContext, round_ctx: ToolCallContext) -> None:
        # 本轮所有工具执行完毕后，才真正落地 sleep
        if round_ctx.extra.pop(_REQUEST_KEY, False):
            agent.set_slept(True)

    reset_hook = BeforeLoop(reset)
    reset_hook.set_priority(0)

    stop_hook = BeforeRound(stop_if_requested)
    stop_hook.set_priority(3)   # 必须早于内置取消 Hooks（优先级 4）

    return [reset_hook, stop_hook, AfterExec(apply_request)]

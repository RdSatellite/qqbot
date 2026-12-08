# ctx_args.py (tool.ctx_args) 提供 Functino Tool 读取 ctx 绑定 Round 级参数的支持

from typing import Protocol, runtime_checkable

from sgllm.agent.tool import ToolCallContext
from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import Hook, BeforeLoop, BeforeExec


@runtime_checkable
class ContextArgs(Protocol):
    """Function Tool 需要从 ctx 中读取参数"""

    def read_loop_ctx(self, ctx: ReactContext) -> None:
        """从 loop context 中读取参数，每次 invoke 执行一次"""
        return None     # 默认不读取

    def read_round_ctx(self, ctx: ToolCallContext) -> None:
        """从 round context 中读取参数，每轮工具执行之前执行一次"""
        return None     # 默认不读取


def get_ctx_args_hooks() -> list[Hook]:
    """获得 ContextArgs 的支持 Hooks"""

    def read_loop(ctx: ReactContext) -> None:
        for tool in ctx.tools:
            if isinstance(tool, ContextArgs):
                tool.read_loop_ctx(ctx)

    def read_round(ctx: ReactContext, round_ctx: ToolCallContext) -> None:
        for tool in ctx.tools:
            if isinstance(tool, ContextArgs):
                tool.read_round_ctx(round_ctx)

    return [BeforeLoop(read_loop), BeforeExec(read_round)]

# hooks.py (app.agent.log.hooks) 定义 Agent React Loop 的日志 Hooks

import logging
from typing import List

from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import (
    AfterDecide,
    AfterExec,
    AfterLoop,
    AfterRound,
    BeforeDecide,
    BeforeLoop,
    BeforeRound,
    Hook,
)
from sgllm.agent.tool import ToolCallContext
from sgllm.message import ToolMessage


logger = logging.getLogger("qqbot.agent")

_DEFAULT_LIMIT = 400


def _short(value: object, limit: int = _DEFAULT_LIMIT) -> str:
    """截断过长的日志内容，避免把整段对话刷进日志。"""

    if value is None:
        return "None"

    text = str(value)
    if len(text) <= limit:
        return text

    return text[:limit] + "…"


def get_log_hooks(limit: int = _DEFAULT_LIMIT) -> List[Hook]:
    """构造 Agent React Loop 各阶段的日志 Hooks。"""

    state = {"round": 0, "cursor": 0}

    # --- Loop --- #

    def on_loop_start(ctx: ReactContext) -> None:
        state["round"] = 0
        logger.info(
            "loop start tools=%s max_steps=%d",
            [tool.name for tool in ctx.tools],
            ctx.max_steps,
        )

    def on_loop_end(ctx: ReactContext) -> None:
        logger.info(
            "loop end rounds=%d reply=%r",
            state["round"],
            _short(ctx.reply_text, limit),
        )

    # --- Round --- #

    def on_round_start(ctx: ReactContext) -> None:
        state["round"] += 1
        logger.info(
            "round %d start history=%d",
            state["round"],
            len(ctx.history),
        )

    def on_before_decide(
        ctx: ReactContext,
        round_ctx: ToolCallContext,
    ) -> None:
        state["cursor"] = len(round_ctx.history)

    def on_decide(
        ctx: ReactContext,
        round_ctx: ToolCallContext,
    ) -> None:
        decision = round_ctx.extra.get("decision")
        if decision is None:
            return

        calls = [
            f"{call.name}({_short(call.arguments, limit)})"
            for call in decision.calls
        ]
        logger.info(
            "round %d decide calls=%s content=%r",
            state["round"],
            calls,
            _short(decision.content, limit),
        )

    def on_exec(
        ctx: ReactContext,
        round_ctx: ToolCallContext,
    ) -> None:
        new_messages = round_ctx.history[state["cursor"]:]
        results = [
            f"{message.tool_call_id}: {_short(message.content, limit)}"
            for message in new_messages
            if isinstance(message, ToolMessage)
        ]
        if results:
            logger.info("round %d results=%s", state["round"], results)

    def on_round_end(ctx: ReactContext) -> None:
        logger.debug(
            "round %d end history=%d",
            state["round"],
            len(ctx.history),
        )

    return [
        BeforeLoop(on_loop_start),
        BeforeRound(on_round_start),
        BeforeDecide(on_before_decide),
        AfterDecide(on_decide),
        AfterExec(on_exec),
        AfterRound(on_round_end),
        AfterLoop(on_loop_end),
    ]

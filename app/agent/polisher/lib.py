# lib.py (app.agent.polisher.lib) 提供 polisher module 对外暴露的部分

import json
import logging

from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import AfterDecide, Hook
from sgllm.agent.tool import ToolCallContext
from sgllm.llm.tool.provider.openai import OpenAIToolCall
from sgllm.message import ToolCallMessage

from app.chat import chat_binding_of

from .base import PolishContext, Polisher
from .empty_reply import EMPTY_REPLY_TOOL


_GROUP_MAX_PARTS = 4

log = logging.getLogger("qqbot.polisher")


def _chat_scope_of(ctx: ReactContext) -> str | None:
    binding = chat_binding_of(ctx)
    return binding.chat_scope if binding is not None else None


def get_polisher_hooks(
    polishers: list[Polisher],
    in_tool_name: str,
    out_tool_name: str | None = None,
) -> list[Hook]:
    """
    构造 Polisher 的相关 hooks

    Args:
        polishers: 使用的 Polisher，按传入顺序排列
        in_tool_name: 被拦截的输入工具名
        out_tool_name: 重建后的输出工具名；None 表示与输入相同

    Returns:
        可以直接挂载到 sgllm.agent 上的 React Loop Extension Hooks
    """

    if not polishers:
        return []

    return [AfterDecide(_make_apply(
        polishers,
        in_tool_name,
        out_tool_name or in_tool_name,
    ))]


def _make_apply(
    polishers: list[Polisher],
    in_tool_name: str,
    out_tool_name: str,
):
    """从 polishers 获得完整变换"""

    def apply(ctx: ReactContext, round_ctx: ToolCallContext) -> None:
        decision = round_ctx.extra.get("decision")
        if decision is None:
            return

        target_calls = [
            call for call in decision.calls
            if call.name == in_tool_name
        ]
        if not target_calls:
            return

        texts: list[str] = []
        for call in target_calls:
            try: 
                texts.append(str(json.loads(call.arguments)["content"]))
            except (json.JSONDecodeError, KeyError, TypeError):
                return  # ToolCall 参数非法，polisher 模块不处理，留给其它模块抛错

        extra = {}

        if _chat_scope_of(ctx) == "group":
            extra["max_parts"] = _GROUP_MAX_PARTS

        context = PolishContext(
            history=list(ctx.history),
            running=True,
            extra=extra,
        )

        log.info(
            "polish input calls=%d texts=%r",
            len(target_calls),
            texts,
        )

        polished = texts

        for polisher in polishers:
            polished = polisher.polish(polished, context)
            log.info(
                "polish output stage=%s texts=%r",
                type(polisher).__name__,
                polished,
            )

        # target_calls / texts / polished_calls 都保持 decision.calls 中的相对顺序
        # 不同类型的工具之间顺序无关，因此新调用统一追加到末尾
        base_id = target_calls[0].id

        if polished:
            polished_calls = [
                OpenAIToolCall(
                    id=f"{base_id}_{index}",
                    name=out_tool_name,
                    arguments=json.dumps(
                        {"content": text},
                        ensure_ascii=False,
                    ),
                )
                for index, text in enumerate(polished)
            ]
        else:
            # 全部被删空：重定向到 EmptyReply，避免产生空的 tool_calls
            polished_calls = [
                OpenAIToolCall(
                    id=f"{base_id}_empty",
                    name=EMPTY_REPLY_TOOL,
                    arguments="{}",
                )
            ]

        # 删除所有目标调用，再把整批新调用一次性放回
        new_calls = [
            call for call in decision.calls
            if call.name != in_tool_name
        ]
        new_calls.extend(polished_calls)

        decision.calls[:] = new_calls
        _sync_history(round_ctx, new_calls)

    return apply


def _sync_history(
    round_ctx: ToolCallContext,
    calls: list[OpenAIToolCall],
) -> None:
    """把最终调用同步到本轮 assistant 的 tool_calls 上"""

    for message in reversed(round_ctx.history):
        
        # 单个 round 中 tool_call 唯一
        if isinstance(message, ToolCallMessage):
            message.tool_calls = [call.to_dict() for call in calls]
            return

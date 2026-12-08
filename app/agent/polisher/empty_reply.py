# empty_reply.py (app.agent.polisher.empty_reply) 定义“本轮不回复”的特殊工具

from dataclasses import dataclass

from sgllm.agent.exts import Invisable
from sgllm.llm.tool.provider.openai import OpenAIFunction


EMPTY_REPLY_TOOL = "empty_reply"
EMPTY_REPLY_RESULT = "After polish, you decide to reply nothing."


@dataclass
class EmptyReplyTool(OpenAIFunction, Invisable):
    """对模型不可见的“空回复”工具。"""

    _visable: bool = False

    # --- Impl Invisable --- #

    def set_visable(self, visable: bool) -> None:
        self._visable = visable

    def get_visable(self) -> bool:
        return self._visable


def make_empty_reply_tool() -> OpenAIFunction:
    """表示本轮不发送任何消息的特殊工具。"""

    def empty_reply() -> str:
        return EMPTY_REPLY_RESULT

    return EmptyReplyTool.from_callable(
        empty_reply,
        tool_description=(
            "在回复被 Polisher 渲染为空时的 EmptyReply 工具，只能由系统调用，请勿主动使用"
        ),
        param_descriptions={},
        tool_name=EMPTY_REPLY_TOOL,
    )

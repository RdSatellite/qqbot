# tool.py (app.qq.send.tool) 定义发送 QQ 消息的 Function Tool

from dataclasses import dataclass, field
from typing import Any

from sgllm.agent.exts import Invisable
from sgllm.agent.loop import ReactContext
from sgllm.agent.tool import ToolCallContext
from sgllm.llm.tool.provider.openai import OpenAIFunction

from core.tool.ctx_args import ContextArgs
from app.chat import chat_binding_of

from .message import OutboundMessage
from .outbox import Outbox


SEND_TOOL_NAME = "send_message"


@dataclass
class SendMessagesTool(OpenAIFunction, ContextArgs, Invisable):
    
    chat_scope: str = ""
    chat_id: str = ""
    reply_to: str | None = None

    outbox: Outbox | None = field(default=None, repr=False, compare=False)

    _visable: bool = True

    # --- Impl ContextArgs --- #

    def read_loop_ctx(self, ctx: ReactContext) -> None:
        binding = chat_binding_of(ctx)
        if binding is None:
            return

        self.chat_scope = binding.chat_scope
        self.chat_id = binding.chat_id
        self.reply_to = binding.reply_to

    def read_round_ctx(self, ctx: ToolCallContext) -> None:
        pass

    # --- Impl Invisable --- #

    def set_visable(self, visable: bool) -> None:
        self._visable = visable

    def get_visable(self) -> bool:
        return self._visable

    # --- Override Function --- #

    def __call__(self, args: dict[str, Any]) -> str:
        if self.outbox is None:
            raise RuntimeError("SendMessagesTool has no outbox")

        if not self.chat_scope or not self.chat_id:
            raise RuntimeError("SendMessagesTool is invoked without chat binding")

        self.outbox.put(OutboundMessage(
            chat_type=self.chat_scope,
            chat_id=self.chat_id,
            content=str(args["content"]),
            reply_to=self.reply_to,
        ))
        return "Sended."


def make_send_tool(
    outbox: Outbox,
) -> SendMessagesTool:
    """
    构造发送工具

    工具只负责把消息放入 outbox，真正的发送由 Sender 完成；
    会话参数在运行时由 ContextArgs Hook 从 ReactContext 读取

    Args:
        outbox: 出站消息队列

    Returns:
        OpenAIFunction: 作为 Agent 的 Function Tool
    """

    def schema(content: str) -> str:
        """schema 函数，仅用于 tool 的 schema 生成"""
        raise RuntimeError("Trying to execute SendMessagesTool's schema function")

    tool = SendMessagesTool.from_callable(
        schema,
        tool_description=(
            "向当前会话发送一条文本消息。"
            "仅由此工具回复的消息被对方可见，普通回复不会被发送。"
            "可以多次调用此工具，以发送多条消息。"
        ),
        param_descriptions={
            "content": "消息正文",
        },
        tool_name=SEND_TOOL_NAME,
    )
    tool.outbox = outbox

    return tool

# convey.py (chatbot.tools.convey) 定义一次性表达完整意图的工具

from dataclasses import dataclass, field
from typing import Any

from sgllm.agent.loop import ReactContext
from sgllm.agent.tool import ToolCallContext
from sgllm.llm.tool.provider.openai import OpenAIFunction

from app.chat import chat_binding_of
from app.qq.send import OutboundMessage, Outbox
from core.tool.ctx_args import ContextArgs


CONVEY_TOOL_NAME = "convey"


@dataclass
class ConveyTool(OpenAIFunction, ContextArgs):
    """ConveyTool 通过 batch 调用表达完整意图。"""

    chat_scope: str = ""
    chat_id: str = ""
    reply_to: str | None = None

    outbox: Outbox | None = field(default=None, repr=False, compare=False)

    # --- Impl ContextArgs --- #

    def read_loop_ctx(self, ctx: ReactContext) -> None:
        binding = chat_binding_of(ctx)
        if binding is None:
            raise ValueError("ReactContext didn't bind any chat.")
        self.chat_scope = binding.chat_scope
        self.chat_id = binding.chat_id
        self.reply_to = binding.reply_to

    def read_round_ctx(self, ctx: ToolCallContext) -> None:
        pass

    # --- Override Function --- #

    def __call__(self, args: dict[str, Any]) -> str:
        if self.outbox is None:
            raise RuntimeError("ConveyTool has no outbox")
        if not self.chat_scope or not self.chat_id:
            raise RuntimeError("ConveyTool is invoked without chat binding")

        content = str(args["content"]).strip()
        if not content:
            return "Error: `content` is empty; nothing was sent."

        self.outbox.put(OutboundMessage(
            chat_type=self.chat_scope,
            chat_id=self.chat_id,
            content=content,
            reply_to=self.reply_to,
        ))
        return "Conveyed."


def make_convey_tool(outbox: Outbox) -> ConveyTool:
    """构造 convey 工具；一次调用表达一个意图要点。"""

    def schema(content: str) -> str:
        """schema 函数，仅用于 tool 的 schema 生成"""
        raise RuntimeError("ConveyTool executes through __call__")

    tool = ConveyTool.from_callable(
        schema,
        tool_description=(
            "表达一个你此刻想传达的「意图」。"
            "渲染完毕后，消息将会被发送给对方。"
            "只有此工具表达的内容才会被对方看到，普通回复不会被发送。"
            "\n"
            "「意图」即抽象行为倾向，应当短、抽象、非具体措辞，例如:\n"
            "- 询问对方是否愿意在周末一起去看电影\n"
            "- 对对方分享的好消息表示祝贺\n"
            "- 表达自己当前感到有些疲惫，需要休息\n"
            "\n"
            "单次调用仅表达一个「意图」，通过多次调用此函数 (batch-call) 来表达多个意图"
        ),
        param_descriptions={
            "content": "一个意图要点",
        },
        tool_name=CONVEY_TOOL_NAME,
    )
    tool.outbox = outbox
    return tool

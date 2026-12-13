# send.py (chatbot.tools.send) 定义 chatbot 专用的 send 工具

from dataclasses import dataclass

from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import AfterExec, Hook
from sgllm.agent.tool import ToolCallContext

from app.chat import chat_binding_of
from app.qq.send import SEND_TOOL_NAME, Outbox, SendMessagesTool


@dataclass
class ChatSendTool(SendMessagesTool):
    """ChatSendTool 在通用 send 工具上叠加 chatbot 的语义与约束。"""

    # --- Impl ContextArgs --- #

    def read_loop_ctx(self, ctx: ReactContext) -> None:
        binding = chat_binding_of(ctx)
        if binding is None:
            raise ValueError("ReactContext didn't bind any chat.")

        self.chat_scope = binding.chat_scope
        self.chat_id = binding.chat_id
        self.reply_to = binding.reply_to


def get_send_once_hooks(tool_name: str = SEND_TOOL_NAME) -> list[Hook]:
    """本轮调用过目标工具后，直接结束当前 Loop。"""

    def stop_after_send(
        ctx: ReactContext,
        round_ctx: ToolCallContext,
    ) -> None:
        decision = round_ctx.extra.get("decision")
        if decision is None:
            return

        if any(call.name == tool_name for call in decision.calls):
            ctx.running = False

    return [AfterExec(stop_after_send)]


def make_chat_send_tool(outbox: Outbox) -> ChatSendTool:
    """构造 chatbot 专用的 send 工具：content 表示意图，渲染后发送。"""

    def schema(content: str) -> str:
        """schema 函数，仅用于 tool 的 schema 生成"""
        raise RuntimeError("ChatSendTool executes through __call__")

    tool = ChatSendTool.from_callable(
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
            "单次调用仅表达一个「意图」，通过多次调用此工具来表达多个意图"
        ),
        param_descriptions={
            "content": "一个意图要点",
        },
        tool_name=SEND_TOOL_NAME,
    )
    tool.outbox = outbox
    return tool

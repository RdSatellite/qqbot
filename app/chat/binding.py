# binding.py (chat.binding) 定义运行时需要绑定的 chat_info

from dataclasses import dataclass

from sgllm.agent.loop import ReactContext
from sgllm.agent.loop.hooks import BeforeLoop, Hook


CHAT_BINDING_KEY = "chat_info"


@dataclass
class ChatInfo:
    """ChatBinding 即在单次 invoke 中使用的聊天上下文"""

    chat_scope: str
    chat_id: str
    reply_to: str | None = None


def get_chat_hooks(binding: ChatInfo) -> list[Hook]:
    """获得将会话数据写入 ReactContext 中的 Hook"""

    def publish(ctx: ReactContext) -> None:
        ctx.extra[CHAT_BINDING_KEY] = binding

    hook = BeforeLoop(publish)
    hook.set_priority(-1)       # 元数据写入优先级较高
    return [hook]


def chat_binding_of(ctx: ReactContext) -> ChatInfo | None:
    """从运行上下文中取出当前绑定的会话数据 (ChatBinding)"""

    return ctx.extra.get(CHAT_BINDING_KEY)

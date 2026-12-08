# utils.py (app.agent.polisher.impls.utils) 提供 impls 共用的上下文格式化

from sgllm.message import (
    AssistantMessage, 
    BaseMessage,
    UserMessage
)

from core.message import QQUserMessage


def format_history(
    history: list[BaseMessage],
    limit: int,
) -> str:
    """把外层对话历史渲染成纯文本上下文。"""

    visible = [
        message
        for message in history
        if isinstance(message, (QQUserMessage, UserMessage, AssistantMessage))
        and message.content
    ]

    if not visible:
        return "(No history messages)"

    lines = []
    for message in visible[-limit:]:
        speaker = "Other" if isinstance(message, (UserMessage, QQUserMessage)) else "You"

        if isinstance(message, QQUserMessage):
            content = message.render()
        elif isinstance(message, AssistantMessage):
            content = message.content
        elif isinstance(message, UserMessage):  # 向前兼容
            content = message.content
        else:
            raise ValueError(f"Unsupported msg_type {type(message)}")

        lines.append(f"({speaker}) {content}")

    return "\n".join(lines)


def format_request(
    text: list[str],
    history: list[BaseMessage],
    context_messages: int,
) -> str:
    """拼接 对话历史 + 待处理文本 的请求正文。"""

    lines = [
        f"{index}. {item}"
        for index, item in enumerate(text, start=1)
    ]

    return (
        "「对话历史」\n"
        f"{format_history(history, context_messages)}\n\n"
        "「待处理文字」\n"
        + "\n".join(lines)
    )

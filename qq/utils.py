# utils.py (qq.utils) 定义 QQ 事件处理的辅助函数

from qqbot_agent_sdk.event_parser import InboundEvent


def speaker_of(event: InboundEvent) -> str:
    """
    取发送者昵称。

    `EventParser` 只在 guild 事件里填 `user_name`；c2c 的昵称在原始事件的
    ``raw.author.username`` 中，取不到时回退到 user_id。
    """
    if event.user_name:
        return event.user_name

    author = (event.raw or {}).get("author")
    username = author.get("username") if isinstance(author, dict) else None
    return username or event.user_id

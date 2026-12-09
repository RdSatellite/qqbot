# user.py (message.user) 给出项目中的 QQUserMessage 定义

import time
from datetime import datetime
from typing import Any, override

from sgllm.message import BaseMessage, Role


class QQUserMessage(BaseMessage):
    """QQUserMessage 即 QQ 聊天中的 user_message"""

    def __init__(
        self,
        content: str,
        *,
        user_id: str,
        user_name: str,
        message_id: str = "",
        at: float | None = None,
    ) -> None:
        super().__init__(Role.USER, content)

        if at is None:
            at = time.time()

        self.user_id = user_id
        self.user_name = user_name
        self.message_id = message_id
        self.at = at

    # --- Override BaseMessage --- #

    @override
    def format(self) -> str:
        stamp = datetime.fromtimestamp(self.at).strftime("%Y-%m-%d %H:%M:%S")
        return f"[{stamp}] {self.user_name}({self.user_id[-6:]}): {self.content}"

    @override
    def to_dict(self) -> dict[str, Any]:
        return {"role": str(self.role), "content": self.format()}

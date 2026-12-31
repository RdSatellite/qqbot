# schema.py (bot.server.recv) 定义接收消息接口的数据模型

from typing import Literal

from pydantic import BaseModel


type ChatScope = Literal["c2c", "group", "guild", "dm"]


# --- POST /recv --- #

class RecvReq(BaseModel):
    """一条从 qq 服务转发来的入站消息"""

    event_type: str         # 原始 QQ 事件类型，如 C2C_MESSAGE_CREATE
    chat_scope: ChatScope
    chat_id: str
    user_id: str
    user_name: str
    content: str
    message_id: str = ""
    at: float               # 消息时间（epoch 秒）


class RecvRsp(BaseModel):
    """接收结果：ok=False 时 err 说明原因"""

    ok: bool
    err: str | None = None

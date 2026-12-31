# schema.py (bot.server.send) 定义发送消息接口的数据模型
# 与 qq.server.send.schema 保持一致

from typing import Literal

from pydantic import BaseModel


type ChatType = Literal["c2c", "group", "guild"]


# --- POST /send --- #

class SendReq(BaseModel):
    """请求 qq 服务发送的一条文本消息"""

    chat_type: ChatType
    chat_id: str
    content: str
    reply_to: str | None = None


class SendRsp(BaseModel):
    """发送结果：ok=False 时 err 说明原因"""

    ok: bool
    message_id: str | None = None
    err: str | None = None

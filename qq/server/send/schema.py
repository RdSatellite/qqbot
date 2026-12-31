# schema.py (qq.server.send) 定义 send 接口数据模型

from typing import Literal

from pydantic import BaseModel, Field


type ChatType = Literal["c2c", "group", "guild"]

# --- POST /send --- #

class SendReq(BaseModel):
    chat_type: ChatType
    chat_id: str
    content: str = Field(min_length=1)
    reply_to: str | None = None

class SendRsp(BaseModel):
    ok: bool
    message_id: str | None = None
    err: str | None = None

# router.py (qq.server.send) 定义发送接口的 FastAPI 路由

import logging

from fastapi import APIRouter, Request

from .schema import SendReq, SendRsp


log = logging.getLogger("qqbot.send")

router = APIRouter(prefix="/send", tags=["send"])


@router.post("", response_model=SendRsp)
async def send_text(req: SendReq, request: Request) -> SendRsp:
    """发送一条文本消息，失败时，将会置 ok=False 并返回"""

    conn = request.app.state.conn

    try:
        msg_id = await conn.send_text(
            req.chat_type,
            req.chat_id,
            req.content,
            reply_to=req.reply_to,
        )
    except Exception as e:
        log.exception(
            "failed to send message to %s:%s",
            req.chat_type,
            req.chat_id,
        )
        return SendRsp(ok=False, err=str(e))

    return SendRsp(ok=True, message_id=msg_id)

# router.py (bot.server.recv) 定义接收消息接口的 FastAPI 路由

import logging

from fastapi import APIRouter, Request

from .schema import RecvReq, RecvRsp


log = logging.getLogger("qqbot.recv")

router = APIRouter(prefix="/recv", tags=["recv"])


@router.post("", response_model=RecvRsp)
async def recv_message(req: RecvReq, request: Request) -> RecvRsp:
    """接收一条入站消息，仅入队，立即返回；处理由后台 worker 完成"""

    inbox = getattr(request.app.state, "inbox", None)
    if inbox is None:
        log.error("inbox is not ready, drop message %s", req.message_id)
        return RecvRsp(ok=False, err="inbox is not ready")

    try:
        inbox.put_nowait(req)
    except Exception as e:
        log.exception(
            "failed to enqueue message from %s:%s",
            req.chat_scope,
            req.chat_id,
        )
        return RecvRsp(ok=False, err=str(e))

    return RecvRsp(ok=True)

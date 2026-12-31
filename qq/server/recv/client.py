# client.py (qq.server.recv) 定义推送入站消息到 bot 服务的 HTTP 客户端

import logging

import httpx

from .schema import RecvReq, RecvRsp


log = logging.getLogger("qqbot.recv")


async def push_message(
    client: httpx.AsyncClient,
    url: str,
    req: RecvReq,
) -> bool:
    """把一条入站消息推送给 bot；失败只记日志并返回 False"""

    try:
        rsp = await client.post(url, json=req.model_dump())
        rsp.raise_for_status()
        result = RecvRsp.model_validate(rsp.json())
    except Exception:
        log.exception(
            "failed to push message %s to bot: %s",
            req.message_id,
            url,
        )
        return False

    if not result.ok:
        log.error(
            "bot rejected message %s: %s",
            req.message_id,
            result.err,
        )
        return False

    return True

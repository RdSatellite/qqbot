# client.py (bot.server.send) 定义向 qq 服务发送消息的 HTTP 客户端

import logging

import httpx

from .schema import SendReq, SendRsp


log = logging.getLogger("qqbot.send")


async def send_message(
    client: httpx.AsyncClient,
    url: str,
    req: SendReq,
) -> SendRsp:
    """请求 qq 服务发送消息；失败时返回 ok=False 的 SendRsp"""

    try:
        rsp = await client.post(url, json=req.model_dump())
        rsp.raise_for_status()
        result = SendRsp.model_validate(rsp.json())
    except Exception as e:
        log.exception(
            "failed to send message to %s:%s via qq: %s",
            req.chat_type,
            req.chat_id,
            url,
        )
        return SendRsp(ok=False, err=str(e))

    if not result.ok:
        log.error(
            "qq rejected message to %s:%s: %s",
            req.chat_type,
            req.chat_id,
            result.err,
        )

    return result

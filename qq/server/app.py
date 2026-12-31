# app.py (qq.server) 创建 FastAPI 应用并托管 QQ 连接生命周期

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, cast

import httpx
from fastapi import FastAPI
from qqbot_agent_sdk.event_parser import EventParser, InboundEvent
from qqbot_agent_sdk.utils import parse_qq_timestamp

from qq.conn.connection import create_connection, open_connection
from qq.server.config import load_config
from qq.server.recv.client import push_message
from qq.server.recv.schema import ChatScope, RecvReq
from qq.server.send import router as send_router
from qq.utils import speaker_of


log = logging.getLogger("qqbot")

_SENDABLE_SCOPES = frozenset({"c2c", "group", "guild"})  # 支持的会话范围


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """服务主生命周期"""

    config = load_config()

    async def on_message(event_type: str, data: dict) -> None:
        """收到消息时的回调函数：转换为 RecvReq 推送给 bot"""

        event: InboundEvent | None = EventParser.parse(event_type, data)
        if event is None:
            return

        log.info(
            "Received message: [%s] %s: %r",
            event.chat_scope,
            speaker_of(event),
            event.content,
        )

        if not event.content:
            return
        if event.chat_scope not in _SENDABLE_SCOPES:
            return

        req = RecvReq(
            event_type=event.event_type,
            chat_scope=cast(ChatScope, event.chat_scope),
            chat_id=event.chat_id,
            user_id=event.user_id,
            user_name=speaker_of(event),
            content=event.content,
            message_id=event.message_id,
            at=parse_qq_timestamp(event.timestamp).timestamp(),
        )

        await push_message(client, config.bot_recv_url, req)

    conn = create_connection(
        config.app_id,
        config.app_secret,
        on_message=on_message,
    )

    async with httpx.AsyncClient() as client:
        async with open_connection(conn):
            app.state.conn = conn
            yield


def create_app() -> FastAPI:
    """创建 FastAPI 应用并注册路由"""

    app = FastAPI(title="qq service", lifespan=lifespan)
    app.include_router(send_router.router)
    return app

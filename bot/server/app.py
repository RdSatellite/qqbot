# app.py (bot.server) 创建 bot 服务的 FastAPI 应用

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

import httpx
from fastapi import FastAPI
from sgllm.llm.provider.deepseek import DeepSeek

from bot.agent.director import create_director_agent
from bot.agent.manager import AgentManager
from bot.polisher.base import Polisher
from bot.polisher.impls.qq_guy import QQGuyPolisher
from bot.server.config import load_config
from bot.server.recv import router as recv_router
from bot.server.recv.schema import RecvReq
from core.message import QQUserMessage


log = logging.getLogger("qqbot")

_SENDABLE_SCOPES = frozenset({"c2c", "group", "guild"})  # 支持的会话范围


def _reply_to_of(req: RecvReq) -> str | None:
    """c2c 不需要被动回复；group / guild 则使用入站消息 id"""

    if req.chat_scope == "c2c":
        return None

    return req.message_id or None


async def _serve(
    inbox: asyncio.Queue[RecvReq],
    agents: AgentManager,
) -> None:
    """消费入站消息：转成 QQUserMessage 投递给会话 Agent"""

    while True:
        req = await inbox.get()
        try:
            if req.chat_scope not in _SENDABLE_SCOPES:
                continue

            msg = QQUserMessage(
                req.content,
                user_id=req.user_id,
                user_name=req.user_name,
                message_id=req.message_id,
                at=req.at,
            )

            key = (req.chat_id, req.chat_scope)
            async with agents.acquire(
                key,
                reply_to=_reply_to_of(req),
            ) as agent:
                await agent.receive(msg)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception(
                "failed to handle message %s from %s:%s",
                req.message_id,
                req.chat_scope,
                req.chat_id,
            )
        finally:
            inbox.task_done()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """服务主生命周期"""

    config = load_config()

    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少 DEEPSEEK_API_KEY")
    llm = DeepSeek(api_key=api_key)
    polishers: list[Polisher] = [QQGuyPolisher(llm)]

    inbox: asyncio.Queue[RecvReq] = asyncio.Queue()
    app.state.inbox = inbox

    async with httpx.AsyncClient() as client:
        agents = AgentManager(
            lambda chat_info: create_director_agent(
                chat_info,
                client=client,
                url=config.qq_send_url,
                polishers=polishers,
            )
        )
        app.state.agents = agents

        worker = asyncio.create_task(_serve(inbox, agents))
        try:
            yield
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
            await agents.close()


def create_app() -> FastAPI:
    """创建 FastAPI 应用并注册路由"""

    app = FastAPI(title="bot service", lifespan=lifespan)
    app.include_router(recv_router.router)
    return app

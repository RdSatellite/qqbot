# main.py 即程序入口

import asyncio
import logging
import os
from dataclasses import replace
from pathlib import Path

from qqbot_agent_sdk import EventParser, InboundEvent
from sgllm.embed.dashscope import DashScopeEmbeddingFunction
from sgllm.llm.provider.deepseek import (
    DeepSeek,
    ReasoningEffort,
    ThinkingType
)
from sgllm.store.provider.lancedb import LanceDBStore


from app.agent.manager import AgentManager
from app.agent.reko import RekoExtractEvent
from app.agent.reko.cache import RekoConceptCache
from app.agent.system.event import WaitEvent
from app.application import Application
from app.event import EventDispatcher, MessageEvent
from app.handlers import MessageHandler, RekoHandler, WaitHandler
from app.qq.config import load_config
from app.qq.connection import create_connection, open_connection
from app.qq.send import Outbox, Sender
from app.qq.utils import speaker_of
from app.store import ensure_lancedb_tables, get_lancedb_store
from app.store.sqlite import EventLogger


log = logging.getLogger("qqbot")

_SENDABLE_SCOPES = frozenset({"c2c", "group", "guild"}) # 支持的会话范围
_PROJECT_ROOT = Path(__file__).resolve().parent


# --- Utils --- #


def _describe(event: InboundEvent) -> str:
    return f"[{event.chat_scope}] {speaker_of(event)}: {event.content!r}"


def _get_embed() -> DashScopeEmbeddingFunction:
    """读取环境变量并初始化 EmbeddingFunction。"""
    embed_key = os.getenv("DASHSCOPE_EMBED_API_KEY", "").strip()
    embed_base = os.getenv("DASHSCOPE_EMBED_BASE_URL", "").strip()
    if not embed_key or not embed_base:
        raise RuntimeError(
            "Missing DASHSCOPE_EMBED_API_KEY / DASHSCOPE_EMBED_BASE_URL, "
            "configure them via .env under project folder"
        )

    return DashScopeEmbeddingFunction.default(embed_key, embed_base)


def _get_store() -> LanceDBStore:
    """获取 Agent Memory 持久化层存储实例，并确保所需的表存在"""
    store = get_lancedb_store(_PROJECT_ROOT)
    ensure_lancedb_tables(store)
    return store


async def main() -> None:
    config = load_config()

    # 1. build basic components
    
    embed = _get_embed()
    store = _get_store()

    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Missing DEEPSEEK_API_KEY, configure it via .env under project folder"
        )

    outbox = Outbox()

    # 用于语义压缩的 llm client，提高其强度
    cache_llm = DeepSeek(api_key=api_key)
    cache_llm.settings = replace(
        cache_llm.settings,
        thinking_type=ThinkingType.ENABLED,
        reasoning_effort=ReasoningEffort.HIGH,
    )
    concept_cache = RekoConceptCache(store, cache_llm)

    agents = AgentManager(api_key, store, embed, outbox, concept_cache)

    app: Application | None = None

    async def on_message(event_type: str, data: dict) -> None:
        """收到消息时的回调函数 (from sdk)"""

        event = EventParser.parse(event_type, data)
        if event is None:
            return

        log.info("Received message: %s", _describe(event))

        if not event.content:
            return
        if event.chat_scope not in _SENDABLE_SCOPES:
            return
        if app is None:     # 启动异常，应用尚未装配完成
            log.warning("Application not ready, abandon message %s", _describe(event))
            return

        await app.submit(MessageEvent.from_sdk(event))

    conn = create_connection(
        config.app_id,
        config.app_secret,
        on_message=on_message
    )

    # 2. build app
    event_logger = EventLogger.open(
        _PROJECT_ROOT / "data" / "events.sqlite3"
    )
    sender = Sender(outbox, conn, store, embed)
    dispatcher = EventDispatcher()

    app = Application(sender, dispatcher, event_logger, concept_cache)

    msg_handler = MessageHandler(
        agents=agents,
        logger=event_logger,
        store=store,
        embed=embed,
        emit_fn=app.emit,
    )
    app.bind_handler(MessageEvent.event_type(), msg_handler)

    reko_handler = RekoHandler(
        store=store,
        embed=embed,
        llm=agents.llm,
    )
    app.bind_handler(RekoExtractEvent.event_type(), reko_handler)

    wait_handler = WaitHandler(
        agents=agents,
        emit_fn=app.emit
    )
    app.bind_handler(WaitEvent.event_type(), wait_handler)

    # 等待 concept_cache 初始化完毕
    log.info("Initializing RekoConceptCache...")
    await concept_cache.sync()
    log.info("RekoConceptCache initialized.")

    async with open_connection(conn):
        await app.run()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
    )

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("qqbot exited.")

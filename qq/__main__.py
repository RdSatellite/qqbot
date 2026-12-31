# __main__.py 即 QQ 服务入口

import asyncio
import logging

from qqbot_agent_sdk import EventParser, InboundEvent

from qq.config import load_config
from qq.connection import create_connection, open_connection
from qq.utils import speaker_of


log = logging.getLogger("qqbot")

_SENDABLE_SCOPES = frozenset({"c2c", "group", "guild"})  # 支持的会话范围


async def main() -> None:
    config = load_config()

    async def on_message(event_type: str, data: dict) -> None:
        """收到消息时的回调函数 (from sdk)：原样回显内容"""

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

        try:
            await conn.send_text(
                event.chat_scope, event.chat_id, event.content
            )
        except Exception:
            log.exception(
                "failed to echo message to %s:%s",
                event.chat_scope,
                event.chat_id,
            )

    conn = create_connection(
        config.app_id,
        config.app_secret,
        on_message=on_message,
    )

    async with open_connection(conn):
        await asyncio.Event().wait()    # 保持运行直到被中断


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
    )

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("qqbot exited.")

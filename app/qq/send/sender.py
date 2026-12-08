# sender.py (app.qq.send.sender) 定义 QQ 文本发送与出站发送循环

import asyncio
import logging
import queue
from typing import Optional

from sgllm.embed import BaseEmbeddingFunction

from app.store import LanceDBStore, persist_assistant
from core.conn.contracts.http import Http

from .outbox import Outbox


log = logging.getLogger(__name__)

_POLL_INTERVAL = 0.5    # 阻塞队列轮询间隔


async def send_text(
    conn: Http,
    chat_type: str,
    chat_id: str,
    content: str,
    *,
    reply_to: Optional[str] = None,
) -> None:
    """发送一条 QQ 文本消息"""
    await conn.send_text(chat_type, chat_id, content, reply_to=reply_to)


class Sender:
    """Sender 从 Outbox 中逐条取出并发送消息，发送成功后写入 MemoryStore"""

    def __init__(
        self,
        outbox: Outbox,
        conn: Http,
        store: LanceDBStore,
        embed: BaseEmbeddingFunction,
    ) -> None:
        self._outbox = outbox
        self._conn = conn
        self._store = store
        self._embed = embed
        self._running = False

    def start(self) -> None:
        """开始发送"""
        self._running = True

    def stop(self) -> None:
        """在发送完毕后，停止 Sender"""
        self._running = False

    async def run(self) -> None:
        """常驻循环，监听 outbox 变化并发送，直到停止"""

        # 1. Sender main loop
        while self._running or not self._outbox.empty():
            
            # 2. Get message
            try:
                message = await asyncio.to_thread(
                    self._outbox.get, _POLL_INTERVAL
                )
            except queue.Empty:
                continue

            # Send && Persistent
            try:
                await send_text(
                    self._conn,
                    message.chat_type,
                    message.chat_id,
                    message.content,
                    reply_to=message.reply_to,
                )
            except Exception:
                log.exception(
                    "failed to send message to %s:%s",
                    message.chat_type,
                    message.chat_id,
                )
            else:
                # 只有真正发出去了才写入 MemoryStore
                try:
                    await asyncio.to_thread(
                        persist_assistant,
                        self._store,
                        self._embed,
                        chat_scope=message.chat_type,
                        chat_id=message.chat_id,
                        content=message.content,
                        at=message.at,
                        reply_to=message.reply_to,
                    )
                except Exception:
                    log.exception(
                        "failed to persist message for %s:%s",
                        message.chat_type,
                        message.chat_id,
                    )
            finally:
                self._outbox.task_done()

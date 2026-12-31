# connection.py (qq.conn) 创建并托管与qq的连接

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator, Awaitable, Callable

from core.conn.base import BaseConnection, DefaultConnection


MessageHandler = Callable[[str, dict], Awaitable[None]]
"""SDK 消息回调。参数为 (事件类型, 原始事件体)。"""


def create_connection(
    app_id: str,
    app_secret: str,
    on_message: MessageHandler,
) -> BaseConnection:
    """创建连接对象，但是暂不打开。"""
    return DefaultConnection(app_id, app_secret, on_message=on_message)


@asynccontextmanager
async def open_connection(
    connection: BaseConnection,
) -> AsyncIterator[BaseConnection]:
    """
    打开连接、启动 WebSocket；并在退出时有序关闭。
    
    应考虑先调用 `create_connection` 建立连接，再调用此函数进入上下文。
    """

    websocket = connection.get_websocket()

    await connection.open()
    try:
        websocket.start(
            connection.get_gateway_url(),
            asyncio.get_running_loop(),
        )
        yield connection
    finally:
        await websocket.async_stop()
        await connection.close()

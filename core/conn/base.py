# base.py (core.conn.base) 聚合连接层契约并提供默认实现

import logging
from pathlib import Path
from typing import Awaitable, Callable, Protocol

import httpx
from qqbot_agent_sdk import (
    DEFAULT_INTENTS,
    QQApiClient,
    QQWebSocket,
    WSCallbacks,
    WSSessionStore,
)

from .contracts.auth import Auth
from .contracts.http import Http
from .contracts.session import Session
from .contracts.ws import Ws

__all__ = ["BaseConnection", "DefaultConnection"]

# 默认落盘目录：仓库根目录下的 data/
_DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"


async def _ignore_message(event_type: str, data: dict) -> None:
    """未注入业务处理时的空实现。"""


class BaseConnection(Auth, Session, Ws, Http, Protocol):
    """连接层所需的全部能力：凭证、会话状态、连接回调、REST 通讯。"""

    def get_websocket(self) -> QQWebSocket:
        """返回已接好全部回调的 WebSocket 实例。"""
        ...


class DefaultConnection(BaseConnection):
    """BaseConnection 的默认实现。

    - 凭证由构造参数提供；
    - 会话状态直接落盘到 ``data/ws_sessions.json``，启动时自动恢复可续传的会话；
    - REST 传输层由 :meth:`open` / :meth:`close` 管理；
    - 连接回调只写日志。
    """

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        on_message: Callable[[str, dict], Awaitable[None]] | None = None,
        data_dir: str | Path | None = None,
    ) -> None:
        if not app_id or not app_secret:
            raise ValueError("app_id 与 app_secret 均不能为空")
        self._app_id = app_id
        self._app_secret = app_secret
        self._heartbeat_interval: float = 30.0
        self._log = logging.getLogger("qqbot.conn")
        self._on_message = on_message or _ignore_message

        self._api = QQApiClient(app_id=app_id, client_secret=app_secret)
        self._http: httpx.AsyncClient | None = None

        self._store = WSSessionStore(base_dir=str(data_dir or _DEFAULT_DATA_DIR))
        saved = self._store.get(self._app_id)
        if saved.is_resumable:
            self._session_id: str | None = saved.session_id
            self._seq: int | None = saved.seq
        else:
            self._session_id = None
            self._seq = None

        self._ws = QQWebSocket(
            callbacks=WSCallbacks(
                on_message_event=self._on_message,
                on_connected=self.on_connected,
                on_disconnected=self.on_disconnected,
                on_fatal_error=self.on_fatal_error,
                get_token=self.get_token,
                get_session=self.get_session,
                set_session=self.set_session,
                set_heartbeat_interval=self.set_heartbeat_interval,
                clear_token=self.clear_token,
                fail_pending=self.fail_pending,
                get_gateway_url=self.get_gateway_url,
            ),
            log_tag=f"QQBot:{app_id}",
        )

    # --- Impl BaseConnection --- #

    def get_websocket(self) -> QQWebSocket:
        return self._ws

    # --- Impl Auth --- #

    def get_app_id(self) -> str:
        return self._app_id

    def get_app_secret(self) -> str:
        return self._app_secret

    def get_token(self) -> str:
        # SDK 内部已实现缓存与过期刷新，可直接委托
        return self._api.ensure_token_sync()

    def clear_token(self) -> None:
        self._api.clear_token()

    # --- Impl Http --- #

    async def open(self) -> None:
        if self._http is not None:
            return
        self._http = httpx.AsyncClient()
        self._api.setup(self._http)

    async def close(self) -> None:
        http, self._http = self._http, None
        self._api.setup(None)
        if http is not None:
            await http.aclose()

    async def send_text(
        self,
        chat_type: str,
        chat_id: str,
        content: str,
        *,
        reply_to: str | None = None,
    ) -> str | None:
        result = await self._api.send_text(
            chat_type,
            chat_id,
            content,
            reply_to=reply_to,
            markdown=False,     # 默认禁用 md
        )
        return result.get("id") if isinstance(result, dict) else None

    def get_gateway_url(self) -> str:
        return self._api.get_gateway_url_sync()

    # --- Impl Session --- #

    def get_session(self) -> tuple[str | None, int | None]:
        return self._session_id, self._seq

    def set_session(self, session_id: str | None, seq: int | None) -> None:
        self._session_id, self._seq = session_id, seq
        if session_id is None:
            self._store.clear(self._app_id)
        else:
            self._store.save(
                self._app_id, session_id, seq=seq, intents=DEFAULT_INTENTS
            )

    # --- Impl Ws --- #

    def on_connected(self) -> None:
        self._log.info("WebSocket 已连接")

    def on_disconnected(self) -> None:
        self._log.warning("WebSocket 已断开，等待重连")

    def on_fatal_error(self, code: str, message: str) -> None:
        self._log.error("致命错误 %s: %s", code, message)

    def fail_pending(self, reason: str) -> None:
        self._log.warning("连接中断：%s", reason)

    def set_heartbeat_interval(self, interval: float) -> None:
        self._heartbeat_interval = float(interval)

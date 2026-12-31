# http.py (conn.contracts.http) 定义 REST 通讯与网关地址契约

from typing import Protocol, runtime_checkable


@runtime_checkable
class Http(Protocol):
    """能够调用 QQ REST 接口并通过网关地址建立连接"""

    async def open(self) -> None:
        """建立传输层，之后才能调用 :meth:`send_text` 与 :meth:`get_gateway_url`。

        必须在主循环中调用。重复调用不应产生副作用。
        """
        ...

    async def close(self) -> None:
        """释放传输层资源。

        可以重复调用；关闭后调用 :meth:`send_text` 应抛出异常。
        """
        ...

    async def send_text(
        self,
        chat_type: str,
        chat_id: str,
        content: str,
        *,
        reply_to: str | None = None,
    ) -> str | None:
        """发送一条文本消息。

        需要先调用 :meth:`open`。

        :param chat_type: 会话类型，取值 ``c2c``（单聊）、``group``（群聊）、
            ``guild``（频道）
        :param chat_id: 目标会话标识，随 ``chat_type`` 而定：
            ``c2c`` 为用户 openid，``group`` 为群 openid，``guild`` 为子频道 id
        :param content: 消息正文，按 markdown 发送；超过 4000 字会被截断
        :param reply_to: 要引用的消息 id；``c2c`` / ``group`` 为消息 id，
            ``guild`` 为 msg_id；``None`` 表示不引用
        :returns: 平台返回的消息 id；响应中取不到时为 ``None``
        :throws: 发送失败时抛出异常
        """
        ...

    def get_gateway_url(self) -> str:
        """获取 WebSocket 网关地址。

        同步方法，会在 SDK 的 WebSocket 线程中调用，允许阻塞；失败时抛出异常。
        需要先调用 :meth:`open`。
        """
        ...

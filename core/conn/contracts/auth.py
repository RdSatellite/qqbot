# auth.py (conn.contracts.auth) 定义身份验证契约

from typing import Protocol, runtime_checkable


@runtime_checkable
class Auth(Protocol):
    """能够获取 app_id 和 app_secret，并持有通讯 token"""

    def get_app_id(self) -> str:
        """获取 app_id"""
        ...

    def get_app_secret(self) -> str:
        """获取 app_secret"""
        ...

    def get_token(self) -> str:
        """获取通讯 token，必要时刷新。

        同步方法，可在任意线程调用（SDK 会在 WebSocket 线程中调用），允许阻塞。
        失败时抛异常，不得返回空字符串。
        """
        ...

    def clear_token(self) -> None:
        """丢弃已缓存的 token，下次 :meth:`get_token` 时重新换取。

        只清缓存，不发起请求。
        """
        ...

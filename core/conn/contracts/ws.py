# ws.py (conn.contracts.ws) 定义了 WebSocket 连接的回调契约

from typing import Protocol, runtime_checkable


@runtime_checkable
class Ws(Protocol):
    """能够接收 WebSocket 连接的生命周期事件。"""

    def on_connected(self) -> None:
        """连接已建立。

        READY 与 RESUMED 都会触发，无法据此区分新建会话还是恢复会话。
        """
        ...

    def on_disconnected(self) -> None:
        """连接已断开，即将重连。

        每轮重连只触发一次；主动停止与首次连接失败不会触发。
        """
        ...

    def on_fatal_error(self, code: str, message: str) -> None:
        """发生不可恢复的错误，连接不会再重试。

        :param code: 错误标识，如 ``qq_max_reconnect``、``qq_quick_disconnect``、
            ``qq_banned``
        :param message: 面向日志的说明
        """
        ...

    def fail_pending(self, reason: str) -> None:
        """连接中断，实现方应清理所有等待响应的挂起请求。

        :param reason: 中断原因，当前固定为 ``Connection interrupted``
        """
        ...

    def set_heartbeat_interval(self, interval: float) -> None:
        """记录心跳间隔（秒）。

        传入值已由 SDK 按 ``heartbeat_interval * 0.8`` 换算，实现方不得再次调整。
        实现可以是空操作。
        """
        ...

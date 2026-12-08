# session.py (conn.contracts.session) 定义了会话消息的处理

from typing import Optional, Protocol, Tuple, runtime_checkable


@runtime_checkable
class Session(Protocol):
    """能够存储会话状态"""

    def get_session(self) -> Tuple[Optional[str], Optional[int]]:
        """获取会话状态。

        :returns: (会话id, 会话轮次)
        """
        ...

    def set_session(self, session_id: Optional[str], seq: Optional[int]) -> None:
        """写入会话状态。

        :param session_id: 会话id，由服务端下发。
        :param seq: 本轮会话轮次，由服务端下发。
        """
        ...

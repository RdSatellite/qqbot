# event.py (app.agent.system.event) 定义等待到点后的唤醒事件

from dataclasses import dataclass

from app.event import Event, EventType, Key


@dataclass(frozen=True)
class WaitEvent(Event):
    """WaitEvent 表示一次等待到达唤醒时刻"""

    chat_scope: str
    chat_id: str
    _at: float

    @property
    def at(self) -> float:
        return self._at

    @property
    def key(self) -> Key:
        return (self.chat_id, self.chat_scope)   # 与 MessageEvent 同 key

    @classmethod
    def event_type(cls) -> EventType:
        return "wait"

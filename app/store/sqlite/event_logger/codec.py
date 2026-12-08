# codec.py (sqlite.event_logger.codec) 定义 Event 与日志行之间的编解码

import json
from dataclasses import asdict

from app.event import Event, MessageEvent


type EventFields = tuple[str, str, str, float, str]
"""编码后的日志字段：(event_id, event_type, key, at, payload)"""


def encode(event: Event) -> EventFields:
    payload = asdict(event) if isinstance(event, MessageEvent) else ...
    return (
        event_id(event),
        event.event_type(),
        json.dumps(event.key, ensure_ascii=False),
        event.at,
        json.dumps(payload, ensure_ascii=False),
    )


def decode(event_type: str, payload: str) -> Event:
    """把日志字段还原为 Event"""

    data = json.loads(payload)

    match event_type:
        case "message":
            return MessageEvent(**data)
        case _:
            raise ValueError(f"unsupported event type: {event_type!r}")


def event_id(event: Event) -> str:
    """事件在日志中的唯一标识"""
    match event:
        case MessageEvent():
            return event.message_id
        case _:
            raise TypeError(f"unsupported event: {type(event).__name__}")

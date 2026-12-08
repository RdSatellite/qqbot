# utils.py (app.store.tool.utils) 提供 store 工具的公共查询条件与格式化函数

from datetime import datetime

from sgllm.message import Role

from app.store.lancedb.history_messages import HistoryMessageData


_MAX_CONTENT = 400      # 单条消息返回给子代理时的最大字符数


def chat_where(chat_scope: str, chat_id: str) -> str:
    """按会话过滤的 where 条件（单引号转义）"""

    scope = chat_scope.replace("'", "''")
    chat = chat_id.replace("'", "''")
    return f"chat_scope = '{scope}' AND chat_id = '{chat}'"


def _parse_time(raw: str) -> float | None:
    """把 ISO 时间字符串转为 epoch 秒；空串返回 None。"""

    raw = raw.strip()
    if not raw:
        return None

    try:
        return datetime.fromisoformat(raw).timestamp()
    except ValueError:
        raise ValueError(
            f"无法识别的时间格式：{raw!r}，请使用 ISO 8601（如 2026-12-03）"
        ) from None


def time_where(start: str, end: str) -> str | None:
    """生成 time 列的 where 条件；无边界时返回 None。"""

    conditions = []

    start_at = _parse_time(start)
    if start_at is not None:
        conditions.append(f"time >= {start_at}")

    end_at = _parse_time(end)
    if end_at is not None:
        conditions.append(f"time <= {end_at}")

    return " AND ".join(conditions) or None


def _short(text: str) -> str:
    if len(text) <= _MAX_CONTENT:
        return text
    return text[:_MAX_CONTENT] + "…"


def format_message(data: HistoryMessageData) -> str:
    """把一条历史消息格式化为带行号、时间、说话人的文本。"""

    payload = data.payload
    stamp = datetime.fromtimestamp(payload.at).strftime("%Y-%m-%d %H:%M:%S")

    if payload.role == Role.ASSISTANT:
        speaker = "You"
    else:
        speaker = payload.user_name or payload.user_id or "Unknown"

    return f"#{data.id} [{stamp}] {speaker}: {_short(payload.content)}"

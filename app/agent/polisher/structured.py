# structured.py (polisher.structured) 提供带重试的结构化输出调用

import logging

from pydantic import BaseModel
from sgllm.llm.structured import StructuredLLM, StructuredReq


_DEFAULT_ATTEMPTS = 3

log = logging.getLogger("qqbot.polisher")


def send_structured[T: BaseModel](
    llm: StructuredLLM,
    req: StructuredReq[T],
    *,
    attempts: int = _DEFAULT_ATTEMPTS,
) -> T:
    """调用 send_structured；失败时最多尝试 attempts 次，最终失败则抛出最后一次异常。"""

    if attempts < 1:
        raise ValueError(f"attempts must be >= 1, got {attempts}")

    last: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            return llm.send_structured(req)
        except Exception as exc:
            last = exc
            log.warning(
                "structured output failed (attempt %d/%d): %s",
                attempt,
                attempts,
                exc,
            )

    assert last is not None
    raise last

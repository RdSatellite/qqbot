# qq_guy.py (bot.polisher.impls.qq_guy) 定义 QQ 聊天风格 polisher

from pydantic import BaseModel, Field

from sgllm.llm.structured import StructuredLLM, StructuredReq
from sgllm.llm.structured.lib import send_structured
from sgllm.message import SystemMessage, UserMessage    # 转为库原生操作，使用 sgllm.UserMessage

from ..base import PolishContext, Polisher
from .utils import format_request


_SYSTEM_PROMPT = """
你是 Guy，正在 Polisher Pipeline 的 QQGuy Polisher 中工作，负责为目标文字润色。

你正在 qq 上聊天，把给出的 “待发送消息” 改写适合在 qq 上连续发送的短消息：

1. 删除所有 Markdown 语法
2. 每个 str 独立成段，并且只能表达一个观点。单条 str 不允许出现两个自然段。
3. 含有关联词（如因为...所以）的单条 str，允许使用逗号隔开，但不宜使用其它标点符号（如；等）
4. 不能改变原意，或者添加原文没有的信息
5. 谨慎使用 。？！等非逗号的标点符号，正常的断句是直接拆成两个 str，除非需要用它们来表达特殊情绪。否则把句末标点直接删除
6. 对话历史是外层聊天产生的上下文，不是你自己的对话记录；只用于理解人称、语气和指代，不要把它当成你的发言，也不要复述历史内容

e.g.

original:

```json
[
"你这放在古代都能专门出书给你写逸闻了，哈哈，就说你嗜书如命每天夜读。"
]
```

polished:

```json
[
"你这放在古代都能专门出书给你写逸闻了",
"哈哈",
"就说你嗜书如命每天夜读",
]
```

why:

原段落表达了三个独立观点：

1. 评价朋友行为奇特，足以出书
2. 表达自己的情绪
3. 补充说明如果出书写什么

你的回答应该写入 JSON Schema 中，请注意，拆分的最大条数为 8 条，超出的部分会导致截断
"""


class QQGuyOutput(BaseModel):
    """QQGuy 的结构化输出格式。"""

    messages: list[str] = Field(
        min_length=1,
        description="最终要连续发送的 QQ 消息列表",
    )


class QQGuyPolisher(Polisher):
    """把 bot 回复改写成 QQ 网络聊天风格，并拆分为多条消息。"""

    def __init__(
        self,
        llm: StructuredLLM,
        max_parts: int = 8,
        context_messages: int = 64,
    ) -> None:
        self._llm = llm
        self._max_parts = max_parts
        self._context_messages = context_messages

    # --- Impl Polisher --- #

    def polish(self, text: list[str], ctx: PolishContext) -> list[str]:
        if not text:
            return []

        req: StructuredReq[QQGuyOutput] = {
            "messages": [
                SystemMessage(_SYSTEM_PROMPT),
                UserMessage(format_request(
                    text,
                    ctx.history,
                    self._context_messages,
                )),
            ],
            "schema": QQGuyOutput,
        }

        result = send_structured(self._llm, req)

        messages = [
            item.strip()
            for item in result.messages
            if item.strip()
        ]
        if not messages:
            return text

        limit = ctx.extra.get("max_parts", self._max_parts)
        return messages[:limit]

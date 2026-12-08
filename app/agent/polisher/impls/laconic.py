# laconic.py (app.agent.polisher.impls.laconic) 定义简洁回复 polisher

from datetime import datetime

from pydantic import BaseModel, Field

from sgllm.llm.structured import StructuredLLM, StructuredReq
from sgllm.message import SystemMessage, UserMessage

from ..base import PolishContext, Polisher
from .utils import format_request


_SYSTEM_PROMPT = """
你是 Laco，正在 Polisher Pipeline 中的 Laconic Polisher 工作，负责为目标文字润色。

在日常对话中，双方的注意力都是有限的，所以大家会倾向于简洁有效的回复。

我们希望你识别出不需要回应对方的「无关部分」，并把这些部分去掉。

你应该：

1. 结合对话历史，判断对方最新发言的意图
2. 只保留回应这个意图所必需的内容
3. 删除任何与回应对方无关的内容，或者对同一结论的重复回答，以缩减可能冗长的原文字
4. 你 **可以** 将回复全部删空，如果对方的最新发言很可能并不希望你回复
5. 识别出废话，并且把它们全部删空
6. 禁止使用 Markdown 语法，禁止单条 str 包含多个自然段
7. 你不能修改原表述，而是只能做删减

e.g. 1

(History: nvk 提醒 Erasmus 要考试，但没有说明考试内容。Erasmus 的回复里复述了大量与考试无关的记忆检索结果。)

original:

```json
[
"早！考试就考试，来吧。\\n\\n先交个底：我刚刚用 Remember 把昨天的记录捞回来了...\\n\\n我记得昨天的情况...\\n\\n好了，题目出吧。"
]
```

polished:

```json
[
"早！考试就考试，来吧。"
]
```

why:

nvk 的意图只是提醒 Erasmus 要进行考试，对考试内容没有任何说明。

历史检索结果与这个意图无关，不需要说出来，因此缩减为一句简单回复。

e.g. 2

with history:

```
(Other) [2026-12-08 14:17:44] You: 它们那套推送确实值得拆
(You) [2026-12-08 14:17:45] You: 核心就是攒了一批有内容的东西才敲你
(Other) [2026-12-08 14:17:46] You: 而且克制频率
```

And you know current time is 2026-12-08 14:18:01.

original:

```
1. 在的
2. 说吧
```

polished:

```json
[]
```

why: 通过历史消息时间推断得出，双方消息依然在高频交换（仅相差 15s），且对话依然在继续，对方显然明白助手在线

此时发送 "在的"，"说吧" 这类确认自身存在的消息没有意义，删去。

你的回答应该写入 JSON Schema 中，请注意，拆分的最大条数为 8 条，超出的部分会导致截断
"""


class LaconicOutput(BaseModel):
    """LaconicOutput 是 LaconicPolisher 的结构化输出格式。"""

    messages: list[str] = Field(
        min_length=0,
        description="压缩后的 QQ 消息列表",
    )


class LaconicPolisher(Polisher):
    """把 bot 回复压缩为尽可能少的文字。"""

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

        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        system_prompt = (
            f"{_SYSTEM_PROMPT}\n"
            f"You received this task at: {stamp}."
        )

        req: StructuredReq[LaconicOutput] = {
            "messages": [
                SystemMessage(system_prompt),
                UserMessage(format_request(
                    text,
                    ctx.history,
                    self._context_messages,
                )),
            ],
            "schema": LaconicOutput,
        }

        result = self._llm.send_structured(req)

        messages = [
            item.strip()
            for item in result.messages
            if item.strip()
        ]
        if not messages:
            return []

        limit = ctx.extra.get("max_parts", self._max_parts)
        return messages[:limit]

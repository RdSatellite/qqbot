# 提案：实现 `SmeilyPolisher`

## 目标

在 `app/agent/polisher/impls/smeily.py` 定义 `SmeilyPolisher`，为最终消息加入**一个**情绪符号：

1. 如果对方能从已有消息推断出 Assistant 接下来要说的话 → 删去后面的消息，用一个情绪符号替代；
2. 如果 Levelt 的**完整**预期变化里包含情绪需求 → 在开头或末尾追加一个情绪符号。

一次最多只操作一个符号。

## 依赖：Levelt 暴露完整 changes

`Smeily` 需要 Levelt 的完整预期变化（不是 encode 里按 style 截取后的子集）。

在 `levelt.py`：

```python
LEVELT_CHANGES_KEY = "levelt.changes"
```

`polish` 中，`reorganize` 之后：

```python
ctx.extra[LEVELT_CHANGES_KEY] = changes
return self.encode(...)
```

`PolishContext.extra` 在整条 pipeline 中是同一个 dict，因此后续 polisher 可以读取。

---

## `app/agent/polisher/impls/smeily.py`

```python
# smeily.py (polisher.impls.smeily) 定义情绪符号 Polisher

from typing import Literal

from pydantic import BaseModel, Field

from sgllm.llm.structured import StructuredLLM, StructuredReq
from sgllm.message import SystemMessage, UserMessage

from ..base import PolishContext, Polisher
from .levelt import LEVELT_CHANGES_KEY, _scene


type EmotionSymbol = Literal["^_^", ":)", ">_<!", ":(", "owo"]


_SMEILY_SYSTEM_PROMPT = """
你是 Smeily，负责在最终消息中加入情绪符号。

你会得到：场景、当前消息列表、以及 Levelt 的完整预期变化。

两种使用方式，最多只能使用一个情绪符号：

A. 如果对方很可能已经从之前的消息推断出 Assistant 接下来要说的话，
   删去从某条开始的后文，并用一个情绪符号替代。

B. 否则，如果预期变化中包含情绪需求（被理解、被认可、安慰、玩笑等），
   在开头或末尾追加一个情绪符号。

规则：

1. 最多一个情绪符号
2. 可用符号及其含义：
   ^_^ (happy)、:) (smile)、>_<! (noticed)、:( (sad)、owo (cute)
3. 符号必须与语境匹配
4. A 成立时优先使用 A
5. 不要输出任何解释或 Markdown
"""


class SmeilyOutput(BaseModel):
    action: Literal["none", "replace_tail", "prefix_symbol", "suffix_symbol"] = Field(
        description="none / replace_tail / prefix_symbol / suffix_symbol",
    )
    keep: int = Field(
        default=0,
        description="replace_tail 时保留前多少条消息；之后的删除并替换为符号",
    )
    symbol: EmotionSymbol | None = Field(
        default=None,
        description="要插入的情绪符号；action 为 none 时忽略",
    )


class SmeilyPolisher(Polisher):
    """在最终消息中加入至多一个情绪符号。"""

    def __init__(self, llm: StructuredLLM) -> None:
        self._llm = llm

    # --- Impl Polisher --- #

    def polish(self, text: list[str], ctx: PolishContext) -> list[str]:
        if not text:
            return []

        changes = ctx.extra.get(LEVELT_CHANGES_KEY, [])

        req: StructuredReq[SmeilyOutput] = {
            "messages": [
                SystemMessage(_SMEILY_SYSTEM_PROMPT),
                UserMessage(
                    f"[场景]\n"
                    f"{chr(10).join(_scene(ctx.history)) or '(None)'}\n\n"
                    f"[当前消息]\n"
                    + "\n".join(
                        f"{index}. {item}"
                        for index, item in enumerate(text, start=1)
                    )
                    + f"\n\n[Levelt 预期变化]\n"
                    f"{chr(10).join(changes) or '(None)'}"
                ),
            ],
            "schema": SmeilyOutput,
        }

        result = self._llm.send_structured(req)
        return _apply(text, result)


def _apply(text: list[str], output: SmeilyOutput) -> list[str]:
    """把 SmeilyOutput 应用到消息列表。"""

    if output.action == "none" or output.symbol is None:
        return list(text)

    if output.action == "prefix_symbol":
        return [output.symbol, *text]

    if output.action == "suffix_symbol":
        return [*text, output.symbol]

    # replace_tail
    keep = max(0, min(output.keep, len(text)))
    return [*text[:keep], output.symbol]
```

## 接入顺序

建议放在 pipeline 最后：

```python
polishers = [
    LeveltPolisher(llm, concept_cache, SYSTEM_PROMPT),
    LaconicPolisher(llm),
    QQGuyPolisher(llm),
    SmeilyPolisher(llm),
]
```

原因：

- Smeily 需要 Levelt 写入的完整 changes，`extra` 会一直保留；
- 放在最后，符号不会被后续 polisher 删除或拆散；
- 作用对象是最终要发送的消息列表。

## 行为与边界

- `text` 为空 → 返回 `[]`，不调用 LLM。
- Levelt 没有写入 changes → 按 `(None)` 处理，仍可执行 case 1。
- `replace_tail` 的 `keep` 会被夹到 `[0, len(text)]`；`keep=0` 表示整段替换为符号。
- 一次最多一个符号；`none` 时不插入。
- 符号由 Pydantic Literal 约束，非法符号会在解析阶段失败。
- 不加 `try/except`：异常直接向上抛出，遵循此前的失败策略。

## 验证（定稿后统一执行）

- case A：可推断的后文被删除，末尾是一个合法符号；
- case B：开头或末尾追加一个符号，消息内容保持不变；
- `none`：输出与输入完全相同；
- 空输入返回 `[]`；
- 输出中最多一个符号。

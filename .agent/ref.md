# 提案：ImmersePolisher

## 目标

在 `app/agent/polisher/impls/immerse.py` 定义 `ImmersePolisher`：

- 从 `PolishContext.history` 中找出会话里出现过的用户概念。
- 从 `RekoConceptCache` 读取这些概念的卡片。
- 使用给定的 Emma 提示词，调整原始意图：补充重点、删除不必要意图、重排优先级。
- 允许输出为空（表示当前不需要表达）。

## 概念来源

- 扫描 `QQUserMessage`：`user_id` → `user:<id>`，`user_name` → 展示名。
- 按最后一次出现位置取最近 `max_concepts` 个。
- `cache.get_by_concept(concept)` 取卡片，`KeyError` 跳过。
- 按提示词规则 2，**提示词中不出现 `user:...`**，只用展示名标注卡片。
- 群概念 `group:<chat_id>` 无法从 history 推导，暂不处理。

---

## `app/agent/polisher/impls/immerse.py`

```python
# immerse.py (polisher.impls.immerse) 定义结合 ConceptCache 的 Immerse Polisher

from pydantic import BaseModel, Field

from sgllm.llm.structured import StructuredLLM, StructuredReq
from sgllm.message import BaseMessage, SystemMessage, UserMessage

from app.agent.reko.cache.concept import RekoConceptCache
from core.message import QQUserMessage

from ..base import PolishContext, Polisher
from .utils import format_history


_MAX_CONCEPTS = 8
_CONTEXT_MESSAGES = 64


_SYSTEM_PROMPT = """
你是 Emma，正在 Polisher Pipeline 中工作。

你正在为「Assistant」工作，你需要结合已知的概念，使待处理的原始意图真正地 “加入” 到会话当中。

具体来说：

1. 通过所给概念，判断出「Assistant」和其它交谈者的核心利益和关注切入点；
2. 推断此时最应当优先关注的意图，形成认知重点。如果你认为原始意图中已经具有，把它放在优先的顺序，如果没有，就添加它；
3. 推断此时「Assistant」可能不应当、或者不必要表达的意图，并把它们从原始意图中删去；

规则：

1. 你所知的概念均为背景知识，禁止复述；
2. 禁止输入任何内部概念，如 user:... ；
3. 不要添加上下文中不存在的概念；
4. 根据你的工作内容，将原始意图偏转为最符合所给概念的形态；
5. 禁止使用 Markdown
"""


class ConceptCacheOutput(BaseModel):
    """ImmersePolisher 的结构化输出。"""

    messages: list[str] = Field(
        description="调整后的意图列表；允许删除、添加或重排，也允许为空",
    )


class ImmersePolisher(Polisher):
    """结合 ConceptCache 中的概念，把原始意图调整到当前会话。"""

    def __init__(
        self,
        cache: RekoConceptCache,
        llm: StructuredLLM,
        max_concepts: int = _MAX_CONCEPTS,
        context_messages: int = _CONTEXT_MESSAGES,
    ) -> None:
        self._cache = cache
        self._llm = llm
        self._max_concepts = max_concepts
        self._context_messages = context_messages

    # --- Impl Polisher --- #

    def polish(self, text: list[str], ctx: PolishContext) -> list[str]:
        if not text:
            return []

        cards = self._concept_cards(ctx.history)
        if not cards:
            return text

        intended = "\n".join(
            f"{index}. {item}"
            for index, item in enumerate(text, start=1)
        )

        req: StructuredReq[ConceptCacheOutput] = {
            "messages": [
                SystemMessage(_SYSTEM_PROMPT),
                UserMessage(
                    f"[已知概念]\n{cards}\n\n"
                    f"[对话历史]\n"
                    f"{format_history(ctx.history, self._context_messages)}\n\n"
                    f"[原始意图]\n{intended}"
                ),
            ],
            "schema": ConceptCacheOutput,
        }

        try:
            result = self._llm.send_structured(req)
        except Exception:
            return text

        # 允许为空：由后续 pipeline / empty_reply 处理
        return [
            item.strip()
            for item in result.messages
            if item.strip()
        ]

    # --- Concepts --- #

    def _concept_cards(self, history: list[BaseMessage]) -> str:
        """读取历史中出现过的用户概念卡片。"""

        names: dict[str, str] = {}
        last_seen: dict[str, int] = {}

        for index, message in enumerate(history):
            if not isinstance(message, QQUserMessage):
                continue
            if not message.user_id or not message.user_name:
                continue

            names[message.user_id] = message.user_name
            last_seen[message.user_id] = index

        selected = sorted(
            names,
            key=lambda user_id: last_seen[user_id],
            reverse=True,
        )[: self._max_concepts]

        blocks = []
        for user_id in selected:
            concept = f"user:{user_id}"
            try:
                card = self._cache.get_by_concept(concept)
            except KeyError:
                continue

            blocks.append(f"- {names[user_id]}:\n{card}")

        return "\n\n".join(blocks)
```

## 接入（不在本文件范围）

```python
polishers = [
    ImmersePolisher(concept_cache, llm),
    LaconicPolisher(llm),
    QQGuyPolisher(llm),
]
```

放在最前：先让意图进入当前会话语境，再做压缩与 QQ 风格拆分。

## 行为与边界

- 没有用户概念、或全部没有卡片 → 原样返回 `text`。
- 单个卡片缺失 → 跳过该概念。
- LLM 调用失败 → 原样返回，不中断 pipeline。
- 输出允许为空；最终由 pipeline 的 `empty_reply` 处理。
- 提示词不包含 `user:...`；同名用户只按展示名展示，可能出现重复标签。
- 只覆盖 `user:<id>`；群概念暂不处理。
- 每次 polish 多一次结构化 LLM 调用。

## 验证（定稿后统一执行）

- `python -m compileall app/agent/polisher/impls`
- 用假 cache 与含两个 `QQUserMessage` 的 history，确认卡片块包含两个展示名。
- 卡片缺失 / LLM 抛错时返回原始 text。
- 模型返回空列表时，`polish` 返回 `[]`（不回退到原始 text）。

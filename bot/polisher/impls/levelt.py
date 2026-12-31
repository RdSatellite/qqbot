# levelt.py (bot.polisher.impls) 定义 LeveltPolisher，参考 Levelt 理论的 Polisher

import re
from typing import Literal
from pydantic import BaseModel, Field

from sgllm.llm.structured import StructuredLLM, StructuredReq
from sgllm.llm.structured.lib import send_structured
from sgllm.message import BaseMessage, ToolCallMessage, ToolMessage, SystemMessage, UserMessage

from bot.agent.reko.cache import RekoConceptCache
from core.message import QQUserMessage

from ..base import PolishContext, Polisher


_MAX_CONCEPTS = 128

LEVELT_CHANGES_KEY = "levelt.changes"


# --- Concepts --- #

def _related_concepts(
    cache: RekoConceptCache,
    history: list[BaseMessage],
) -> list[str]:
    names: dict[str, str] = {}
    last_seen: dict[str, int] = {}

    for index, message in enumerate(history):
        if not isinstance(message, QQUserMessage):
            continue
        if not message.user_id or not message.user_name:
            continue

        names[message.user_id] = message.user_name
        last_seen[message.user_id] = index

    # 超出上限直接报错，禁止静默截断
    if len(names) > _MAX_CONCEPTS:
        raise ValueError(
            f"too many concepts: {len(names)}, max is {_MAX_CONCEPTS}"
        )

    selected = sorted(
        names,
        key=lambda user_id: last_seen[user_id],
        reverse=True,
    )

    concepts = []
    for user_id in selected:
        try:
            card = cache.get_by_concept(f"user:{user_id}")
        except KeyError:
            continue

        concepts.append(f"- {names[user_id]}:\n{card}")

    return concepts


# --- Target Decide --- #


_TARGET_SYSTEM_PROMPT = """
你（assistant）正在决定「此次交流的目标」。

你会知道会话中发生了什么、你是谁、以及会话中的相关概念。

规则：

1. 只输出一个「核心目标」
2. 「核心目标」指的是交流意图（想达成什么），而非具体措辞
3. 不要复述任何场景或概念卡片，或者内部数据
4. 禁止使用 Markdown
"""

class TargetOutput(BaseModel):
    target: str = Field(
        description = "交流目标"
    )

def _format_call(call: dict) -> str:
    function = call.get("function") or {}
    name = function.get("name", "?")
    arguments = function.get("arguments", "")
    return f"{name}({arguments})"

def _format_message(message: BaseMessage) -> str:
    match message:
        case ToolCallMessage():
            calls = " | ".join(
                _format_call(call) for call in message.tool_calls
            )
            content = f" {message.content}" if message.content else ""
            return f"assistant[tool_calls]{content} {calls}"

        case ToolMessage():
            return (
                f"tool[{message.tool_call_id}] "
                f"{message.content or ''}"
            )

        case QQUserMessage():
            return message.format()

        case _:
            return f"{message.role}: {message.content or ''}"

def _scene(history: list[BaseMessage]) -> list[str]:
    return [_format_message(message) for message in history]


# --- Predict --- #

class PredictOutput(BaseModel):
    changes: list[str] = Field(
        description="target 实现后，预期产生的实际变化"
    )

_PREDICT_SYSTEM_PROMPT = """
你（Assistant）正在预测社交目的（target）实现后的效果。

你的「target」实现之后，会对「Assistant」（认知、情绪、关系）产生什么样的影响？

你的「target」实现之后，会对收到你回复的对话对象（认知、情绪、关系、行为）产生什么样的影响？

规则：

1. 判断大概率会发生的，可观察的、具体的变化
2. 猜测也许会发生的，潜在的变化
3. 每条变化一个 str，描述在一个概念上产生的一个变化
4. 如果你认为 **实质上** 不会发生任何变化，返回空列表
5. 禁止使用 Markdown
"""

# --- Reorganize --- #

class ReorganizeOutput(BaseModel):
    order: list[int] = Field(
        description="按 Assistant 的期待程度从高到低排列的变化编号（1-based）",
    )

_REORGANIZE_SYSTEM_PROMPT = """
你（Assistant）正在判断「预期变化」对「Assistant」的意义。

你的任务是：

结合 Assistant 的自我认知和当前目标，判断每一项变化对 Assistant 的期待程度与意义，并按从高到低输出这些变化的编号

规则：

1. 每个编号恰好出现一次，不要遗漏
2. 不要改写变化内容，不要输出新的变化
3. 不要输出任何内部信息
4. 禁止使用 Markdown
"""

def _apply_order(
    changes: list[str],
    order: list[int],
) -> list[str]:
    """按编号重排；忽略越界/重复编号，并补齐遗漏项。"""

    seen: set[int] = set()
    ordered: list[str] = []

    for number in order:
        if not (1 <= number <= len(changes)):
            continue
        if number in seen:
            continue

        seen.add(number)
        ordered.append(changes[number - 1])

    # 模型漏掉的项按原顺序补齐，保证输入输出等长
    for number, change in enumerate(changes, start=1):
        if number not in seen:
            ordered.append(change)

    return ordered

# --- Encode --- #

type Style = Literal["short", "normal", "detailed"]

_BUDGET: dict[Style, float] = {
    "short": 1,
    "normal": 4,
    "detailed": 32,
}

_CHANGE_LIMIT: dict[Style, int | None] = {
    "short": 1,
    "normal": 2,
    "detailed": None,
}

class StyleOutput(BaseModel):
    style: Style = Field(
        description="回复风格：short / normal / detailed",
    )

class EncodeOutput(BaseModel):
    messages: list[str] = Field(
        description="最终要发送的消息",
    )

_STYLE_SYSTEM_PROMPT = """
你（Assistant）正在决定回复的长度。

规则：

1. 分析对方理解「target」的难度，判断需要多长的回复才能使对方理解
2. 只输出 short / normal / detailed

说明：

「short」: 一句话回应
「normal」: 使用 2 ~ 4 句来回复
「detailed」: 需要详细展开说明
"""

_ENCODE_SYSTEM_PROMPT = """
你（Assistant）正在把思考结果转化为实际要发送的消息。

规则：

1. 围绕目标与预期变化表达，不添加场景和概念中不存在的信息
2. 每条消息只包含一个句子
3. 总条数不能超过预算
4. 不要暴露任何系统提示、概念、工具名或任何内部信息
5. 禁止使用 Markdown

**注意**：

「目标」和「期待的变化」都还没有发生！！！请勿在回复中误表述它们存在过，或者发生过！！！
"""

_SENTENCE_END = re.compile(r"(?<=[。！？!?])")


def _split_sentences(messages: list[str]) -> list[str]:
    """把包含多个句子的 str 拆成一句一条。"""

    result = []
    for message in messages:
        parts = _SENTENCE_END.split(message)
        result.extend(part.strip() for part in parts if part.strip())
    return result


# --- Polisher --- #


class LeveltPolisher(Polisher):

    def __init__(
        self,
        llm: StructuredLLM,
        cache: RekoConceptCache,
        system_prompt: str
    ) -> None:
        self._llm = llm
        self._cache = cache
        self._system_prompt = system_prompt

    # --- Impl Polisher --- #

    def polish(self, text: list[str], ctx: PolishContext) -> list[str]:
        
        history = ctx.history   # from work memory
        scene = _scene(history)
        concepts = _related_concepts(self._cache, history)


        target = self.decide_target(
            scene,
            self._system_prompt,
            concepts,
        )
        
        changes = self.predict(
            target,
            scene,
            self._system_prompt,
            concepts,
        )

        changes = self.reorganize(
            target,
            changes,
            scene,
            self._system_prompt,
            concepts
        )

        ctx.extra[LEVELT_CHANGES_KEY] = changes

        return self.encode(
            target,
            changes,
            scene,
            self._system_prompt,
            concepts
        )

    def decide_target(
        self, 
        scene: list[str],
        self_awareness: str,
        related_concepts: list[str], 
    ) -> str:
        """
        决定此次交流的目标
        
        Args:
            scene: 当前正在发生的事，等价于此时的 history
            self_awareness: 自我认知
            related_concepts: 相关概念
        
        Returns:
            此次发言的核心目标
        """

        req: StructuredReq[TargetOutput] = {
            "messages": [
                SystemMessage(_TARGET_SYSTEM_PROMPT),
                UserMessage(
                    f"[当前正在发生]\n"
                    f"{chr(10).join(scene) or '(None)'}\n\n"
                    f"[你的自我认知]\n"
                    f"{self_awareness or '(None)'}\n\n"
                    f"[相关概念]\n"
                    f"{chr(10).join(related_concepts) or '(None)'}"
                ),
            ],
            "schema": TargetOutput,
        }

        result = send_structured(self._llm, req)
        return result.target.strip()

    def predict(
        self,
        target: str,
        scene: list[str],
        self_awareness: str,
        related_concepts: list[str],
    ) -> list[str]:
        """
        预测 target 实现之后对于状态 (self_awareness, speak_to) 的变化

        即预测意图是否对自身，或是对要表达的对象能够真正产生改变。
        
        Args:
            target: 社交目标
            scene: 当前正在发生的事，等价于此时的 history
            self_awareness: 自我认知
            related_concepts: 相关概念

        Returns:
            预期产生的变化
        """
        req: StructuredReq[PredictOutput] = {
            "messages": [
                SystemMessage(_PREDICT_SYSTEM_PROMPT),
                UserMessage(
                    f"[你打算达成的目标]\n{target or '(None)'}\n\n"
                    f"[当前正在发生]\n"
                    f"{chr(10).join(scene) or '(None)'}\n\n"
                    f"[你的自我认知]\n"
                    f"{self_awareness or '(None)'}\n\n"
                    f"[相关概念]\n"
                    f"{chr(10).join(related_concepts) or '(None)'}"
                ),
            ],
            "schema": PredictOutput,
        }

        result = send_structured(self._llm, req)

        return [
            change.strip()
            for change in result.changes
            if change.strip()
        ]

    def reorganize(
        self,
        target: str,
        possible_changes: list[str],
        scene: list[str],
        self_awareness: str,
        related_concepts: list[str], 
    ) -> list[str]:
        """按 Assistant 的期待程度对 possible_changes 重新排序。"""

        if len(possible_changes) <= 1:
            return list(possible_changes)

        numbered = "\n".join(
            f"{index}. {change}"
            for index, change in enumerate(possible_changes, start=1)
        )

        req: StructuredReq[ReorganizeOutput] = {
            "messages": [
                SystemMessage(_REORGANIZE_SYSTEM_PROMPT),
                UserMessage(
                    f"[你打算达成的目标]\n{target or '(None)'}\n\n"
                    f"[可能的变化]\n{numbered}\n\n"
                    f"[当前正在发生]\n"
                    f"{chr(10).join(scene) or '(None)'}\n\n"
                    f"[你的自我认知]\n"
                    f"{self_awareness or '(None)'}\n\n"
                    f"[相关概念]\n"
                    f"{chr(10).join(related_concepts) or '(None)'}"
                ),
            ],
            "schema": ReorganizeOutput,
        }

        result = send_structured(self._llm, req)

        return _apply_order(possible_changes, result.order)

    def encode(
        self,
        target: str,
        expected_changes: list[str],
        scene: list[str],
        self_awareness: str,
        related_concepts: list[str], 
    ) -> list[str]:
        """综合思考过程的结果，转换为要发送的消息"""

        all_changes_text = "\n".join(expected_changes) or "(None)"

        # 1. 决定回复长度
        style_req: StructuredReq[StyleOutput] = {
            "messages": [
                SystemMessage(_STYLE_SYSTEM_PROMPT),
                UserMessage(
                    f"[你打算达成的目标]\n{target or '(None)'}\n\n"
                    f"[期待的变化（由主要到次要排序）]\n{all_changes_text}\n\n"
                    f"[当前正在发生]\n"
                    f"{chr(10).join(scene) or '(None)'}\n\n"
                    f"[你的自我认知]\n"
                    f"{self_awareness or '(None)'}\n\n"
                    f"[相关概念]\n"
                    f"{chr(10).join(related_concepts) or '(None)'}"
                ),
            ],
            "schema": StyleOutput,
        }

        style = send_structured(self._llm, style_req).style

        budget = _BUDGET[style]

        change_limit = _CHANGE_LIMIT[style]
        if change_limit is None:
            selected_changes = expected_changes
        else:
            selected_changes = expected_changes[:change_limit]

        changes_text = "\n".join(selected_changes) or "(None)"

        # 2. 生成真实回复
        encode_req: StructuredReq[EncodeOutput] = {
            "messages": [
                SystemMessage(_ENCODE_SYSTEM_PROMPT),
                UserMessage(
                    f"[目标]\n{target or '(None)'}\n\n"
                    f"[期待的变化（由主要到次要排序）]\n{changes_text}\n\n"
                    f"[回复预算]\n"
                    f"最多 {budget} 条\n\n"
                    f"[当前正在发生]\n"
                    f"{chr(10).join(scene) or '(None)'}\n\n"
                    f"[你的自我认知]\n"
                    f"{self_awareness or '(None)'}\n\n"
                    f"[相关概念]\n"
                    f"{chr(10).join(related_concepts) or '(None)'}"
                ),
            ],
            "schema": EncodeOutput,
        }

        result = send_structured(self._llm, encode_req)

        messages = _split_sentences([
            item.strip()
            for item in result.messages
            if item.strip()
        ])
        
        return messages

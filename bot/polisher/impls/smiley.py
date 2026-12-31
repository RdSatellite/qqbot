# smiley.py (polisher.impls.smiley) 定义情绪符号 Polisher

from typing import Literal

from pydantic import BaseModel, Field

from sgllm.llm.structured import StructuredLLM, StructuredReq
from sgllm.llm.structured.lib import send_structured
from sgllm.message import SystemMessage, UserMessage

from ..base import PolishContext, Polisher
from .levelt import LEVELT_CHANGES_KEY, _scene


type Emotion = Literal["happy", "smile", "noticed", "sad", "cute"]

_EMOTION_SYMBOL: dict[Emotion, str] = {
    "happy": "^_^",
    "smile": ":)",
    "noticed": ">_<!",
    "sad": ":(",
    "cute": "owo",
}


_SMILEY_SYSTEM_PROMPT = """
你是 Smile，负责在最终消息中加入情绪符号。

你会得到：场景、当前消息列表、以及 Levelt 的完整预期变化。

两种使用方式，最多只能使用一个情绪词：

A. 如果对方很可能已经从之前的消息推断出 Assistant 接下来要说的话，
   删去从某条开始的后文，并用一个情绪词替代。

B. 否则，如果预期变化中包含情绪需求（被理解、被认可、安慰、玩笑等），
   在开头或末尾追加一个情绪词。

规则：

1. 最多一个情绪词
2. 可用情绪词：happy (开心)、smile (微笑)、noticed (注意到了)、sad (难过)、cute (可爱)
3. 情绪词必须与语境匹配
4. A 成立时优先使用 A
5. 不要输出任何解释或 Markdown

说明：

你 **可以** 不保留任何信息，而留下一个情绪符号。如果你确实认为对方理解，所以不需要多余的表达！
"""


class SmileyOutput(BaseModel):
    action: Literal[
        "none",
        "replace_tail",
        "prefix_symbol",
        "suffix_symbol",
    ] = Field(
        description="none / replace_tail / prefix_symbol / suffix_symbol",
    )
    keep: int = Field(
        default=0,
        description="replace_tail 时保留前多少条消息；之后的删除并替换为符号",
    )
    emotion: Emotion | None = Field(
        default=None,
        description="要插入的情绪词；action 为 none 时忽略",
    )


class SmileyPolisher(Polisher):
    """在最终消息中加入至多一个情绪符号。"""

    def __init__(self, llm: StructuredLLM) -> None:
        self._llm = llm

    # --- Impl Polisher --- #

    def polish(self, text: list[str], ctx: PolishContext) -> list[str]:
        if not text:
            return []

        changes = ctx.extra.get(LEVELT_CHANGES_KEY, [])

        req: StructuredReq[SmileyOutput] = {
            "messages": [
                SystemMessage(_SMILEY_SYSTEM_PROMPT),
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
            "schema": SmileyOutput,
        }

        result = send_structured(self._llm, req)
        return _apply(text, result)


def _apply(text: list[str], output: SmileyOutput) -> list[str]:
    """把 SmileyOutput 应用到消息列表。"""

    if output.action == "none" or output.emotion is None:
        return list(text)

    symbol = _EMOTION_SYMBOL[output.emotion]

    if output.action == "prefix_symbol":
        return [symbol, *text]

    if output.action == "suffix_symbol":
        return [*text, symbol]

    # replace_tail
    keep = max(0, min(output.keep, len(text)))
    return [*text[:keep], symbol]

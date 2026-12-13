# claim.py (core.reko.claim) 定义 claim 的领域模型、规范化与校验

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Literal, get_args


type ConceptType = Literal["user", "group", "assistant", "unknown"]
type ClaimStatus = Literal["active", "superseded"]
type ConfidenceLevel = Literal[
    "spec",         # 猜想，无任何证据
    "maybe",        # 仅间接证据表明
    "prob",         # 直接证据显示
    "certain",      # 大量证据表明，且被对象直接明确陈述
]


def _literal_values(alias: Any) -> frozenset[str]:
    """把 PEP 695 的 Literal 类型别名展开成取值集合。

    ``type X = Literal[...]`` 产生的是 TypeAliasType，``get_args`` 直接作用
    在它上面会得到空元组，需要先取 ``__value__``。
    """

    value = getattr(alias, "__value__", alias)
    return frozenset(get_args(value))


CONFIDENCE_LEVELS: frozenset[str] = _literal_values(ConfidenceLevel)
CONCEPT_TYPES: frozenset[str] = _literal_values(ConceptType)

_WHITESPACE = re.compile(r"\s+")


@dataclass
class Claim:
    """Claim 表示单条原子论断"""

    concept: str                # user:<id> / group:<id>
    concept_type: ConceptType
    text: str                   # 原文
    claim_hash: str             # 去重键
    at: float                   # 最后一次被提及的时间
    confidence: ConfidenceLevel # 信心水平

    status: ClaimStatus = "active"
    subject: str | None = None
    predicate: str | None = None
    object: str | None = None

    evidence: str = ""          # 临时定义，也许 evidence 应该只依赖于 history

    first_seen: float = 0.0
    superseded_by: str | None = None

    # 嵌入向量只用于写入；不进入 payload JSON（由 vector 列单独保存）
    vector: list[float] = field(default_factory=list, repr=False, compare=False)


def normalize_text(text: str) -> str:
    """压缩空白，去掉首尾空格"""

    return _WHITESPACE.sub(" ", text).strip()


def claim_hash(concept: str, text: str) -> str:
    """(concept, 规范化文本) 的去重键"""

    raw = f"{concept}\n{normalize_text(text)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def concept_type_of(concept: str) -> ConceptType:
    """从 concept 字符串解析类型，无法识别时返回 unknown"""

    if concept in ("me", "reko"):
        return "assistant"

    kind, _, ident = concept.partition(":")
    if kind in CONCEPT_TYPES and ident:
        return kind

    return "unknown"

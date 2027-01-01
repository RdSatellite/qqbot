# data.py (phrase.store) 定义 Phrase 的存储数据

from dataclasses import asdict, dataclass, field
from typing import Any

from sgllm.store import Vector, VectorData

from .schema import EMBED_DIM


@dataclass
class PhraseRecord:
    """一条 Phrase 记录（持久化载荷）"""

    original: str
    pattern: str
    answer_to: str
    demand: str
    emotion: str

    # 嵌入向量只用于写入；不进入 payload JSON（由 vector 列单独保存）
    vector: Vector = field(default_factory=list, repr=False, compare=False)


@dataclass
class PhraseData(VectorData[PhraseRecord]):
    """LanceDB 中的 phrases 行"""

    id: int | None
    payload: PhraseRecord

    # --- Impl VectorData --- #

    @classmethod
    def serialize_payload(cls, payload: PhraseRecord) -> dict[str, Any]:
        raw = asdict(payload)
        raw.pop("vector", None)     # 向量由 vector 列保存
        return raw

    @classmethod
    def deserialize_payload(cls, raw: dict[str, Any]) -> PhraseRecord:
        return PhraseRecord(**raw)

    @classmethod
    def get_vector(cls, payload: PhraseRecord) -> Vector:
        if len(payload.vector) != EMBED_DIM:
            raise ValueError(
                f"vector must have {EMBED_DIM} dims, got {len(payload.vector)}"
            )
        return payload.vector

# data.py (lancedb.reko_claims.data) 定义 reko_claims 的存储数据

from dataclasses import asdict, dataclass
from typing import Any

from sgllm.store import HybridData, Vector

from core.reko.claim import Claim

from .schema import EMBED_DIM


@dataclass
class ClaimData(HybridData[Claim]):
    """LanceDB 中的 reko_claims 行。"""

    id: int | None
    payload: Claim

    # --- Impl VectorData --- #

    @classmethod
    def serialize_payload(cls, payload: Claim) -> dict[str, Any]:
        raw = asdict(payload)
        raw.pop("vector", None)     # 向量由 vector 列保存
        return raw

    @classmethod
    def deserialize_payload(cls, raw: dict[str, Any]) -> Claim:
        return Claim(**raw)

    @classmethod
    def get_vector(cls, payload: Claim) -> Vector:
        if len(payload.vector) != EMBED_DIM:
            raise ValueError(
                f"vector must have {EMBED_DIM} dims, got {len(payload.vector)}"
            )
        return payload.vector

    # --- Impl HasText --- #

    @classmethod
    def text_column(cls) -> str:
        return "text"

    @classmethod
    def get_text(cls, payload: Claim) -> str:
        return payload.text

    # --- Reko Meta --- #

    @classmethod
    def concept_column(cls) -> str:
        return "concept"

    @classmethod
    def get_concept(cls, payload: Claim) -> str:
        return payload.concept

    @classmethod
    def concept_type_column(cls) -> str:
        return "concept_type"

    @classmethod
    def get_concept_type(cls, payload: Claim) -> str:
        return payload.concept_type

    @classmethod
    def claim_hash_column(cls) -> str:
        return "claim_hash"

    @classmethod
    def get_claim_hash(cls, payload: Claim) -> str:
        return payload.claim_hash

    @classmethod
    def status_column(cls) -> str:
        return "status"

    @classmethod
    def get_status(cls, payload: Claim) -> str:
        return payload.status

    @classmethod
    def time_column(cls) -> str:
        return "at"

    @classmethod
    def get_time(cls, payload: Claim) -> float:
        """最近一次被提及的时间（epoch 秒）"""
        return payload.at

# lib.py (app.store.lancedb.reko_claims.lib) 提供 reko_claims 的读写能力

from lancedb.query import ColumnOrdering
from sgllm.embed import BaseEmbeddingFunction

from core.reko.claim import Claim

from ..client import LanceDBStore
from .data import ClaimData
from .schema import TABLE_NAME


def _concept_where(concept: str) -> str:
    """按 concept 过滤的 where 条件（单引号转义）"""

    escaped = concept.replace("'", "''")
    return f"concept = '{escaped}'"


def write_claims(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    claims: list[Claim],
) -> list[int]:
    """批量写入 claim，返回写入的 id 列表"""

    if not claims:
        return []

    vectors = embed([claim.text for claim in claims])
    for claim, vector in zip(claims, vectors):
        claim.vector = vector

    return store.batch_set(
        TABLE_NAME,
        [ClaimData(None, claim) for claim in claims],
    )


def upsert_claims(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    claims: list[Claim],
) -> list[int]:
    """按 (concept, claim_hash) 覆盖写入 claim"""

    if not claims:
        return []

    table = store.client.open_table(TABLE_NAME)

    for claim in claims:
        concept = claim.concept.replace("'", "''")
        claim_hash = claim.claim_hash.replace("'", "''")
        table.delete(
            f"concept = '{concept}' AND claim_hash = '{claim_hash}'"
        )

    return write_claims(store, embed, claims)


def search_claims(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    concept: str | None,
    query: str,
    limit: int = 8,
) -> list[tuple[ClaimData, float]]:
    """在某个 concept 下做混合检索；concept 为 None 时跨全部 concept"""

    where = _concept_where(concept) if concept else None

    return store.get_by_hybrid(
        TABLE_NAME,
        query,
        embed(query),
        ClaimData,
        limit=limit,
        where=where,
    )


def get_claim(
    store: LanceDBStore,
    concept: str,
    claim_hash: str,
) -> ClaimData | None:
    """按 (concept, claim_hash) 读取一条 claim"""

    escaped = claim_hash.replace("'", "''")
    rows = store.get_by_filter(
        TABLE_NAME,
        ClaimData,
        where=f"{_concept_where(concept)} AND claim_hash = '{escaped}'",
        limit=1,
    )
    return rows[0] if rows else None


def claims_of(
    store: LanceDBStore,
    concept: str,
    limit: int = 32,
) -> list[ClaimData]:
    """按时间倒序读取某个 concept 下的 claim"""

    return store.get_by_filter(
        TABLE_NAME,
        ClaimData,
        where=_concept_where(concept),
        order_by=[
            ColumnOrdering(
                column_name=ClaimData.time_column(),
                ascending=False,
            )
        ],
        limit=limit,
    )

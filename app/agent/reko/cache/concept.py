# concept.py (reko.cache.concept) 定义 Reko System 的 Concept 缓存

import asyncio
import logging
from datetime import datetime

from lancedb.query import ColumnOrdering
from pydantic import BaseModel, Field

from sgllm.llm.structured import StructuredLLM, StructuredReq
from sgllm.message import (
    SystemMessage,
    UserMessage,
)

from app.store import LanceDBStore
from app.store.lancedb.reko_claims import TABLE_NAME, ClaimData

log = logging.getLogger("qqbot.reko.cache")


# --- Ctx Check --- #


_WARN_CLAIMS = 512      # 告警 cliams 值，约 33k，超出时质量可能会下降，基于估算
_MAX_CLAIMS = 2048      # 超出预期范围，报错


class ConceptContextOverflow(RuntimeError):
    """Active claims 超出上下文预算"""


def _check_ctx_window(claims: list[ClaimData]) -> None:
    """检查当前 claims 是否超出上下文预算"""

    cnt = len(claims)

    if cnt >= _MAX_CLAIMS:
        raise ConceptContextOverflow(
            f"{cnt} active claims exceeded limit {_MAX_CLAIMS}"
        )

    if cnt >= _WARN_CLAIMS:
        log.warning(
            "%d active claims reached warning line %d; "
            "consider revisit the concept card strategy",
            cnt,
            _WARN_CLAIMS,
        )


# --- Concept Cache Generate Sub-Task --- #


type Concept = str
type ConceptCache = str         # 即对所有 active claims 做有损语义压缩，成为 ConceptCache


class ConceptCacheOutput(BaseModel):
    """ConceptCacheOutput 即 ConceptCache 的输出结构"""

    result: str = Field(
        min_length = 1,
        description = "对于 concept 的完整认识"
    )


_CACHE_SYSTEM_PROMPT = """
你是 Reko，负责根据同一个 concept 下的所有 active claims，刻画出此 concept 的形象。

规则：
1. 只依据给出的 claims，不补充 claims 之外的信息
2. 保留置信度差异；证据不足的内容要明确标为不确定
3. 合并重复与同义论断，优先采纳时间更新、置信度更高的版本
4. 冲突且无法判定时，明确写出「存在矛盾 / 待确认」
5. 优先回答 「他（它）是谁（什么）？」，若无法回答，请明确指出
6. 其余内容按「身份与职责 / 偏好与习惯 / 关系 / 进行中的主题 / 不确定项」组织，
   没有内容的小节可以省略
7. 使用简洁中文，不要使用 Markdown，也不要机械复述 claims
8. 卡片应控制在 400 字以内
"""


_CONFIDENCE_ORDER = {
    "certain": 0,
    "very likely": 1,
    "prob": 2,
    "maybe": 3,
    "spec": 4,
}


def _format_claims(claims: list[ClaimData]) -> str:
    """渲染 claims，并按照置信度与时间排序"""

    ordered = sorted(
        claims,
        key = lambda data: (
            _CONFIDENCE_ORDER.get(data.payload.confidence, len(_CONFIDENCE_ORDER)),
            -data.payload.at,
        ),
    )

    return "\n".join(
        f"- [{data.payload.confidence}, "
        f"{datetime.fromtimestamp(data.payload.at):%Y-%m-%d}] "
        f"{data.payload.text}"
        for data in ordered
    )


def _build_concept_cache(
    llm: StructuredLLM,
    concept: Concept,
    claims: list[ClaimData],
) -> ConceptCache:
    """执行语义压缩，构建 ConceptCache"""
    
    req: StructuredReq[ConceptCacheOutput] = {
        "messages": [
            SystemMessage(_CACHE_SYSTEM_PROMPT),
            UserMessage(
                f"[Concept] {concept}\n\n"
                f"[Claims]\n{_format_claims(claims)}"
            ),
        ],
        "schema": ConceptCacheOutput,
    }

    return llm.send_structured(req).result


# --- Concept Cache --- #


def _all_concepts(store: LanceDBStore) -> list[Concept]:
    """读取 reko_claims 中出现过的全部 concept，去重并按字典序排序"""

    table = store.client.open_table(TABLE_NAME)
    column = ClaimData.concept_column()

    values = (
        table.search()
        .select([column])
        .to_arrow()
        .column(column)
        .to_pylist()
    )

    return sorted({value for value in values if value})


def _activate_claims_of(
    store: LanceDBStore,
    concept: str,
    limit: int | None = None
) -> list[ClaimData]:
    """按时间倒序读取某个 concept 下的全部 active claim"""

    escaped = concept.replace("'", "''")

    return store.get_by_filter(
        TABLE_NAME,
        ClaimData,
        where=f"concept = '{escaped}' AND status = 'active'",
        order_by=[
            ColumnOrdering(
                column_name=ClaimData.time_column(),
                ascending=False,
            )
        ],
        limit=limit,
    )


class RekoConceptCache:
    """RekoConceptCache 是 Reko System 针对 Concepts 的 cache 功能"""

    def __init__(self, store: LanceDBStore, llm: StructuredLLM) -> None:
        self._store = store
        self._llm = llm
        self._data: dict[Concept, ConceptCache] = {}
        self._lock = asyncio.Lock()

    async def sync(self) -> None:
        """与 Reko Main Store 同步"""

        # 1. list all concepts
        concepts = await asyncio.to_thread(_all_concepts, self._store)

        # 2. Generate Concept Cache
        new_data: dict[Concept, ConceptCache] = {}

        for concept in concepts:
            claims = await asyncio.to_thread(
                _activate_claims_of, self._store, concept
            )
            if not claims:
                continue

            _check_ctx_window(claims)

            try:
                new_data[concept] = await asyncio.to_thread(
                    _build_concept_cache, self._llm, concept, claims
                )
            except Exception:
                log.exception("failed to build concept cache for %s", concept)
                
                # Back to previous
                previous = self._data.get(concept)
                if previous is not None:
                    new_data[concept] = previous

        # 3. Single-writer model, replace the pointer
        async with self._lock:
            self._data = new_data

    def get_by_concept(self, concept: Concept) -> ConceptCache:
        return self._data[concept]
    

# tools.py (app.agent.reko.extract.tools) 定义 reko 抽取子代理使用的工具

from datetime import datetime

from sgllm.embed import BaseEmbeddingFunction
from sgllm.llm.tool.provider.openai import OpenAIFunction
from sgllm.message import Role

from app.agent.reko.extract.event import RekoExtractEvent
from core.reko.aliases import AliasRegistry
from core.reko.claim import (
    CONFIDENCE_LEVELS,
    Claim,
    claim_hash,
    concept_type_of,
    normalize_text,
)
from app.store import LanceDBStore
from app.store.lancedb.history_messages import (
    TABLE_NAME as HISTORY_TABLE,
    HistoryMessageData,
)
from app.store.lancedb.reko_claims import (
    ClaimData,
    claims_of,
    get_claim,
    search_claims,
    upsert_claims,
)
from app.store.tool.utils import chat_where, time_where


_HISTORY_LIMIT = 16


# --- utils --- #


def _format_claim(alias: str, data: ClaimData) -> str:
    claim = data.payload
    stamp = datetime.fromtimestamp(claim.at).strftime("%Y-%m-%d %H:%M:%S")

    return (
        f"{alias} [{claim.status}, {claim.confidence}, {stamp}] "
        f"{claim.text}"
    )


def _format_history(data: HistoryMessageData) -> str:
    payload = data.payload
    stamp = datetime.fromtimestamp(payload.at).strftime("%Y-%m-%d %H:%M:%S")

    if payload.role == Role.ASSISTANT:
        speaker = "You"
    else:
        speaker = payload.user_name or payload.user_id or "Unknown"

    return f"[{stamp}] {speaker}: {payload.content}"


# --- Claim Tools --- #


def make_search_claims_tool(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    event: RekoExtractEvent,
    registry: AliasRegistry,
) -> OpenAIFunction:
    allowed = event.concepts

    def search_claims_tool(concept: str, query: str) -> str:
        """检索某个 concept 下已经存在的 claim"""

        if not query.strip():
            return "Empty query."

        results = search_claims(store, embed, concept, query)
        if not results:
            return "Oops, nothing found."

        return "\n".join(
            _format_claim(registry.put("C", data), data)
            for data, _score in results
        )

    return OpenAIFunction.from_callable(
        search_claims_tool,
        tool_description=(
            "检索当前 concept 下已经存在的 claim。"
            "返回的 C1/C2 是本次运行内的别名，可用于 commit_claim 的 supersedes。"
        ),
        param_descriptions={
            "concept": f"concept，如 user:<id> / group:<id>；对话中出现过: {', '.join(allowed)}",
            "query": "用于语义检索的查询文本",
        },
        tool_name="search_claims",
    )


def make_list_claims_tool(
    store: LanceDBStore,
    event: RekoExtractEvent,
    registry: AliasRegistry,
) -> OpenAIFunction:
    allowed = event.concepts

    def list_claims_tool(concept: str) -> str:
        """按时间倒序列出某个 concept 下已有的 claim"""

        data = claims_of(store, concept)
        if not data:
            return "Oops, nothing found."

        return "\n".join(
            _format_claim(registry.put("C", item), item)
            for item in data
        )

    return OpenAIFunction.from_callable(
        list_claims_tool,
        tool_description="按时间倒序列出当前 concept 下已有的 claim",
        param_descriptions={
            "concept": f"concept，如 user:<id> / group:<id>；对话中出现过: {', '.join(allowed)}",
        },
        tool_name="list_claims",
    )


def make_commit_claim_tool(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    event: RekoExtractEvent,
    registry: AliasRegistry,
) -> OpenAIFunction:
    allowed = event.concepts

    def commit_claim_tool(
        concept: str,
        text: str,
        confidence: str,
        evidence: str = "",
        supersedes: str = "",
    ) -> str:
        """提交一条 claim"""

        if not text.strip():
            return "Empty claim text."
        if confidence not in CONFIDENCE_LEVELS:
            return (
                f"Unknown confidence {confidence!r}; "
                f"allowed: {', '.join(sorted(CONFIDENCE_LEVELS))}"
            )

        target: ClaimData | None = None
        if supersedes:
            resolved = registry.resolve(supersedes)
            if not isinstance(resolved, ClaimData):
                return (
                    f"Unknown claim alias {supersedes!r}; "
                    f"valid aliases: {registry.aliases()}"
                )
            if resolved.payload.concept != concept:
                return (
                    f"Alias {supersedes!r} belongs to "
                    f"{resolved.payload.concept!r}, not {concept!r}"
                )
            target = resolved

        claim = Claim(
            concept=concept,
            concept_type=concept_type_of(concept),
            text=normalize_text(text),
            claim_hash=claim_hash(concept, text),
            at=event.at,
            confidence=confidence,
            evidence=evidence,
            first_seen=event.at,
        )

        existing = get_claim(store, concept, claim.claim_hash)
        if existing is not None:
            claim.first_seen = existing.payload.first_seen

        upsert_claims(store, embed, [claim])

        if target is not None:
            old = target.payload
            old.status = "superseded"
            old.superseded_by = claim.claim_hash
            upsert_claims(store, embed, [old])

            return f"Committed: {claim.text} (supersedes {supersedes}: {old.text})"

        return f"Committed: {claim.text}"

    return OpenAIFunction.from_callable(
        commit_claim_tool,
        tool_description=(
            "提交一条 claim；这是唯一的写入口，新增、合并、取代都通过它完成。"
            "supersedes 使用读取工具返回的别名（如 C2），没有则留空。"
        ),
        param_descriptions={
            "concept": f"concept，如 user:<id> / group:<id>；对话中出现过: {', '.join(allowed)}",
            "text": "原子、自包含的论断文本",
            "confidence": (
                f"信心水平，允许值：{', '.join(sorted(CONFIDENCE_LEVELS))}"
            ),
            "evidence": "支持该论断的证据（消息引用或片段）",
            "supersedes": "被取代的 claim 别名（如 C2），可选",
        },
        tool_name="commit_claim",
    )


# --- 历史工具 --- #


def make_search_history_tool(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    event: RekoExtractEvent,
) -> OpenAIFunction:
    def search_history(query: str, start: str = "", end: str = "") -> str:
        """检索当前会话的历史消息"""

        where = chat_where(event.chat_scope, event.chat_id)
        time_cond = time_where(start, end)
        if time_cond:
            where = f"{where} AND {time_cond}"

        results = store.get_by_hybrid(
            HISTORY_TABLE,
            query,
            embed(query),
            HistoryMessageData,
            limit=_HISTORY_LIMIT,
            where=where,
        )
        if not results:
            return "Oops, nothing found."

        return "\n".join(_format_history(data) for data, _score in results)

    return OpenAIFunction.from_callable(
        search_history,
        tool_description="检索当前会话的历史消息，用于核实论断的证据",
        param_descriptions={
            "query": "检索文本",
            "start": "起始时间（ISO 8601，可选）",
            "end": "结束时间（ISO 8601，可选）",
        },
        tool_name="search_history",
    )


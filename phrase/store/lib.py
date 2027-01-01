# lib.py (phrase.store) 提供 Phrase 存储的读写与检索能力

import json

from sgllm.embed import BaseEmbeddingFunction
from sgllm.store.provider.lancedb import LanceDBStore

from .data import PhraseData, PhraseRecord
from .schema import TABLE_NAME


def write_phrases(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    records: list[PhraseRecord],
) -> list[int]:
    """批量写入 Phrase 记录，返回写入的 id 列表"""

    if not records:
        return []

    vectors = embed([record.original for record in records])
    for record, vector in zip(records, vectors):
        record.vector = vector

    return store.batch_set(
        TABLE_NAME,
        [PhraseData(None, record) for record in records],
    )


def search_phrases(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    query: str,
    limit: int = 8,
) -> list[tuple[PhraseData, float]]:
    """按相似度检索 Phrase，返回 [(数据, 相似度)]，分数越高越相似"""

    return store.get_by_sim(
        TABLE_NAME,
        embed(query),
        PhraseData,
        limit=limit,
    )


def list_phrases(store: LanceDBStore) -> list[PhraseData]:
    """按 id 升序列出全部 Phrase"""

    table = store.client.open_table(TABLE_NAME)
    rows = sorted(table.to_arrow().to_pylist(), key=lambda row: row["id"])
    return [
        PhraseData(
            id=row["id"],
            payload=PhraseData.deserialize_payload(
                json.loads(row["payload"])
            ),
        )
        for row in rows
    ]


def update_phrase(
    store: LanceDBStore,
    embed: BaseEmbeddingFunction,
    phrase_id: int,
    record: PhraseRecord,
) -> int:
    """按 id 覆盖一条 Phrase（删除旧记录后写入新记录），返回新 id"""

    delete_phrases(store, [phrase_id])
    return write_phrases(store, embed, [record])[0]


def get_phrases(
    store: LanceDBStore,
    ids: list[int],
) -> list[PhraseData]:
    """按 id 批量读取 Phrase"""

    return store.batch_get_by_id(TABLE_NAME, ids, PhraseData)


def delete_phrases(
    store: LanceDBStore,
    ids: list[int],
) -> None:
    """按 id 批量删除 Phrase"""

    store.batch_delete_by_id(TABLE_NAME, ids)

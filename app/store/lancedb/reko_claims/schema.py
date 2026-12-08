# schema.py (lancedb.reko_claims.schema) 定义 reko_claims 表的 lancedb schema

import pyarrow as pa

from lancedb.index import FTS
from sgllm.store.provider.lancedb import LanceDBStore


TABLE_NAME = "reko_claims"

EMBED_DIM = 1024    # sgllm.dashscope 默认参数

_META_FIELDS = [
    pa.field("concept", pa.string(), nullable=True),
    pa.field("concept_type", pa.string(), nullable=True),
    pa.field("claim_hash", pa.string(), nullable=True),
    pa.field("status", pa.string(), nullable=True),
    pa.field("at", pa.float64(), nullable=True),
]

REKO_CLAIMS_SCHEMA = pa.schema([
    pa.field("id", pa.int64(), nullable=False),
    pa.field("payload", pa.string(), nullable=False),
    pa.field("vector", pa.list_(pa.float32(), EMBED_DIM), nullable=False),
    pa.field("text", pa.string(), nullable=True),
    *_META_FIELDS,
])


def _ensure_text_index(table) -> None:
    """确保 text 列存在 FTS 索引"""

    for index in table.list_indices():
        if index.index_type == "FTS" and "text" in index.columns:
            return

    table.create_index(
        "text",
        config=FTS(
            base_tokenizer="ngram",
            ngram_min_length=2,
            ngram_max_length=2,
        ),
    )


def _ensure_meta_columns(table) -> None:
    """为已经存在的旧表补全元数据列"""

    existing = set(table.schema.names)
    missing = [field for field in _META_FIELDS if field.name not in existing]
    if missing:
        table.add_columns(missing)


def ensure_reko_claims_table(store: LanceDBStore):
    """
    确保 reko_claims 表存在并符合要求

    表不存在时按 schema 创建，补齐元数据列与 FTS 索引，返回表句柄
    """

    if store.has_collection(TABLE_NAME):
        table = store.client.open_table(TABLE_NAME)
    else:
        table = store.client.create_table(
            TABLE_NAME,
            schema=REKO_CLAIMS_SCHEMA
        )

    _ensure_meta_columns(table)
    _ensure_text_index(table)
    return table

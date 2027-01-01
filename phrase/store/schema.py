# schema.py (phrase.store) 定义 phrases 表的 LanceDB schema

import pyarrow as pa

from sgllm.store.provider.lancedb import LanceDBStore


TABLE_NAME = "phrases"

EMBED_DIM = 1024    # DashScope 默认嵌入维度

PHRASES_SCHEMA = pa.schema([
    pa.field("id", pa.int64(), nullable=False),
    pa.field("payload", pa.string(), nullable=False),
    pa.field("vector", pa.list_(pa.float32(), EMBED_DIM), nullable=False),
])


def ensure_phrases_table(store: LanceDBStore):
    """表不存在时按 schema 创建，返回表句柄"""

    if store.has_collection(TABLE_NAME):
        return store.client.open_table(TABLE_NAME)

    return store.client.create_table(TABLE_NAME, schema=PHRASES_SCHEMA)

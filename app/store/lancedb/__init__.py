# package lancedb (app.store.lancedb) 提供基于 LanceDB 的存储实现

from .client import LanceDBStore
from .history_messages import ensure_history_messages_table
from .reko_claims import ensure_reko_claims_table


def ensure_lancedb_tables(store: LanceDBStore) -> None:
    """确保项目所需的全部 LanceDB 表存在"""

    ensure_history_messages_table(store)
    ensure_reko_claims_table(store)


__all__ = [
    "LanceDBStore",
    "ensure_lancedb_tables",
]

# client.py (app.store.lancedb.client) 定义项目使用的 LanceDBStore

import json
from typing import Any, Callable, Optional

from lancedb.query import ColumnOrdering
from lancedb.rerankers import RRFReranker

from sgllm.store import (
    BaseData,
    HasText,
    HybridData,
    VectorData,
    require_vector_data,
)
from sgllm.store.provider.lancedb import LanceDBStore as BaseLanceDBStore


_META_ACCESSORS = (
    ("time_column", "get_time"),
    ("chat_scope_column", "get_chat_scope"),
    ("chat_id_column", "get_chat_id"),
    ("user_id_column", "get_user_id"),
    ("user_name_column", "get_user_name"),
    # reko_claims
    ("concept_column", "get_concept"),
    ("concept_type_column", "get_concept_type"),
    ("claim_hash_column", "get_claim_hash"),
    ("status_column", "get_status"),
)
"""数据类可选的元数据列访问器：(列名方法, 取值方法)。"""


class LanceDBStore(BaseLanceDBStore):
    """
    项目使用的 LanceDBStore。

    在库默认实现上额外支持：
    - 写入 time / user_id / user_name 顶层列，用于排序与过滤
    - get_by_sim / get_by_hybrid 接受 `where` 过滤与 `order_by` 排序
    """

    @staticmethod
    def _meta_columns(
        data_cls: type,
        columns: list[str],
    ) -> dict[str, Callable[[Any], Any]]:
        """收集数据类声明的元数据列及其取值方法。"""

        result: dict[str, Callable[[Any], Any]] = {}

        for column_method, getter_method in _META_ACCESSORS:
            get_column = getattr(data_cls, column_method, None)
            getter = getattr(data_cls, getter_method, None)
            if get_column is None or getter is None:
                continue

            column = get_column()
            if column in columns:
                result[column] = getter

        return result

    # --- Impl KvStore --- #

    def batch_set(
        self,
        collection_name: str,
        data: list[BaseData]
    ) -> list[int]:
        """批量写入，按入参顺序返回 id；同时写入元数据列。"""

        if not data:
            return []

        items: list[VectorData] = []
        for item in data:
            if not isinstance(item, VectorData):
                raise TypeError(
                    f"LanceDBStore stores VectorData rows, "
                    f"got {type(item).__name__}"
                )
            items.append(item)

        data_cls = type(items[0])
        if any(type(item) is not data_cls for item in items):
            classes = sorted({type(item).__name__ for item in items})
            raise TypeError(f"one batch stores one class, got {classes}")

        table = self._table(collection_name)
        start = self._next_id(table)
        ids = list(range(start, start + len(items)))

        has_text = issubclass(data_cls, HasText)
        text_column: Optional[str] = None
        if has_text:
            text_column = data_cls.text_column()
            if text_column not in table.schema.names:
                raise ValueError(
                    f"collection {collection_name!r} has no {text_column!r} column: "
                    f"create it before storing {data_cls.__name__}"
                )

        meta_columns = self._meta_columns(data_cls, table.schema.names)

        rows = []
        for id, item in zip(ids, items):
            payload = item.payload
            row = {
                "id": id,
                "payload": json.dumps(
                    data_cls.serialize_payload(payload), ensure_ascii=False
                ),
                "vector": data_cls.get_vector(payload),
            }

            if text_column is not None:
                row[text_column] = data_cls.get_text(payload)

            for column, getter in meta_columns.items():
                row[column] = getter(payload)

            rows.append(row)

        table.add(rows)

        return ids

    # --- Project Queries --- #

    def get_by_filter[T: VectorData](
        self,
        collection_name: str,
        data_cls: type[T],
        *,
        where: Optional[str] = None,
        order_by: Optional[list[ColumnOrdering]] = None,
        limit: Optional[int] = None,
    ) -> list[T]:
        """按 `where` 过滤、`order_by` 排序的普通扫描"""

        require_vector_data(data_cls)

        query = self._table(collection_name).search()
        if where is not None:
            query = query.where(where)
        if order_by is not None:
            query = query.order_by(order_by)
        if limit is not None:
            query = query.limit(limit)

        rows = query.to_list()

        return [
            data_cls(
                id = row["id"],
                payload = data_cls.deserialize_payload(
                    json.loads(row["payload"])
                ),
            )
            for row in rows
        ]

    # --- Impl VectorStore --- #

    def get_by_sim[T: VectorData](
        self,
        collection_name: str,
        query_vector: list[float],
        data_cls: type[T],
        limit: int = 10,
        *,
        where: Optional[str] = None,
        order_by: Optional[list[ColumnOrdering]] = None,
    ) -> list[tuple[T, float]]:
        """向量相似度检索；支持 `where` 过滤与 `order_by` 排序。"""

        require_vector_data(data_cls)

        query = (
            self._table(collection_name)
            .search(query_vector)
            .metric("cosine")
        )
        if where is not None:
            query = query.where(where)
        if order_by is not None:
            query = query.order_by(order_by)

        rows = query.limit(limit).to_list()

        return [
            (
                data_cls(
                    id = row["id"],
                    payload = data_cls.deserialize_payload(
                        json.loads(row["payload"])
                    )
                ),
                1.0 - float(row["_distance"]),
            )
            for row in rows
        ]

    # --- Impl HybridStore --- #

    def get_by_hybrid[T: HybridData](
        self,
        collection_name: str,
        query_text: str,
        query_vector: list[float],
        data_cls: type[T],
        limit: int = 10,
        reranker: Any = None,
        *,
        where: Optional[str] = None,
        order_by: Optional[list[ColumnOrdering]] = None,
    ) -> list[tuple[T, float]]:
        """混合检索；支持 `where` 过滤与 `order_by` 排序。"""

        require_vector_data(data_cls)

        if not issubclass(data_cls, HasText):
            raise TypeError(
                f"data_cls must implement HybridData for a hybrid query, "
                f"got {data_cls.__name__}"
            )

        table = self._table(collection_name)
        text_column = data_cls.text_column()

        if text_column not in table.schema.names:
            raise ValueError(
                f"collection {collection_name!r} has no {text_column!r} column: "
                f"a hybrid search over it would be vector-only"
            )

        query = (
            table.search(query_type="hybrid", fts_columns=text_column)
            .vector(query_vector)
            .text(query_text)
            .metric("cosine")
            .rerank(RRFReranker() if reranker is None else reranker)
        )
        if where is not None:
            query = query.where(where)
        if order_by is not None:
            query = query.order_by(order_by)

        rows = query.limit(limit).to_list()

        return [
            (
                data_cls(
                    id = row["id"],
                    payload = data_cls.deserialize_payload(
                        json.loads(row["payload"])
                    )
                ),
                float(row["_relevance_score"]),
            )
            for row in rows
        ]

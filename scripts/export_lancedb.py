# export_lancedb.py 导出 LanceDB 中的数据

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import lancedb
import pyarrow.parquet as pq


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = PROJECT_ROOT / ".lancedb"
DEFAULT_OUT = PROJECT_ROOT / "data" / "lancedb_export"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="导出 LanceDB 中的数据")

    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB,
        help=f"LanceDB 目录（默认: {DEFAULT_DB}）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"导出目录（默认: {DEFAULT_OUT}）",
    )
    parser.add_argument(
        "--tables",
        default="",
        help="逗号分隔的表名；留空表示导出全部表",
    )
    parser.add_argument(
        "--format",
        choices=("jsonl", "parquet"),
        default="jsonl",
        help="导出格式（默认: jsonl）",
    )
    parser.add_argument(
        "--with-vectors",
        action="store_true",
        help="jsonl 中保留向量列（默认省略）",
    )

    return parser.parse_args()


def selected_tables(db: lancedb.DBConnection, spec: str) -> list[str]:
    """按 --tables 选择表；留空时返回全部表。"""

    available = sorted(db.table_names())
    if not spec.strip():
        return available

    requested = [name.strip() for name in spec.split(",") if name.strip()]
    missing = [name for name in requested if name not in available]
    if missing:
        raise SystemExit(
            f"表不存在: {', '.join(missing)}; 可用表: {', '.join(available) or '(无)'}"
        )

    return requested


def row_to_json(row: dict[str, Any], with_vectors: bool) -> dict[str, Any]:
    """把一行转成可读 JSON；payload 解析为对象，向量默认省略。"""

    item = dict(row)
    vector = item.pop("vector", None)

    payload = item.get("payload")
    if isinstance(payload, str):
        try:
            item["payload"] = json.loads(payload)
        except json.JSONDecodeError:
            pass

    if with_vectors and vector is not None:
        item["vector"] = vector

    return item


def export_jsonl(table: Any, path: Path, with_vectors: bool) -> int:
    """导出为 JSONL，一行一条记录。"""

    rows = table.to_arrow().to_pylist()
    with path.open("w", encoding="utf-8") as fp:
        for row in rows:
            fp.write(json.dumps(row_to_json(row, with_vectors), ensure_ascii=False))
            fp.write("\n")

    return len(rows)


def export_parquet(table: Any, path: Path) -> int:
    """导出为 Parquet，保留包括向量在内的全部列。"""

    arrow = table.to_arrow()
    pq.write_table(arrow, path)

    return arrow.num_rows


def main() -> int:
    args = parse_args()

    db_dir = args.db.resolve()
    if not db_dir.is_dir():
        print(f"LanceDB 目录不存在: {db_dir}", file=sys.stderr)
        return 1

    db = lancedb.connect(str(db_dir))
    tables = selected_tables(db, args.tables)
    if not tables:
        print("没有可导出的表。", file=sys.stderr)
        return 1

    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    for name in tables:
        table = db.open_table(name)
        suffix = "jsonl" if args.format == "jsonl" else "parquet"
        path = out_dir / f"{name}.{suffix}"

        if args.format == "jsonl":
            count = export_jsonl(table, path, args.with_vectors)
        else:
            count = export_parquet(table, path)

        print(f"{name}: {count} 行 -> {path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

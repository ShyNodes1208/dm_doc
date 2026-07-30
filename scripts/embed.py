#!/usr/bin/env python3
"""向量化 chunks 并写入 LanceDB，提供语义搜索接口。"""

from __future__ import annotations

import os
import sys

import lancedb
import pyarrow as pa

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chunk import chunk_all_articles  # noqa: E402
from config import (  # noqa: E402
    EMBEDDING_DIM,
    EMBEDDING_MODEL,
    LANCE_DIR,
    LANCE_NUM_PARTITIONS,
    LANCE_NUM_SUB_VECTORS,
    LANCE_TABLE_NAME,
    MODEL_DIR,
    SIMILARITY_METRIC,
    ensure_dirs,
)

# 模型单例
_model = None


def get_model():
    """懒加载 Embedding 模型（单例）。"""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        os.makedirs(MODEL_DIR, exist_ok=True)
        _model = SentenceTransformer(EMBEDDING_MODEL, cache_folder=MODEL_DIR)
    return _model


def build_schema() -> pa.Schema:
    """定义 LanceDB 表 schema。"""
    return pa.schema(
        [
            pa.field("vector", pa.list_(pa.float32(), EMBEDDING_DIM)),
            pa.field("text", pa.string()),
            pa.field("article_title", pa.string()),
            pa.field("column", pa.string()),
            pa.field("chunk_index", pa.int32()),
            pa.field("source_url", pa.string()),
            pa.field("heading_path", pa.string()),
        ]
    )


def embed_and_store() -> int:
    """批量向量化并写入 LanceDB（全量重建）。"""
    ensure_dirs()
    print("正在切片文章...")
    all_chunks = chunk_all_articles()
    if not all_chunks:
        print("警告: 没有找到任何 chunks，请先运行 crawl.py")
        return 0

    print(f"共 {len(all_chunks)} 个 chunks，开始向量化...")
    model = get_model()
    texts = [c["text"] for c in all_chunks]
    embeddings = model.encode(
        texts, normalize_embeddings=True, show_progress_bar=True
    )

    records = []
    for chunk, vec in zip(all_chunks, embeddings):
        meta = chunk["metadata"]
        records.append(
            {
                "vector": vec.tolist(),
                "text": chunk["text"],
                "article_title": meta["article_title"],
                "column": meta["column"],
                "chunk_index": meta["chunk_index"],
                "source_url": meta["source_url"],
                "heading_path": meta["heading_path"],
            }
        )

    db = lancedb.connect(LANCE_DIR)

    # 全量重建：删除旧表
    if LANCE_TABLE_NAME in db.table_names():
        db.drop_table(LANCE_TABLE_NAME)

    table = db.create_table(
        LANCE_TABLE_NAME, data=records, schema=build_schema(), mode="overwrite"
    )

    # 创建向量索引
    try:
        table.create_index(
            num_partitions=LANCE_NUM_PARTITIONS,
            num_sub_vectors=LANCE_NUM_SUB_VECTORS,
            metric=SIMILARITY_METRIC,
        )
        print("向量索引创建成功")
    except Exception as e:
        print(f"索引创建跳过（数据量较小时正常）: {e}")

    print(f"已写入 {len(records)} 条记录到 LanceDB")
    return len(records)


def warmup() -> None:
    """预加载模型和 LanceDB 连接，避免首次搜索等待。"""
    get_model()
    db = lancedb.connect(LANCE_DIR)
    if LANCE_TABLE_NAME in db.list_tables():
        db.open_table(LANCE_TABLE_NAME)


def search(
    query: str, top_k: int = 10, column_filter: str | None = None
) -> list[dict]:
    """语义搜索。column_filter 为 None 时搜索全部，否则只搜指定专栏。"""
    model = get_model()
    db = lancedb.connect(LANCE_DIR)

    if LANCE_TABLE_NAME not in db.table_names():
        return []

    table = db.open_table(LANCE_TABLE_NAME)
    query_vec = model.encode(query, normalize_embeddings=True)

    search_builder = table.search(query_vec).metric(SIMILARITY_METRIC)

    if column_filter:
        # 转义单引号防止注入
        safe_filter = column_filter.replace("'", "''")
        search_builder = search_builder.where(f"column = '{safe_filter}'")

    # 先取更多结果，后续按文章去重
    results = search_builder.limit(top_k * 3).to_list()

    # 按文章去重：同篇文章只保留最相关（距离最小）的 chunk
    seen: dict[str, dict] = {}
    for r in results:
        key = f"{r.get('article_title', '')}|{r.get('source_url', '')}"
        if key not in seen or r.get("_distance", 1.0) < seen[key].get("_distance", 1.0):
            seen[key] = r

    return sorted(seen.values(), key=lambda r: r.get("_distance", 1.0))[:top_k]


def main() -> None:
    count = embed_and_store()
    if count == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()

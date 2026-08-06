#!/usr/bin/env python3
"""向量化 chunks 并写入 LanceDB，提供语义搜索接口。"""

from __future__ import annotations

import os
import re
import sys

import lancedb
import pyarrow as pa

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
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
    verify_model_available,
)

# 模型单例
_model = None


def get_model():
    """懒加载 Embedding 模型（单例）。"""
    global _model
    if _model is None:
        # 离线模式下先验证模型是否存在，避免 sentence-transformers
        # 在模型缺失时尝试访问 Hugging Face 导致超时
        if not verify_model_available():
            print("\n请先在联网机器上运行 setup_online.bat 下载模型，")
            print("然后将整个项目目录拷贝到离线机器。")
            sys.exit(1)

        from sentence_transformers import SentenceTransformer

        os.makedirs(MODEL_DIR, exist_ok=True)
        _model = SentenceTransformer(
            EMBEDDING_MODEL, cache_folder=MODEL_DIR, local_files_only=True
        )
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
    """批量向量化并写入 LanceDB（全量重建）。

    注意：此函数依赖 chunk.py（旧 CSDN Markdown 切片逻辑），
    已被 ingest_pdf.py 替代。仅保留用于兼容旧 Markdown 数据。
    """
    from chunk import chunk_all_articles  # noqa: E402  # lazy import, chunk.py 需要 MARKDOWN_DIR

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


def _keyword_score(text: str, query: str) -> float:
    """计算关键词匹配分数（0~1）。"""
    q_lower = query.lower()
    t_lower = text.lower()
    # 精确匹配
    if q_lower in t_lower:
        return 1.0
    # 分词匹配
    tokens = re.findall(r"[a-zA-Z0-9_]+|[一-鿿]+", query)
    if not tokens:
        return 0.0
    matched = sum(1 for t in tokens if t.lower() in t_lower)
    return matched / len(tokens) if tokens else 0.0


def _keyword_search(table, query: str, top_k: int) -> list[dict]:
    """关键词精确搜索：全表扫描找包含 query 的 chunk。"""
    arrow_table = table.to_arrow()
    q_lower = query.lower()
    results: list[dict] = []
    for batch in arrow_table.to_batches(1000):
        text_col = batch.column("text")
        for i in range(batch.num_rows):
            if q_lower in text_col[i].as_py().lower():
                row = {col: batch.column(col)[i].as_py() for col in batch.schema.names}
                row["_keyword_score"] = 1.0
                results.append(row)
                if len(results) >= top_k:
                    break
        if len(results) >= top_k:
            break
    return results


def search(
    query: str, top_k: int = 10, column_filter: str | None = None
) -> list[dict]:
    """混合搜索：关键词精确匹配优先 + 语义补充，专业术语不丢失。"""
    model = get_model()
    db = lancedb.connect(LANCE_DIR)

    if LANCE_TABLE_NAME not in db.table_names():
        return []

    table = db.open_table(LANCE_TABLE_NAME)
    query_vec = model.encode(query, normalize_embeddings=True)

    # 1. 关键词精确匹配
    keyword_results = _keyword_search(table, query, top_k)

    # 2. 语义搜索补充
    search_builder = table.search(query_vec).metric(SIMILARITY_METRIC)
    if column_filter:
        safe_filter = column_filter.replace("'", "''")
        search_builder = search_builder.where(f"column = '{safe_filter}'")
    semantic_results = search_builder.limit(max(top_k * 3, 100)).to_list()

    # 3. 合并：关键词结果优先，语义结果补足
    seen_keys: set[str] = set()
    merged: list[dict] = []

    for r in keyword_results:
        key = f"{r.get('article_title', '')}|{r.get('source_url', '')}"
        if key not in seen_keys:
            seen_keys.add(key)
            r["_hybrid_score"] = 1.0  # 精确匹配给满分
            merged.append(r)

    for r in semantic_results:
        key = f"{r.get('article_title', '')}|{r.get('source_url', '')}"
        if key not in seen_keys:
            seen_keys.add(key)
            kw = _keyword_score(r.get("text", ""), query)
            semantic = 1.0 - r.get("_distance", 1.0)
            r["_hybrid_score"] = semantic * 0.7 + kw * 0.3
            merged.append(r)

    merged.sort(key=lambda r: r.get("_hybrid_score", 0), reverse=True)
    return merged[:top_k]


def main() -> None:
    count = embed_and_store()
    if count == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""PDF 知识库摄入 — 从 dm_doc/ 目录读取达梦官方 PDF，切片并向量化。"""

from __future__ import annotations

import os
import re
import sys

import fitz  # pymupdf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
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

PDF_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dm_doc")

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


def clean_text(text: str) -> str:
    """清理 PDF 提取的文本：去控制字符、合并空行。"""
    # 移除空字符和控制字符（保留换行和制表符）
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", text)
    # 合并 3 个以上连续空行为 2 个空行
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text.strip()


def extract_pages(pdf_path: str) -> list[dict]:
    """从 PDF 提取文本，按页切分，返回 [{filename, page, title, text}]。"""
    doc = fitz.open(pdf_path)
    filename = os.path.basename(pdf_path)
    pages: list[dict] = []

    # 优先用文件名，元数据标题仅作备选（很多 PDF 元数据是"目录"等泛用标题）
    filename_stem = os.path.splitext(filename)[0]
    meta_title = doc.metadata.get("title", "") or ""
    # 元数据标题太短或太泛用（≤8字 或 等于"目录"）则忽略
    if meta_title and len(meta_title) > 8 and meta_title != "目录":
        pdf_title = meta_title
    else:
        pdf_title = filename_stem

    for i, page in enumerate(doc):
        text = page.get_text("text")
        text = clean_text(text)
        if not text or len(text) < 20:
            continue

        # 尝试从页面找到章标题（第一行非空大字号文本）
        blocks = page.get_text("dict")["blocks"]
        heading = ""
        for block in blocks:
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if span.get("size", 10) >= 13 and not heading:
                        t = span["text"].strip()
                        if len(t) > 2 and len(t) < 100:
                            heading = t
                            break

        pages.append(
            {
                "filename": filename,
                "pdf_title": pdf_title,
                "page": i + 1,
                "heading": heading,
                "text": text,
            }
        )

    doc.close()
    return pages


def chunk_text(text: str, page_heading: str) -> list[str]:
    """对长文本做固定长度切分。"""
    chunks: list[str] = []
    if len(text) <= CHUNK_SIZE:
        chunks.append(text)
    else:
        start = 0
        while start < len(text):
            end = start + CHUNK_SIZE
            chunk = text[start:end]
            if page_heading and start > 0:
                chunk = page_heading + "\n" + chunk
            chunks.append(chunk)
            if end >= len(text):
                break
            start += CHUNK_SIZE - CHUNK_OVERLAP
    return chunks


def ingest_all_pdfs() -> int:
    """读取 dm_doc/ 下所有 PDF，切片后向量化存入 LanceDB。"""
    ensure_dirs()

    pdf_files = sorted(
        f for f in os.listdir(PDF_DIR) if f.lower().endswith(".pdf")
    )
    if not pdf_files:
        print(f"错误: {PDF_DIR} 下未找到 PDF 文件")
        return 0

    print(f"发现 {len(pdf_files)} 个 PDF 文件\n")

    all_records: list[dict] = []

    for pdf_file in pdf_files:
        pdf_path = os.path.join(PDF_DIR, pdf_file)
        print(f"处理: {pdf_file}")
        pages = extract_pages(pdf_path)
        pdf_chunks = 0
        for page_data in pages:
            heading = page_data["heading"] or page_data["pdf_title"]
            texts = chunk_text(page_data["text"], heading)
            for ci, chunk_text_val in enumerate(texts):
                all_records.append(
                    {
                        "article_title": page_data["pdf_title"],
                        "column": "dm_doc",
                        "chunk_index": ci,
                        "source_url": f"file://{pdf_path}#page={page_data['page']}",
                        "heading_path": f"{page_data['pdf_title']} > {heading} > p{page_data['page']}" if heading else f"{page_data['pdf_title']} > p{page_data['page']}",
                        "text": chunk_text_val,
                        "filename": page_data["filename"],
                        "page": page_data["page"],
                    }
                )
                pdf_chunks += 1
        print(f"  → {len(pages)} 页, {pdf_chunks} chunks")

    print(f"\n总计 {len(all_records)} 条记录，开始向量化...")
    model = get_model()
    texts = [r["text"] for r in all_records]
    embeddings = model.encode(
        texts, normalize_embeddings=True, show_progress_bar=True
    )

    import lancedb
    import pyarrow as pa

    # 构建 schema
    schema = pa.schema(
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

    records = []
    for r, vec in zip(all_records, embeddings):
        records.append(
            {
                "vector": vec.tolist(),
                "text": r["text"],
                "article_title": r["article_title"],
                "column": r["column"],
                "chunk_index": r["chunk_index"],
                "source_url": r["source_url"],
                "heading_path": r["heading_path"],
            }
        )

    db = lancedb.connect(LANCE_DIR)

    # 清除旧的 CSDN 数据
    if LANCE_TABLE_NAME in db.table_names():
        db.drop_table(LANCE_TABLE_NAME)

    table = db.create_table(
        LANCE_TABLE_NAME, data=records, schema=schema, mode="overwrite"
    )

    try:
        table.create_index(
            num_partitions=LANCE_NUM_PARTITIONS,
            num_sub_vectors=LANCE_NUM_SUB_VECTORS,
            metric=SIMILARITY_METRIC,
        )
        print("向量索引创建成功")
    except Exception as e:
        print(f"索引创建跳过: {e}")

    print(f"\n✅ 已写入 {len(records)} 条记录到 LanceDB")
    return len(records)


def main() -> None:
    count = ingest_all_pdfs()
    if count == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()

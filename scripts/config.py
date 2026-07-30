"""达梦数据库知识库 — 公共配置（PDF 离线版）。"""

import os

# 路径（自动计算基于项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANCE_DIR = os.path.join(BASE_DIR, "lancedb_data")
MODEL_DIR = os.path.join(BASE_DIR, "models")
PDF_DIR = os.path.join(BASE_DIR, "dm_doc")

# Chunking
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

# Embedding
EMBEDDING_MODEL = "BAAI/bge-large-zh-v1.5"
EMBEDDING_DIM = 1024

# Search
DEFAULT_TOP_K = 10
MAX_TOP_K = 30
MIN_TOP_K = 5
SIMILARITY_METRIC = "cosine"
SEARCH_SNIPPET_LENGTH = 300

# Gradio
GRADIO_HOST = "0.0.0.0"
GRADIO_PORT = 7860

# LanceDB 表名
LANCE_TABLE_NAME = "chunks"
LANCE_NUM_PARTITIONS = 4
LANCE_NUM_SUB_VECTORS = 64


def ensure_dirs() -> None:
    """创建项目所需的全部目录。"""
    for d in [LANCE_DIR, MODEL_DIR]:
        os.makedirs(d, exist_ok=True)

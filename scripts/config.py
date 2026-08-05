"""达梦数据库知识库 — 公共配置（PDF 离线版）。"""

import glob
import os

# ═══════════════════════════════════════════════════════════
# 路径（自动计算基于项目根目录）
# ═══════════════════════════════════════════════════════════
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANCE_DIR = os.path.join(BASE_DIR, "lancedb_data")
MODEL_DIR = os.path.join(BASE_DIR, "models")
PDF_DIR = os.path.join(BASE_DIR, "dm_doc")

# ═══════════════════════════════════════════════════════════
# 离线模式：禁止 huggingface_hub / transformers 发起网络请求
# 必须在 import sentence_transformers 之前设置
# 使用强制赋值（非 setdefault），确保覆盖任何已有值
# ═══════════════════════════════════════════════════════════
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_DATASETS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_XET"] = "1"
os.environ["SENTENCE_TRANSFORMERS_HOME"] = MODEL_DIR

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


def verify_model_available() -> bool:
    """验证 embedding 模型是否已下载到本地 models/ 目录。

    在离线机器上，如果模型文件不存在，sentence-transformers 会尝试
    访问 Hugging Face 并超时报错。此函数在 import sentence_transformers
    之前调用，提前检查并给出明确的错误提示。

    Returns:
        True 如果模型文件存在，否则打印错误并返回 False。
    """
    # 1. 检查 models/ 目录是否存在且非空
    if not os.path.isdir(MODEL_DIR):
        print(f"\n{'='*60}")
        print(f"错误: 模型目录不存在: {MODEL_DIR}")
        print(f"请先在联网机器上运行 setup_online.bat 下载模型")
        print(f"然后将整个项目目录拷贝到离线机器")
        print(f"{'='*60}\n")
        return False

    # 2. 检查 models/ 下是否有内容（huggingface 缓存或直接存放的模型文件）
    cache_entries = list(glob.glob(os.path.join(MODEL_DIR, "*")))
    if not cache_entries:
        print(f"\n{'='*60}")
        print(f"错误: 模型目录为空: {MODEL_DIR}")
        print(f"请先在联网机器上运行: python scripts/download_model.py")
        print(f"然后将整个项目目录拷贝到离线机器")
        print(f"{'='*60}\n")
        return False

    # 3. 检查关键的模型配置文件是否存在（至少要有 config.json）
    #    模型下载后 huggingface_hub 缓存结构: models/models--BAAI--bge-large-zh-v1.5/
    #    或者直接存放: models/config.json
    found_config = False
    for root, dirs, files in os.walk(MODEL_DIR):
        if "config.json" in files or "adapter_config.json" in files:
            found_config = True
            break
        # 只搜索前两层，避免海量文件
        if root.count(os.sep) - MODEL_DIR.count(os.sep) > 3:
            dirs.clear()

    if not found_config:
        print(f"\n{'='*60}")
        print(f"错误: 模型目录存在但缺少模型配置文件 (config.json)")
        print(f"目录: {MODEL_DIR}")
        print(f"内容: {cache_entries}")
        print(f"请重新在联网机器上运行: python scripts/download_model.py")
        print(f"然后将整个项目目录拷贝到离线机器")
        print(f"{'='*60}\n")
        return False

    print(f"✓ 模型文件已找到: {MODEL_DIR}")
    return True

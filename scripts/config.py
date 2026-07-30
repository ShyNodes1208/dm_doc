"""达梦数据库知识库 — 公共配置。"""

import os

BLOG_URL = "https://blog.csdn.net/ai20110304"

# 专栏映射：目录名 → CSDN 专栏名
BLOG_COLUMNS = {
    "启蒙篇": "玩转达梦数据库--启蒙篇",
    "魔障篇": "玩转达梦数据库--魔障篇",
    "起飞篇": "玩转达梦数据库--起飞篇",
    "优化篇": "玩转达梦数据库--优化篇",
    "Linux文本处理--花样技巧": "Linux文本处理--花样技巧",
}

# 路径（自动计算基于项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
RAW_DIR = os.path.join(DATA_DIR, "raw")
IMAGES_DIR = os.path.join(DATA_DIR, "images")
MARKDOWN_DIR = os.path.join(DATA_DIR, "markdown")
LOG_DIR = os.path.join(BASE_DIR, "logs")
LANCE_DIR = os.path.join(BASE_DIR, "lancedb_data")
MODEL_DIR = os.path.join(BASE_DIR, "models")
PDF_DIR = os.path.join(BASE_DIR, "dm_doc")

# Firecrawl
FIRECRAWL_API_URL = os.environ.get("FIRECRAWL_API_URL", "http://localhost:3002")
FIRECRAWL_API_KEY = os.environ.get("FIRECRAWL_API_KEY", "")
FIRECRAWL_MAP_LIMIT = 200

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

# Crawl
MAX_RETRIES = 3
CRAWL_TIMEOUT = 120
EXPECTED_ARTICLE_COUNT = 40
HTTP_TIMEOUT = 30
FILENAME_MAX_LENGTH = 80
CRAWL_DELAY = 15  # 文章间隔秒数，避免被 CSDN 限流

# Gradio
GRADIO_HOST = "0.0.0.0"
GRADIO_PORT = 7860

# LanceDB 表名
LANCE_TABLE_NAME = "chunks"
LANCE_NUM_PARTITIONS = 4
LANCE_NUM_SUB_VECTORS = 64


def ensure_dirs() -> None:
    """创建项目所需的全部目录。"""
    dirs = [
        RAW_DIR,
        IMAGES_DIR,
        LOG_DIR,
        LANCE_DIR,
        MODEL_DIR,
    ]
    for col in BLOG_COLUMNS:
        dirs.append(os.path.join(MARKDOWN_DIR, col))
    dirs.append(os.path.join(MARKDOWN_DIR, "uncategorized"))

    for d in dirs:
        os.makedirs(d, exist_ok=True)

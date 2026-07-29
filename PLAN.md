# 实现方案

> 本文档为 Cursor 提供实现规格，为 Codex 提供审核依据。所有决策依据见 [DECISIONS.md](./DECISIONS.md)。

---

## 一、系统架构

```
┌──────────────┐     ┌──────────────────────────────────┐
│  CSDN Blog   │────▶│  Ph1: 爬取 (crawl.py)            │
│  (61 pages)  │     │  Firecrawl API → raw/*.md        │
└──────────────┘     │  Download images → images/*       │
                     │  Organize → markdown/{专栏}/*.md   │
                     └──────────┬───────────────────────┘
                                │
                                ▼
                     ┌──────────────────────────────────┐
                     │  Ph2: 切片 (chunk.py)            │
                     │  Markdown → chunks               │
                     │  Strategy: title-first + fixed   │
                     └──────────┬───────────────────────┘
                                │
                                ▼
                     ┌──────────────────────────────────┐
                     │  Ph3: 向量化 (embed.py)          │
                     │  bge-large-zh-v1.5 → embeddings  │
                     │  LanceDB ← vectors + metadata    │
                     └──────────┬───────────────────────┘
                                │
                                ▼
                     ┌──────────────────────────────────┐
                     │  Ph4: 搜索 (app.py)              │
                     │  Gradio UI                       │
                     │  Tab1: Search                    │
                     │  Tab2: Browse                    │
                     └──────────────────────────────────┘
```

---

## 二、组件规格

### 2.1 config.py — 公共配置

文件：`scripts/config.py`

```python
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
DATA_DIR     = f"{BASE_DIR}/data"
RAW_DIR      = f"{DATA_DIR}/raw"
IMAGES_DIR   = f"{DATA_DIR}/images"
MARKDOWN_DIR = f"{DATA_DIR}/markdown"
LOG_DIR      = f"{BASE_DIR}/logs"
LANCE_DIR    = f"{BASE_DIR}/lancedb_data"
MODEL_DIR    = f"{BASE_DIR}/models"

# Firecrawl
FIRECRAWL_API_URL = "http://localhost:3002"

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

# Crawl
MAX_RETRIES = 3
CRAWL_TIMEOUT = 120

# Gradio
GRADIO_HOST = "0.0.0.0"
GRADIO_PORT = 7860
```

**契约**：上述所有常量由 config.py 导出，其他模块 `from config import *` 引用。不允许在业务代码中硬编码路径、数值、模型名。

---

### 2.2 crawl.py — 爬取 + 图片下载

文件：`scripts/crawl.py`

#### 输入
- Firecrawl 自部署实例运行在 `FIRECRAWL_API_URL`
- `BLOG_URL` + 从 CSDN 接口获取的完整文章列表（61 篇）

#### 流程

```
1. 使用 firecrawl-py 的 crawl API 获取 BLOG_URL 下所有子页面 URL 列表
   备选：直接爬取博客首页，解析文章列表，构造每篇文章 URL
2. 循环每篇 URL：
   a. 调用 firecrawl scrape（仅正文，排除导航/侧边栏/评论区）
   b. 获取 Markdown 内容
   c. 解析 Markdown 中 ![](url) 语法的图片链接
   d. 下载每张图片到 data/images/{文章ID}_{序号}.{ext}
   e. 改写 Markdown 中图片链接为相对路径 ../images/{filename}
   f. 识别文章所属专栏（从 URL 或页面元数据中提取）
   g. 写入 data/markdown/{专栏名}/{文章标题}.md
   h. 同时保留 raw 输出到 data/raw/{文章标题}.md（未处理图片的原始 Markdown）
3. 失败处理：
   - 单页最多重试 3 次
   - 仍失败则记录到 logs/crawl_errors.log，继续下一篇
4. 结束时打印汇总：成功 N 篇，失败 M 篇
```

#### Firecrawl API 调用参考

```python
from firecrawl import FirecrawlApp

app = FirecrawlApp(api_url="http://localhost:3002")

# 方式1：map 发现所有页面 URL
urls = app.map_url(BLOG_URL)

# 方式2：逐个 scrape（只取正文）
for url in urls:
    result = app.scrape_url(url, params={
        'formats': ['markdown'],
        'onlyMainContent': True,    # 只取正文，排除导航/侧边栏
        'waitFor': 1000,            # 等待动态内容加载
    })
    markdown_content = result['markdown']
```

#### 图片下载

```python
import re
import requests

# 匹配 Markdown 图片语法 ![](url) 和 ![alt](url)
IMG_PATTERN = re.compile(r'!\[.*?\]\((https?://[^\s)]+)\)')

def download_images(md_text: str, article_id: str) -> tuple[str, int]:
    """下载 Markdown 中的图片，返回 (改写后的文本, 成功下载数)。"""
    urls = IMG_PATTERN.findall(md_text)
    if not urls:
        return md_text, 0
    
    count = 0
    for i, url in enumerate(urls):
        try:
            resp = requests.get(url, timeout=30)
            resp.raise_for_status()
            ext = url.split('.')[-1].split('?')[0] or 'png'
            filename = f"{article_id}_{i+1}.{ext}"
            filepath = f"{IMAGES_DIR}/{filename}"
            with open(filepath, 'wb') as f:
                f.write(resp.content)
            md_text = md_text.replace(url, f"../images/{filename}")
            count += 1
        except Exception as e:
            log(f"Image download failed: {url} - {e}")
            # 保留原始 URL 作为 fallback
    return md_text, count
```

#### 专栏识别

从 CSDN 文章页面解析，或从文章 URL 中的专栏 ID 映射。备选方案：`firecrawl scrape` 时同时获取分类/标签元数据。

```python
def detect_column(url: str, md_text: str) -> str:
    """识别文章所属专栏，返回目录名（如 '启蒙篇'）。
    策略：从页面元数据或文章内的专栏标签中提取。
    如果无法识别，返回 'uncategorized'。
    """
    # 优先从 URL 的 category 参数提取
    # 备选：从文章内容中的专栏链接提取
    # 需在 dry run 时确认具体的提取方式
    pass
```

#### 关键日志输出

```
[1/61] 爬取: 达梦更换正式授权dm.key ... ✓
[2/61] 爬取: 故障013：-6007错误 ... ✓ (3 images)
[3/61] 爬取: 故障012：-6105错误 ... ✗ (重试 3 次后跳过)
...
===== 汇总 =====
成功: 59 篇
失败: 2 篇（详见 logs/crawl_errors.log）
```

---

### 2.3 chunk.py — 文档切片

文件：`scripts/chunk.py`

#### 输入
- `data/markdown/{专栏名}/*.md`（整理后的 Markdown 文件）

#### 切片策略

```
对于每篇 Markdown 文件：
  1. 提取文章标题（第一个 # 标题）
  2. 提取所有 h2 (##) 和 h3 (###) 标题位置
  3. 按标题边界切分：
     - 每个标题段落默认为一个 chunk（不受 800 字限制）
     - 标题后面如果只有一个代码块（```），合并到 chunk 中
  4. 标题间段落超过 800 字的：
     - 按 800 字切分，100 字 overlap
     - 保留段落的标题前缀作为上下文
  5. 无标题或少于 2 个标题时：
     - 全文按 800 字切分，100 字 overlap
  6. 每个 chunk 添加 metadata：
     {
       "article_title": str,      # 文章标题
       "column": str,             # 专栏名（目录名）
       "chunk_index": int,        # chunk 序号（0-based）
       "source_url": str,         # 原文 URL
       "heading_path": str,       # chunk 所属的标题路径，如 "## 问题描述 > ### 解决方案"
     }
```

#### 输出

返回 `list[dict]` 供 embed.py 消费：

```python
chunks = [
    {
        "text": "达梦数据库的授权文件 dm.key 位于...",
        "metadata": {
            "article_title": "达梦更换正式授权dm.key",
            "column": "启蒙篇",
            "chunk_index": 0,
            "source_url": "https://blog.csdn.net/ai20110304/article/details/xxxxx",
            "heading_path": "## 授权文件位置",
        }
    },
    ...
]
```

#### 核心实现伪代码

```python
def split_by_headings(md_text: str) -> list[dict]:
    """按标题边界切分 Markdown 文本。"""
    sections = []
    current_heading = None
    current_text = []
    
    for line in md_text.split('\n'):
        if line.startswith('## ') or line.startswith('### '):
            if current_text:
                sections.append({
                    'heading': current_heading,
                    'content': '\n'.join(current_text)
                })
            current_heading = line
            current_text = [line]
        else:
            current_text.append(line)
    
    if current_text:
        sections.append({
            'heading': current_heading,
            'content': '\n'.join(current_text)
        })
    
    return sections

def chunk_section(section: dict, chunk_size=800, overlap=100) -> list[str]:
    """对单个标题段落做固定长度切分（当段落超过 chunk_size 时）。"""
    text = section['content']
    if len(text) <= chunk_size:
        return [text]
    
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk_text = text[start:end]
        # 添加标题前缀
        if section['heading']:
            chunk_text = section['heading'] + '\n' + chunk_text
        chunks.append(chunk_text)
        start += chunk_size - overlap
    return chunks

def chunk_article(filepath: str) -> list[dict]:
    """对单篇文章执行完整切片流程。"""
    with open(filepath, 'r') as f:
        md_text = f.read()
    
    title = extract_title(md_text)        # 第一个 # 标题
    column = extract_column(filepath)      # 从目录路径提取
    url = extract_source_url(md_text)      # 从 Markdown 中提取（如果有）
    
    sections = split_by_headings(md_text)
    
    if len(sections) < 2:
        # 兜底：全文固定长度切分
        chunks = chunk_section({'heading': None, 'content': md_text})
    else:
        chunks = []
        for sec in sections:
            chunks.extend(chunk_section(sec))
    
    results = []
    for i, chunk_text in enumerate(chunks):
        heading_path = build_heading_path(chunk_text)  # 从 chunk 文本中提取标题链
        results.append({
            "text": chunk_text,
            "metadata": {
                "article_title": title,
                "column": column,
                "chunk_index": i,
                "source_url": url,
                "heading_path": heading_path,
            }
        })
    return results
```

---

### 2.4 embed.py — 向量化 + 入库

文件：`scripts/embed.py`

#### 流程

```
1. 加载 Embedding 模型
   └─ model = SentenceTransformer(EMBEDDING_MODEL)
      首次运行自动下载到 models/ 目录

2. 读取所有 chunks（从 chunk.py 的输出或直接调用 chunk.py）
   └─ all_chunks = chunk_all_articles()

3. 批量向量化
   └─ texts = [c['text'] for c in all_chunks]
   └─ embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
      注：bge-large-zh-v1.5 建议 L2 归一化，与 cosine 等价

4. 创建/打开 LanceDB 表
   └─ db = lancedb.connect(LANCE_DIR)
   └─ 如果表已存在，先删除（全量重建模式）
   └─ table = db.create_table("chunks", data=records, mode="overwrite")

5. 创建索引
   └─ table.create_index(num_partitions=4, num_sub_vectors=64)
   # num_partitions 小数据用 4 即可，num_sub_vectors 需整除 1024 (1024/64=16)
```

#### LanceDB Schema

```python
import pyarrow as pa

schema = pa.schema([
    pa.field("vector", pa.list_(pa.float32(), 1024)),  # 1024-dim embedding
    pa.field("text", pa.string()),                      # chunk 文本
    pa.field("article_title", pa.string()),             # 文章标题
    pa.field("column", pa.string()),                    # 专栏名
    pa.field("chunk_index", pa.int32()),                # chunk 序号
    pa.field("source_url", pa.string()),                # 原文 URL
    pa.field("heading_path", pa.string()),              # 标题路径
])
```

#### 搜索接口（供 app.py 调用）

```python
def search(query: str, top_k: int = 10, column_filter: str = None) -> list[dict]:
    """语义搜索。column_filter 为 None 时搜索全部，否则只搜指定专栏。"""
    model = get_model()           # 单例加载
    db = lancedb.connect(LANCE_DIR)
    table = db.open_table("chunks")
    
    query_vec = model.encode(query, normalize_embeddings=True)
    
    if column_filter:
        results = table.search(query_vec) \
            .metric("cosine") \
            .where(f"column = '{column_filter}'") \
            .limit(top_k) \
            .to_list()
    else:
        results = table.search(query_vec) \
            .metric("cosine") \
            .limit(top_k) \
            .to_list()
    
    return results
```

#### 模型单例

```python
_model = None

def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(EMBEDDING_MODEL, cache_folder=MODEL_DIR)
    return _model
```

---

### 2.5 app.py — Gradio 搜索界面

文件：`app.py`（项目根目录）

#### UI 结构

```
┌─────────────────────────────────────────────┐
│  🔍 达梦数据库知识库                         │
├─────────────────────────────────────────────┤
│  [搜索 Tab]  [浏览 Tab]                      │
├─────────────────────────────────────────────┤
│  搜索 Tab:                                   │
│  ┌─────────────────────────────────────┐     │
│  │ 输入搜索内容...              [搜索] │     │
│  └─────────────────────────────────────┘     │
│  Top K: [10] ──○────────────  (5-30)        │
│  专栏过滤: [全部 ▼]                           │
│  ─────────────────────────────────────       │
│  搜索结果:                                    │
│  ┌─────────────────────────────────────┐     │
│  │ ### {文章标题}    相似度: 0.95       │     │
│  │ 专栏: 启蒙篇                          │     │
│  │ ...匹配的关键词高亮显示...            │     │
│  │ [展开全文]                           │     │
│  └─────────────────────────────────────┘     │
│  ┌─────────────────────────────────────┐     │
│  │ ...下一条结果...                     │     │
│  └─────────────────────────────────────┘     │
├─────────────────────────────────────────────┤
│  浏览 Tab:                                   │
│  ┌─────左边栏─────┬──────右边栏──────────┐   │
│  │ 📁 启蒙篇 (23) │                      │   │
│  │   ├─ 文章1.md  │  选中的文章           │   │
│  │   ├─ 文章2.md  │  Markdown 渲染全文   │   │
│  │ 📁 魔障篇 (13) │                      │   │
│  │   ├─ ...       │                      │   │
│  │ 📁 起飞篇 (15) │                      │   │
│  │ 📁 优化篇 (8)  │                      │   │
│  │ 📁 Linux... (2)│                      │   │
│  └────────────────┴──────────────────────┘   │
└─────────────────────────────────────────────┘
```

#### 搜索 Tab 实现

```python
import gradio as gr
from scripts.embed import search  # 复用 embed.py 的搜索函数

def do_search(query: str, top_k: int, column_filter: str) -> str:
    """执行搜索，返回格式化的 HTML 结果。"""
    if not query.strip():
        return "请输入搜索内容"
    
    column = None if column_filter == "全部" else column_filter
    results = search(query, top_k=top_k, column_filter=column)
    
    if not results:
        return "未找到相关结果"
    
    html_parts = []
    for r in results:
        score = 1 - r['_distance']  # LanceDB cosine distance → similarity
        html_parts.append(f"""
        <div style="border:1px solid #ddd; padding:15px; margin:10px 0; border-radius:8px;">
            <h3>{r['article_title']}</h3>
            <div style="color:#666;">
                专栏: {r['column']} &nbsp;|&nbsp; 相似度: {score:.3f}
            </div>
            <details>
                <summary>展开全文</summary>
                <div style="white-space: pre-wrap; margin-top:10px;">{r['text']}</div>
            </details>
        </div>
        """)
    
    return '\n'.join(html_parts)
```

#### 浏览 Tab 实现

```python
def list_articles(column: str) -> list[str]:
    """列出某专栏下所有文章。"""
    col_dir = f"{MARKDOWN_DIR}/{column}"
    if not os.path.exists(col_dir):
        return []
    return sorted([f for f in os.listdir(col_dir) if f.endswith('.md')])

def load_article(column: str, filename: str) -> str:
    """加载文章内容。"""
    filepath = f"{MARKDOWN_DIR}/{column}/{filename}"
    with open(filepath, 'r') as f:
        return f.read()

# Gradio 组件
with gr.Tab("浏览"):
    with gr.Row():
        with gr.Column(scale=1):
            column_radio = gr.Radio(
                choices=["全部"] + list(BLOG_COLUMNS.keys()),
                label="专栏",
                value="启蒙篇"
            )
            article_list = gr.Dropdown(label="文章", interactive=True)
        
        with gr.Column(scale=3):
            article_display = gr.Markdown()
    
    # 事件：选专栏 → 更新文章列表
    column_radio.change(fn=update_article_list, inputs=[column_radio], outputs=[article_list])
    
    # 事件：选文章 → 显示内容
    article_list.change(fn=display_article, inputs=[column_radio, article_list], outputs=[article_display])
```

#### 启动

```python
if __name__ == "__main__":
    demo.launch(
        server_name=GRADIO_HOST,
        server_port=GRADIO_PORT,
    )
```

---

## 三、requirements.txt

```
firecrawl-py
lancedb
sentence-transformers
gradio
markdown
beautifulsoup4
requests
tqdm
pyarrow
```

---

## 四、执行顺序

### Dry Run（单篇验证）

```bash
# 1. 启动 Firecrawl
cd /home/shy/code/firecrawl/firecrawl-src
sg docker -c "docker compose up -d"

# 2. 等待 Firecrawl 就绪（健康检查端点返回 200）
curl --retry 30 --retry-delay 2 --retry-connrefused http://localhost:3002/health

# 3. Dry run 爬取一篇
python scripts/crawl.py --dry-run --url "https://blog.csdn.net/ai20110304/article/details/xxxxx"

# 4. 切片 + 向量化
python scripts/chunk.py
python scripts/embed.py

# 5. 启动搜索 UI 验证效果
python app.py
```

### 批量生产

```bash
# 确认 dry run 无误后
python scripts/crawl.py --all         # 爬取全部 61 篇
python scripts/chunk.py               # 全部切片
python scripts/embed.py               # 全部向量化入库
python app.py                         # 启动搜索 UI
```

---

## 五、Firecrawl 自部署配置

Firecrawl 源码位于 `/home/shy/code/firecrawl/firecrawl-src`。

```bash
# 进入 Firecrawl 目录
cd /home/shy/code/firecrawl/firecrawl-src

# 复制环境变量（如需要）
cp .env.example .env

# 启动（Docker Compose）
sg docker -c "docker compose up -d"

# 验证
curl http://localhost:3002/health

# 停止
sg docker -c "docker compose down"
```

**注意**：首次启动会拉取多个 Docker 镜像（Redis、PostgreSQL、playwright 浏览器等），需要一定时间和磁盘空间（约 5-10GB）。

---

## 六、审核检查清单（For Codex）

- [ ] 所有硬编码的路径/数值/模型名都已提取到 `config.py`
- [ ] 爬取容错：重试 3 次 + 跳过 + 日志记录
- [ ] 图片下载失败时保留原始 URL fallback
- [ ] 切片策略正确实现了"标题优先 + 固定长度兜底"
- [ ] LanceDB schema 与 chunk metadata 字段一致
- [ ] Embedding 向量做了 L2 归一化
- [ ] 搜索使用 cosine 相似度
- [ ] Gradio UI 双 Tab 正常工作，专栏过滤无遗漏
- [ ] 浏览 Tab 的文章列表和 Markdown 渲染正确
- [ ] requirements.txt 版本兼容
- [ ] 没有引入未声明的依赖

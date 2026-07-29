# Cursor 实现提示词

## 任务

根据项目中的规划文档，完整实现达梦数据库知识库系统的全部代码。

## 前置阅读

**开始写代码前，请先完整阅读以下文件：**

1. `DECISIONS.md` — 21 条架构和技术决策，了解所有"为什么"
2. `PLAN.md` — 组件规格（接口、Schema、伪代码、UI 线框图），了解"怎么做"

## 实现顺序

严格按以下顺序实现，每个文件完成后我会确认再继续：

### 1. requirements.txt + scripts/config.py

- `requirements.txt`：按 `PLAN.md` 第三章复制
- `scripts/config.py`：按 `PLAN.md` 2.1 节复制，所有常量集中管理
- 创建所有必要的目录（`data/raw/`, `data/images/`, `data/markdown/{5个专栏}/`, `logs/`, `lancedb_data/`, `models/`）
- 创建 Python 虚拟环境，安装 `requirements.txt`

### 2. scripts/crawl.py

按 `PLAN.md` 2.2 节实现：

- Firecrawl 连接 `localhost:3002`
- 支持 `--dry-run`（爬一篇）和 `--all`（爬全部 61 篇）
- 爬取正文（`onlyMainContent=True`），不取导航栏/侧边栏/评论区
- 图片下载到 `data/images/`，Markdown 中图片链接改写为 `../images/` 相对路径
- 按专栏分类存入 `data/markdown/{专栏名}/`
- 重试 3 次 + 失败跳过 + 记录 `logs/crawl_errors.log`
- 结束打印成功/失败统计

### 3. scripts/chunk.py

按 `PLAN.md` 2.3 节实现：

- 读取 `data/markdown/` 下所有 `.md` 文件
- 标题优先切分（h2/h3 边界），兜底 800 字/overlap 100
- 每个 chunk 带 metadata：`article_title`, `column`, `chunk_index`, `source_url`, `heading_path`

### 4. scripts/embed.py

按 `PLAN.md` 2.4 节实现：

- 加载 `BAAI/bge-large-zh-v1.5`，缓存到 `models/`
- 批量向量化所有 chunks，L2 归一化
- 写入 LanceDB（`lancedb_data/`），schema 按 2.4 节定义
- 提供 `search(query, top_k, column_filter)` 函数供 app.py 调用
- 全量重建模式（每次运行覆盖旧表）

### 5. app.py

按 `PLAN.md` 2.5 节实现：

- **搜索 Tab**：搜索框 + Top K 滑块(5-30) + 专栏过滤下拉 + 结果列表（标题、专栏、相似度、高亮摘要、展开全文）
- **浏览 Tab**：左右两栏，左栏按专栏树形展开，右栏渲染选中文章的 Markdown 全文
- 端口 `7860`，host `0.0.0.0`

## 执行流程

### Dry Run（先验证单篇）

```
python scripts/crawl.py --dry-run
python scripts/chunk.py
python scripts/embed.py
python app.py
```

验证无误后再：

```
python scripts/crawl.py --all
python scripts/chunk.py
python scripts/embed.py
python app.py
```

## 约束

- 所有路径/数值/模型名从 `config.py` 导入，**不允许硬编码**
- 所有代码加中文注释
- Firecrawl 源码在 `/home/shy/code/firecrawl/firecrawl-src`
- 运行 Firecrawl：`sg docker -c "docker compose up -d"`
- 使用 Python 虚拟环境 `.venv`
- 本文档和 `DECISIONS.md` / `PLAN.md` 有冲突时，以 `PLAN.md` 为准

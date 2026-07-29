# 达梦数据库知识库

基于 [Firecrawl](https://github.com/firecrawl/firecrawl) 爬取 CSDN 博客 [帅ちいさい宝](https://blog.csdn.net/ai20110304) 的全部 61 篇文章，通过向量语义搜索构建的本地知识库。

## 技术栈

| 组件 | 选型 |
|------|------|
| 爬取 | Firecrawl（Docker 自部署） + firecrawl-py |
| 切片 | Markdown 标题优先 + 800 字固定长度兜底 |
| 向量化 | BAAI/bge-large-zh-v1.5（1024 维） |
| 向量库 | LanceDB（本地文件、零依赖） |
| 搜索 UI | Gradio Web 界面 |
| 语言 | Python 3.12 |

## 项目结构

```
csdn/
├── data/
│   ├── raw/              # Firecrawl 原始输出
│   ├── images/           # 下载的图片
│   └── markdown/         # 整理后的 Markdown（按专栏分目录）
├── lancedb_data/         # 向量数据库文件
├── models/               # Embedding 模型缓存
├── logs/                 # 日志文件
├── scripts/
│   ├── config.py         # 公共配置
│   ├── crawl.py          # 爬取 + 图片下载
│   ├── chunk.py          # 文档切片
│   └── embed.py          # 向量化 + 入库
├── app.py                # Gradio 搜索界面
├── requirements.txt
├── DECISIONS.md           # 所有决策记录
├── PLAN.md               # 实现方案（给 Cursor/Codex）
└── README.md             # 本文档
```

## 快速开始

### 1. 环境准备

```bash
# WSL2 Ubuntu 24.04 已安装 Docker 29.6.2

# Python 虚拟环境
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 启动 Firecrawl

```bash
cd /home/shy/code/firecrawl/firecrawl-src
sg docker -c "docker compose up -d"
# 等待就绪
curl --retry 30 --retry-delay 2 http://localhost:3002/health
```

### 3. Dry Run（单篇验证）

```bash
source .venv/bin/activate
python scripts/crawl.py --dry-run
python scripts/chunk.py
python scripts/embed.py
python app.py
# 打开 http://localhost:7860 验证搜索效果
```

### 4. 全量爬取

```bash
source .venv/bin/activate
python scripts/crawl.py --all
python scripts/chunk.py
python scripts/embed.py
python app.py
```

## 文档

- **[DECISIONS.md](./DECISIONS.md)** — 所有架构和技术决策及理由
- **[PLAN.md](./PLAN.md)** — 详细实现规格（组件接口、数据流、伪代码），供 Cursor 实现和 Codex 审核

## 分工

| 角色 | 职责 |
|------|------|
| Claude | 需求澄清、架构设计、决策记录、实现规格 |
| Cursor | 代码编写 |
| Codex | 代码审核 |

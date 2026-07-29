# 决策记录

本文档记录从 `2026-07-29` `/grilling` 会话中产出的所有架构和技术决策。编号不代表严格依赖顺序，但大致按项目推进的主线排列。

---

## D1. Firecrawl 自部署（Docker Compose）

**决策**：使用 Firecrawl 开源版自部署，不依赖 cloud API（firecrawl.dev）。

**理由**：
- 61 篇文章量小，不用付费
- 无 rate limit，爬取不受限
- Docker Compose 一条命令启动/销毁，环境干净

**影响**：
- 需要 Docker 环境（已安装 Docker Engine 29.6.2）
- Firecrawl API 暴露在 `http://localhost:3002`
- 爬取脚本通过 `firecrawl-py` 连接本地实例

---

## D2. 爬取范围：全部 61 篇

**决策**：爬取 blog.csdn.net/ai20110304 的全部 61 篇原创文章，包含 5 个专栏：
1. 玩转达梦数据库--启蒙篇（23 篇）
2. 玩转达梦数据库--魔障篇（13 篇）
3. 玩转达梦数据库--起飞篇（15 篇）
4. 玩转达梦数据库--优化篇（8 篇）
5. Linux文本处理--花样技巧（2 篇）

**理由**：完整性优先，避免遗漏。2 篇 Linux 文章虽偏离数据库主题，但保留以便知识库完整性。

---

## D3. 文档形态：Markdown 按专栏 + 独立搜索 UI

**决策**：爬取内容整理为 Markdown 文件，按专栏分目录存放。搜索能力通过独立 Web UI 实现，不与 Markdown 文件耦合。

**理由**：内容和搜索解耦。Markdown 文件可被任意编辑器、静态站点生成器、其他工具消费。搜索层独立演进。

---

## D4. 搜索方案：向量语义搜索

**决策**：使用本地 Embedding 模型 + LanceDB 向量数据库做语义搜索，不做纯关键词匹配。

**理由**：
- 内容全为中文技术文章
- 用户倾向于用自然语言描述问题（如"数据库连不上报错怎么办"），而非精确匹配标题关键词
- 本地模型方案无额外花费

**放弃的方案**：
- Fuse.js/Lunr.js：中文分词需额外处理，不支持语义搜索
- Meilisearch/Elasticsearch：需额外部署服务，太重

---

## D5. 技术栈：Python

**决策**：全部使用 Python 实现。

**理由**：
- firecrawl-py SDK 原生支持
- sentence-transformers + BGE 模型生态最成熟
- LanceDB Python SDK 一流
- Gradio 快速搭建 Web UI
- 爬取 → 切片 → 向量化 → 搜索全链路在一个语言内

---

## D6. 向量数据库：LanceDB

**决策**：使用 LanceDB 做向量存储和相似度检索。

**理由**：
- 零依赖，纯文件存储（Lance 列式格式）
- `pip install lancedb` 即可，无需额外服务进程
- 数据 + 向量存一起，目录拷贝即迁移
- 61 篇文章的 chunk 量（预估 500-2000 条）性能完全足够

**放弃的方案**：
- Chroma：需要运行服务进程，多一层依赖

---

## D7. Embedding 模型：BAAI/bge-large-zh-v1.5

**决策**：使用 BGE-large-zh-v1.5（1024 维）做文本向量化。

**理由**：
- C-MTEB 中文榜单 top 级
- 社区最广，与 sentence-transformers 无缝合
- 1.3GB 大小本地可接受
- 输出 L2 归一化向量

**放弃的方案**：
- bge-m3：2.2GB 更大，本场景不需要多语言 + 混合检索
- text2vec-base-chinese：效果中等
- m3e-large：社区活跃度下降

---

## D8. 搜索界面：Gradio Web UI

**决策**：使用 Gradio 构建 Web 搜索界面。

**理由**：
- "输入框 → 结果列表"模式与 Gradio 原生匹配
- 几行代码出搜索 UI，开发量最小
- 原生支持 Markdown 渲染、Tab 切换

**放弃的方案**：
- Streamlit：布局能力强但布局不是核心需求
- 纯 CLI：浏览文章体验差

---

## D9. 切片策略：标题优先 + 固定长度兜底

**决策**：两阶段切片。
1. 优先按 Markdown 中的 h2/h3 标题边界切分，每个标题段落为一个独立 chunk
2. 无标题或标题间段落超过 800 字时，按 800 字固定长度切分，overlap 100 字

**理由**：
- 技术文章通常按标题组织（问题描述、解决方案、代码示例），按标题切图语义更完整
- CSDN 文章标题规范程度不一，固定长度做兜底
- 每个 chunk 携带文章标题和专栏名作为元数据

**参数**：
- chunk_size = 800 chars
- chunk_overlap = 100 chars
- 标题切分不受 800 字限制

---

## D10. 搜索结果展示

**决策**：每条搜索结果显示：
- 文章标题
- 专栏名
- 摘要片段（高亮匹配关键词）
- 点击可展开/跳转查看完整文章 Markdown 内容
- 支持按专栏下拉框过滤

**界面布局**：
- 搜索 Tab：搜索框 + Top K 滑块(5-30) + 专栏过滤下拉框 + 结果列表
- 浏览 Tab：左右两栏 —— 左侧按专栏树形展开文章列表，右侧渲染选中文章的完整 Markdown

---

## D11. 相似度排序：纯语义相似度

**决策**：搜索结果仅按 cosine similarity 排序，不做时间衰减、BM25 混合等额外排序。

**理由**：
- 61 篇文章规模小，纯语义相似度足够
- 小语料中过度设计排序可能反而排坏
- 后续可根据使用反馈加重排

**参数**：
- similarity_metric = cosine
- 默认返回 Top 10，用户可调 5-30

---

## D12. 图片处理：下载到本地

**决策**：爬取时将 Markdown 中的图片 URL 下载到本地 `data/images/` 目录，改写 Markdown 中的图片链接为相对路径。

**理由**：
- 离线可用
- 不依赖 CSDN 图片链接
- 搜索 UI 加载图片更快

**实现要点**：
- 解析 Markdown 中的 `![](...)` 语法
- 图片文件名用文章 ID + 序号命名，避免冲突
- 下载失败的图片保留原始 URL 作为 fallback

---

## D13. 相似度度量：Cosine Similarity

**决策**：LanceDB 检索使用 Cosine Similarity。

**理由**：
- 语义搜索事实标准
- bge-large-zh-v1.5 输出 L2 归一化向量，cosine 和 dot product 等价
- 表述直觉："相似度 0.95" 比 "距离 0.04" 更好理解和展示

---

## D14. 爬取容错：重试 3 次 + 跳过记录日志

**决策**：单篇文章爬取失败时自动重试最多 3 次，仍失败则跳过并记录到 `logs/crawl_errors.log`，继续爬取下一篇。爬取结束后汇总成功/失败列表。

**参数**：
- MAX_RETRIES = 3
- CRAWL_TIMEOUT = 120s per page

---

## D15. 流程：先 Dry Run 一篇全链路

**决策**：先选取一篇有代表性的文章（带报错代码 + 解决方案，如"故障013"），全链路跑通（爬取 → 图片下载 → 切片 → 向量化 → 入库 → 搜索），验证效果后再批量处理 61 篇。

**理由**：提前发现问题，避免批量跑完才发现方向不对。

---

## D16. 项目结构

**决策**：按以下目录组织代码：

```
csdn/
├── data/
│   ├── raw/              # Firecrawl 原始输出
│   ├── images/           # 下载的图片
│   └── markdown/         # 整理后的 Markdown（按专栏分目录）
│       ├── 启蒙篇/
│       ├── 魔障篇/
│       ├── 起飞篇/
│       ├── 优化篇/
│       └── Linux文本处理--花样技巧/
├── lancedb_data/         # 向量数据库文件
├── models/               # Embedding 模型缓存
├── logs/                 # 日志文件
├── scripts/
│   ├── config.py         # 公共配置
│   ├── crawl.py          # 爬取 + 图片下载
│   ├── chunk.py          # 文档切片
│   ├── embed.py          # 向量化 + 入库
├── app.py                # Gradio 搜索界面
├── requirements.txt
├── README.md
├── DECISIONS.md           # 本文档
└── PLAN.md               # 实现方案
```

---

## D17. 搜索返回条数

**决策**：默认返回 Top 10，Gradio 中提供滑块让用户自调（范围 5-30）。

**理由**：10 条覆盖大多数查询需求，滑块给用户灵活性。

---

## D18. 界面模式：搜索 + 浏览双 Tab

**决策**：Gradio 使用 Tab 切换两个模式：
- **搜索 Tab**：搜索框 + 结果列表
- **浏览 Tab**：左右两栏，左栏按专栏树形展开，右栏渲染全文

**理由**：不只是搜索工具，也是可浏览的文档站点。

---

## D19. Docker 安装

**决策**：在 WSL2 (Ubuntu 24.04) 中安装 Docker Engine（非 Docker Desktop）。

**状态**：已完成（Docker 29.6.2），加入 docker 用户组，使用 `service docker start` 启动。

---

## D20. Chunk 参数细化

**决策**：
- 固定长度切分：800 字符 / overlap 100 字符
- 标题切分：以 h2/h3 为边界，不受上述限制
- 每个 chunk 的 metadata 包含：`{title, column, url, chunk_index}`

---

## 依赖关系摘要

```
D19 (Docker) → D1 (Firecrawl) → D15 (Dry Run) → D3 (Markdown)
                                                    ↓
D2 (范围) + D9 (切片) + D12 (图片) → D6/D7 (向量) → D4 (搜索)
                                                    ↓
D8/D18 (界面) + D10 (展示) + D11 (排序) + D17 (返回条数) → 最终产品
```

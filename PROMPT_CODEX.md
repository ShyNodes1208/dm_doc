# Codex 审核提示词

## 任务

审核 Cursor 为本项目编写的全部代码，检查是否符合决策要求和实现规格。

## 前置阅读

**开始审核前，请先完整阅读以下文件：**

1. `DECISIONS.md` — 21 条架构和技术决策，这是审核的"宪法"
2. `PLAN.md` — 组件规格和审核清单（第六章），这是审核的"检查表"
3. `README.md` — 项目总览

## 待审核文件

```
csdn/
├── requirements.txt
├── app.py
├── scripts/
│   ├── config.py
│   ├── crawl.py
│   ├── chunk.py
│   └── embed.py
```

## 审核维度

### 一、逐文件检查

#### config.py
- [ ] `PLAN.md` 2.1 节中定义的所有常量是否都已包含
- [ ] 有没有遗漏 `EMBEDDING_MODEL`、`CHUNK_SIZE`、`SIMILARITY_METRIC` 等
- [ ] 路径计算是否正确（基于项目根目录的相对路径）

#### crawl.py
- [ ] 调用 Firecrawl API 时是否带了 `onlyMainContent=True`
- [ ] 单页失败是否重试了 3 次
- [ ] 重试失败后是否正确跳过了该篇并记录到 `logs/crawl_errors.log`
- [ ] 图片下载失败时是否保留了原始 URL 作为 fallback（查阅 PLAN.md 中 `download_images` 函数的 except 分支）
- [ ] 图片名格式是否为 `{文章ID}_{序号}.{ext}`
- [ ] Markdown 中图片链接是否改写为了 `../images/` 相对路径
- [ ] 文章是否正确分配到对应专栏目录下
- [ ] 爬取结束后是否打印了成功/失败统计
- [ ] 是否支持 `--dry-run` 和 `--all` 两个模式

#### chunk.py
- [ ] 是否实现了"标题优先 + 固定长度兜底"策略
- [ ] 固定长度参数是否为 800 字 / overlap 100
- [ ] 标题切分的 chunk 是否不受 800 字限制
- [ ] 每个 chunk 的 metadata 是否包含 5 个字段：`article_title`, `column`, `chunk_index`, `source_url`, `heading_path`
- [ ] `chunk_index` 是否从 0 开始

#### embed.py
- [ ] 是否使用了 `BAAI/bge-large-zh-v1.5`
- [ ] 模型缓存目录是否为 `models/`
- [ ] 向量化后是否做了 L2 归一化（`normalize_embeddings=True`）
- [ ] LanceDB 的 schema 是否与 `PLAN.md` 2.4 节一致（6 个字段：`vector`, `text`, `article_title`, `column`, `chunk_index`, `source_url`, `heading_path`）
- [ ] 是否为全量重建模式（`mode="overwrite"`）
- [ ] 搜索函数 `search()` 是否支持 `column_filter` 参数
- [ ] 搜索是否使用了 cosine 度量
- [ ] 模型加载是否用了单例模式（避免重复加载）

#### app.py
- [ ] 是否有搜索 Tab 和浏览 Tab
- [ ] 搜索 Tab：搜索框 + Top K 滑块(5-30, 默认10) + 专栏过滤下拉 + 结果列表
- [ ] 搜索结果：标题 + 专栏名 + 相似度分数 + 展开全文
- [ ] 浏览 Tab：左右两栏，左栏按专栏树形展开，右栏 Markdown 渲染
- [ ] Gradio 端口和 host 是否是 `7860` 和 `0.0.0.0`

### 二、跨文件检查

- [ ] 所有硬编码路径/数值/模型名是否都已提取到 `config.py`（搜索代码中的字符串字面量：`localhost`、`7860`、`800`、`BAAI`、`bge`、路径分隔符 `/data/` 等）
- [ ] `requirements.txt` 是否与代码中实际 `import` 的包一致（无遗漏、无多余）
- [ ] 脚本间数据流是否通畅：crawl → Markdown 文件 → chunk → dict 列表 → embed → LanceDB → app
- [ ] LanceDB 的 schema 字段名是否与 chunk 的 metadata 字段名一致

### 三、隐蔽错误检查

- [ ] 图片文件名生成是否存在冲突风险（同一文章多次运行会导致文件名覆盖）
- [ ] 特殊字符（文章标题含 `/` `\` 等）作为文件名是否做了安全处理
- [ ] 空查询（空字符串、空白）是否能正确处理
- [ ] 搜索无结果时是否有友好提示而非报错
- [ ] 网络异常（图片下载超时、Firecrawl 连接失败）是否有 try/except 包装
- [ ] 专栏名含特殊字符（`--` `·` 等）时目录操作是否正常

## 输出格式

审核结束后请输出：

1. **严重问题**（与 DECISIONS.md 决策或 PLAN.md 规格不符）：列表，每条带文件和行号
2. **一般问题**（代码质量、潜在风险、遗漏的边界情况）：列表
3. **通过项**：确认正确的部分
4. **整体评分**：1-5 分，以及是否可以合入

## 参考

- 决策基准：[DECISIONS.md](./DECISIONS.md)
- 规格基准：[PLAN.md](./PLAN.md)
- 与 DECISIONS.md / PLAN.md 有冲突时，以 PLAN.md 为准；本文档作为补充审核维度

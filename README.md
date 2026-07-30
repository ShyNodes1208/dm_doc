# 达梦数据库 PDF 知识库

基于达梦官方 PDF 手册（21 个文档）的本地语义搜索知识库，完全离线可用。

## 技术栈

| 组件 | 选型 |
|------|------|
| PDF 解析 | pymupdf |
| 切片 | 按页 + 800 字固定长度兜底 |
| 向量化 | BAAI/bge-large-zh-v1.5（1024 维） |
| 向量库 | LanceDB（本地文件、零依赖） |
| 搜索 | 混合搜索（关键词精确匹配 + 语义补充） |
| PDF 查看 | PDF.js 内嵌（支持页码跳转） |
| 界面 | Gradio Web UI |
| 语言 | Python 3.12 |

## 项目结构

```
dm_doc/
├── dm_doc/                # PDF 文件目录（21 个达梦手册）
├── models/                # BGE 向量模型（2.5GB，离线必需）
├── lancedb_data/          # 向量数据库文件
├── static/pdfjs/          # PDF.js 查看器（本地离线）
├── scripts/
│   ├── config.py           # 公共配置
│   ├── ingest_pdf.py       # PDF 摄入（解析 → 切片 → 向量化）
│   ├── chunk.py            # 文档切片逻辑
│   └── embed.py            # 向量搜索
├── app.py                  # Gradio 搜索界面
├── requirements.txt        # Python 依赖
├── setup_online.bat        # Windows 联网准备脚本
├── setup_offline.bat       # Windows 离线安装脚本
├── DECISIONS.md            # 架构决策记录
├── PLAN.md                 # 实现方案
└── README.md               # 本文档
```

---

## Linux 部署（已配置环境）

### 启动

```bash
cd /home/shy/code/firecrawl/csdn
source .venv/bin/activate
python app.py
# 浏览器打开 http://127.0.0.1:7860
```

### 替换 PDF 后重建索引

```bash
# 1. 替换 dm_doc/ 下的 PDF 文件
# 2. 重新摄入
source .venv/bin/activate
python scripts/ingest_pdf.py
# 3. 重启 app
python app.py
```

---

## Windows 10 离线部署

### 前置条件
- Python 3.12
- 一台联网的 Windows（仅首次准备用）

### 第一步：在联网 Windows 上准备离线包

```cmd
:: 1. 克隆或拷贝项目
git clone https://github.com/ShyNodes1208/dm_doc.git
cd dm_doc

:: 2. 创建虚拟环境
python -m venv .venv
.venv\Scripts\activate

:: 3. 运行联网准备脚本
::    - 下载 Windows 依赖包到 wheels\
::    - 下载 BGE 模型到 models\
setup_online.bat
```

### 第二步：拷贝到离线机器

将整个 `dm_doc/` 目录（含以下内容）拷贝到离线 Windows：

```
dm_doc/
├── wheels/          ← setup_online.bat 生成的 .whl 包
├── models/          ← setup_online.bat 下载的模型（2.5GB）
├── dm_doc/          ← 21 个达梦 PDF 文件
├── setup_offline.bat
├── requirements.txt
├── app.py
├── scripts/
├── static/
└── ...
```

### 第三步：在离线 Windows 上安装

```cmd
:: 1. 创建虚拟环境
cd dm_doc
python -m venv .venv
.venv\Scripts\activate

:: 2. 运行离线安装脚本
setup_offline.bat
```

### 第四步：启动

```cmd
.venv\Scripts\activate
python app.py
:: 浏览器打开 http://127.0.0.1:7860
```

---

## 使用说明

### 搜索

1. 在搜索框输入关键词（中文/英文均可）
2. 调整 "返回结果数" 滑块
3. 点击搜索或按回车

每条搜索结果包含：
- **📖 内嵌 PDF 查看** — 默认展开，PDF.js 渲染，自动跳到对应页
- **📄 新标签页打开 PDF** — 全屏 PDF.js 查看器，定位到指定页
- **展开全文** — chunk 文本片段（Markdown 渲染）

### 搜索语法

| 类型 | 示例 | 说明 |
|------|------|------|
| 精确术语 | `GRANT_SCHEMA` | 关键词精确匹配优先，排在第一位 |
| 中文语义 | `备份恢复` | 语义搜索补充，命中相关概念 |
| 混合 | `dmfldr 导入` | 关键词 + 语义双路合并 |
| 短参数名 | `BACKSLASH_ESCAPE` | 纯英文大写精确匹配 |

### 替换 PDF

```cmd
:: 1. 替换 dm_doc\ 下的 PDF 文件
:: 2. 重新摄入
python scripts\ingest_pdf.py
:: 3. 重启
python app.py
```

---

## 常见问题

**Q: 搜索时间太长？**
A: 首次启动会预加载模型（~10s），之后每次搜索 1-2 秒。

**Q: PDF 打不开？**
A: 确保 `dm_doc\` 目录下的 PDF 文件名与摄入时一致。重新摄入后生效。

**Q: 模型太大（2.5GB）？**
A: 可换更小的模型。编辑 `scripts/config.py`，将 `EMBEDDING_MODEL` 改为 `BAAI/bge-small-zh-v1.5`（约 400MB），重新摄入。

**Q: 端口冲突？**
A: 编辑 `scripts/config.py`，修改 `GRADIO_PORT`。

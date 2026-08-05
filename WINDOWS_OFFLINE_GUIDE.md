# Windows 10 离线部署指南

> **场景**：目标 Windows 10 完全离线。需要一台联网 Windows 做一次性准备。

---

## 第一步：联网 Windows — 准备离线包

> 以下全部在**联网的 Windows** 上操作。

### 1.1 下载 Python 3.12 安装包

浏览器打开：https://www.python.org/downloads/release/python-3129/

下载页面底部的 **Windows installer (64-bit)**：
```
python-3.12.9-amd64.exe
```
约 25 MB。

> 如果离线机器是 32 位系统，下载 `python-3.12.9.exe`。

### 1.2 安装 Python（联网机器上）

```cmd
python-3.12.9-amd64.exe /quiet InstallAllUsers=1 PrependPath=1
```

等 1-2 分钟安装完成，重新打开一个 cmd 窗口验证：

```cmd
python --version
```

应输出 `Python 3.12.9`。

### 1.3 获取项目代码

> 二选一：

**方式 A — git clone（推荐）：**

```cmd
git clone https://github.com/ShyNodes1208/dm_doc.git
cd dm_doc
```

**方式 B — 下载 ZIP：**

浏览器打开 https://github.com/ShyNodes1208/dm_doc

点击绿色 `<> Code` 按钮 → Download ZIP → 解压到 `dm_doc` → 进入目录：

```cmd
cd dm_doc
```

### 1.4 创建虚拟环境并激活

```cmd
python -m venv .venv
.venv\Scripts\activate
```

确认激活成功——命令行前面出现 `(.venv)` 前缀。

### 1.5 下载 pip 依赖包（离线安装用）

```cmd
pip download -r requirements.txt -d wheels --only-binary=:all: --extra-index-url https://download.pytorch.org/whl/cpu
```

> 这会把 requirements.txt 的所有依赖（含 torch 等传递依赖）以 `.whl` 格式下载到 `wheels/` 目录。

**预计耗时**：3-5 分钟。下载期间可能看到一些 warning，只要最后没有 ERROR 就行。

**验证**：

```cmd
dir wheels\*.whl
```

应列出 40+ 个 `.whl` 文件（约 2 GB）。

> **如果 `--only-binary=:all:` 报错**（某些包没有 Windows wheel），改成：
> ```cmd
> pip download -r requirements.txt -d wheels --extra-index-url https://download.pytorch.org/whl/cpu
> ```
> 会同时下载 `.tar.gz` 源码包。离线安装时仍大概率可用，但遇到编译失败需回到联网机器补充。

### 1.6 下载 BGE 向量模型

```cmd
python scripts\download_model.py
```

**预计耗时**：3-5 分钟（模型约 1.3 GB，从 HuggingFace 下载）。

**验证**：

```cmd
python scripts\download_model.py --check-only
```

输出 `√ 模型文件已找到` 即成功。

> **如果下载失败**（HuggingFace 连不上），设置镜像：
> ```cmd
> set HF_ENDPOINT=https://hf-mirror.com
> ```
> 然后重新执行 `python scripts\download_model.py`。

### 1.7 最终验证

对照检查整个项目目录：

```cmd
dir
```

应该看到：

```
.venv/              ← 虚拟环境（不用拷贝）
wheels/             ← ⚠️ 必须拷贝，约 2GB
models/             ← ⚠️ 必须拷贝，约 2.5GB
dm_doc/             ← ⚠️ 21 个 PDF，约 50MB
static/pdfjs/       ← ⚠️ PDF.js 查看器
scripts/            ← ⚠️ Python 脚本
app.py              ← ⚠️ 主程序
requirements.txt
setup_online.bat
setup_offline.bat
```

逐条确认：

```cmd
dir wheels\*.whl          | find /c ".whl"    REM 应 ≥ 40
dir dm_doc\*.pdf           | find /c ".pdf"    REM 应 ≥ 21
dir models\models--BAAI--bge-large-zh-v1.5\*  /s | find "safetensors"   REM 应有 model.safetensors
dir static\pdfjs\*.js      | find /c ".js"     REM 应有 2 个文件
```

### 1.8 拷贝到 U 盘

将以下内容拷贝到 U 盘/移动硬盘（**约 5 GB**）：

```
python-3.12.9-amd64.exe     ← Python 安装包（25MB）
dm_doc\                      ← 整个项目目录（约 5GB）
```

> **不需要拷贝的**（可删除以节省空间）：
> - `.venv\` 目录（要在离线机器重建）
> - `.git\` 目录
> - `__pycache__\` 目录

---

## 第二步：离线 Windows 10 — 部署

> 以下全部在**离线 Windows 10** 上操作。插入 U 盘，假设盘符为 `E:`。
>
> **前提**：离线机器已有 Python 3.7.6，本项目使用 3.12.9 且互不影响。

### 2.1 安装 Python 3.12.9（不影响 3.7.6）

**关键：不要加 `PrependPath=1`**，让系统 PATH 继续指向 3.7.6。

```cmd
E:\python-3.12.9-amd64.exe /quiet InstallAllUsers=1
```

> 只用了 `InstallAllUsers=1`，**没有 `PrependPath=1`**。Python 3.12.9 安装到 `C:\Program Files\Python312\` 但不会加入系统 PATH，`python` 命令仍然指向 3.7.6。

验证 — `python` 仍指向 3.7.6：

```cmd
python --version
```

应输出 `Python 3.7.6`。

验证 — 3.12.9 存在于安装目录：

```cmd
C:\Program Files\Python312\python.exe --version
```

应输出 `Python 3.12.9`。

> **总结**：
> | 命令 | 指向 |
> |------|------|
> | `python` | 3.7.6（系统默认，不变） |
> | `pip` | 3.7.6 的 pip |
> | `C:\Program Files\Python312\python.exe` | 3.12.9（本项目专用） |

### 2.2 拷贝项目

```cmd
xcopy E:\dm_doc C:\dm_doc /E /I
cd C:\dm_doc
```

### 2.3 创建虚拟环境（指定 Python 3.12.9）

```cmd
C:\Program Files\Python312\python.exe -m venv .venv
.venv\Scripts\activate
```

激活后，当前 cmd 窗口里 `python` 和 `pip` **暂时**指向 3.12.9：

```cmd
python --version
```

应输出 `Python 3.12.9`。

> **原理**：虚拟环境只对当前 cmd 窗口生效。关掉窗口或 `deactivate` 后，`python` 恢复为 3.7.6。其他项目的 Python 3.7.6 完全不受影响。

### 2.4 离线安装依赖 + 摄入 PDF

```cmd
setup_offline.bat
```

脚本执行（在 venv 内，使用的是 3.12.9）：

| 步骤 | 内容 | 预计耗时 |
|------|------|----------|
| `pip install --no-index --find-links wheels -r requirements.txt` | 从本地 wheels 安装全部依赖 | 2-5 分钟 |
| `python scripts\download_model.py --check-only` | 验证模型文件完整 | < 1 秒 |
| `python scripts\ingest_pdf.py` | 解析 PDF，切片，向量化入库 | 10-30 分钟（纯 CPU） |

会看到类似输出：

```
发现 7 个 PDF 文件

处理: DM8安装手册.pdf
  → 58 页, 72 chunks
处理: DM8系统管理员手册.pdf
  → 422 页, 870 chunks
...
总计 8662 条记录，开始向量化...
√ 模型文件已找到: D:\Work\代码\dm_doc\models
向量索引创建成功

✅ 已写入 8662 条记录到 LanceDB
```

> **注意**：向量化阶段 CPU 会满载，Loading weights 之后可能暂时看不到进度条，属正常现象。耐心等待即可，不要中途关闭。

### 2.5 启动

```cmd
python app.py
```

看到输出：

```
预加载模型...
模型就绪，启动界面...
* Running on local URL:  http://127.0.0.1:7860
```

浏览器打开 **http://127.0.0.1:7860**，开始搜索。

---

## 日常使用

以后每次使用：

```cmd
cd C:\dm_doc
.venv\Scripts\activate
set HF_HUB_OFFLINE=1
python app.py
```

浏览器访问 `http://127.0.0.1:7860`。

> `set HF_HUB_OFFLINE=1` 确保 huggingface_hub 不会尝试联网。app.py 和 scripts/config.py 也已内置此设置，但 cmd 中手动设置可作为兜底。

停止：`Ctrl+C`。用完可以 `deactivate` 或直接关掉 cmd 窗口——退出后 `python` 自动恢复为 3.7.6。

> ⚠️ **不要**把 `C:\Program Files\Python312\` 加到系统 PATH。保持 `python` → 3.7.6 不变，本项目完全通过 `.venv` 隔离。

---

## 后续维护

### 替换/新增 PDF 后重建索引

```cmd
cd C:\dm_doc
.venv\Scripts\activate
set HF_HUB_OFFLINE=1
python scripts\ingest_pdf.py
python app.py
```

### 调整搜索参数

编辑 `scripts\config.py`，修改后重启即生效：

```python
DEFAULT_TOP_K = 10   # 默认返回条数
MAX_TOP_K = 30       # 最大返回条数
MIN_TOP_K = 5        # 最小返回条数
GRADIO_PORT = 7860   # 端口冲突时改这里
```

---

## 常见问题

| 现象 | 原因 | 解决 |
|------|------|------|
| 忘了用 3.12.9 创建 venv，装到了 3.7.6 | 命令用了 `python` 而不是完整路径 | 删 `.venv`，用 `C:\Program Files\Python312\python.exe -m venv .venv` 重建 |
| `pip install` 报 `No matching distribution` | wheels 不完整或平台不对 | 回到联网机器重新 `pip download` |
| `ingest_pdf.py` 报 `No module named 'fitz'` | pymupdf 没装上 | 确认 venv 已激活，`pip install --no-index --find-links wheels pymupdf` |
| 搜索时 PDF 白屏 | `static/pdfjs/` 未拷贝 | 确认 `static\pdfjs\pdf.min.js` 存在 |
| `模型就绪` 之后一直不动 | 模型文件损坏 | 检查 `models\` 目录完整，重新拷贝 |
| 端口 7860 被占用 | 其他程序占用了端口 | 修改 `config.py` 中 `GRADIO_PORT` 为其他值 |
| `WinError 10060` 连接 HuggingFace 超时 | 模型文件缺失，sentence-transformers 尝试联网 | 确认已拷贝 `models/` 目录；运行 `python scripts\download_model.py --check-only` 诊断 |
| `模型文件缺失` / `--check-only` 报错 | models/ 目录未拷贝或不完整 | 回到联网机器运行 `python scripts\download_model.py`，重新拷贝 models/ |
| 向量化时卡住不动（CPU 满载） | 正常现象，8662 条记录纯 CPU 编码需 10-30 分钟 | 耐心等待，观察任务管理器确认 Python 进程仍在运行 |

---

## 离线包体积参考

| 内容 | 大小 |
|------|------|
| Python 安装包 | ~25 MB |
| wheels/ | ~2 GB |
| models/ | ~2.5 GB |
| dm_doc/ (21 个 PDF) | ~50 MB |
| static/pdfjs/ | ~1 MB |
| 项目代码 | ~100 KB |
| 摄入后 lancedb_data/ | ~200 MB |
| **U 盘总计** | **约 5 GB** |

---

## 一键命令汇总

### 联网机器（准备阶段）

```cmd
:: 1. 先手动下载 https://www.python.org/downloads/release/python-3129/ → python-3.12.9-amd64.exe
:: 2. 安装 Python
python-3.12.9-amd64.exe /quiet InstallAllUsers=1 PrependPath=1
:: 3. 重新打开 cmd，验证
python --version

:: 4. 获取项目
git clone https://github.com/ShyNodes1208/dm_doc.git
cd dm_doc

:: 5. 虚拟环境
python -m venv .venv
.venv\Scripts\activate

:: 6. 下载依赖
pip download -r requirements.txt -d wheels --only-binary=:all: --extra-index-url https://download.pytorch.org/whl/cpu

:: 7. 下载模型（如连不上 HuggingFace 先执行: set HF_ENDPOINT=https://hf-mirror.com）
python scripts\download_model.py

:: 8. 验证
dir wheels\*.whl
dir models\models--BAAI--bge-large-zh-v1.5\snapshots

:: 9. 把 python-3.12.9-amd64.exe 和整个 dm_doc\ 目录拷到 U 盘
```

### 离线机器（部署阶段，不影响 Python 3.7.6）

```cmd
:: 1. 安装 Python 3.12.9（不加 PrependPath，不污染系统 PATH）
E:\python-3.12.9-amd64.exe /quiet InstallAllUsers=1

:: 验证：python 仍是 3.7.6
python --version
:: → Python 3.7.6

:: 验证：3.12.9 在安装目录
C:\Program Files\Python312\python.exe --version
:: → Python 3.12.9

:: 2. 拷贝项目
xcopy E:\dm_doc C:\dm_doc /E /I
cd C:\dm_doc

:: 3. 用 3.12.9 创建虚拟环境 + 安装
C:\Program Files\Python312\python.exe -m venv .venv
.venv\Scripts\activate
set HF_HUB_OFFLINE=1
setup_offline.bat

:: 4. 启动
python app.py
:: → 浏览器打开 http://127.0.0.1:7860
```

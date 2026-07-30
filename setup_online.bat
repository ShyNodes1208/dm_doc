@echo off
REM ========================================
REM  达梦 PDF 知识库 — Windows 离线部署脚本
REM  在有网络的 Windows 机器上运行一次
REM ========================================

echo.
echo === 第一步：下载 Python 依赖包 ===
pip download -r requirements.txt -d wheels --only-binary=:all: --extra-index-url https://download.pytorch.org/whl/cpu

echo.
echo === 第二步：下载 embedding 模型 ===
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-large-zh-v1.5', cache_folder='models')"

echo.
echo ===================================
echo  准备完成！
echo  拷贝整个项目目录到离线机器
echo  然后在离线机器运行 setup_offline.bat
echo ===================================
pause

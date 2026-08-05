@echo off
chcp 936 >nul
REM ========================================
REM  达梦 PDF 知识库 — 离线安装
REM  前提：已从联网机器拷贝完整项目（含 wheels/ 和 models/）
REM ========================================

REM 强制离线模式：禁止 huggingface_hub 访问网络
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set HF_DATASETS_OFFLINE=1

echo.
echo === 安装 Python 依赖（离线） ===
pip install --no-index --find-links wheels -r requirements.txt

echo.
echo === 验证模型文件 ===
python scripts\download_model.py --check-only
if %errorlevel% neq 0 (
    echo.
    echo 模型文件缺失！请先在联网机器上运行 setup_online.bat
    echo 然后将整个项目目录拷贝到离线机器再运行 setup_offline.bat
    pause
    exit /b 1
)

echo === 摄入 PDF 文档 ===
python scripts\ingest_pdf.py

echo.
echo ===================================
echo  安装完成！
echo  运行: python app.py
echo  浏览器打开 http://127.0.0.1:7860
echo ===================================
pause

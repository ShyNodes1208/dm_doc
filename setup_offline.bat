@echo off
REM ========================================
REM  达梦 PDF 知识库 — 离线安装
REM  前提：已从联网机器拷贝完整项目（含 wheels/ 和 models/）
REM ========================================

echo.
echo === 安装 Python 依赖（离线） ===
pip install --no-index --find-links wheels -r requirements.txt

echo.
echo === 摄入 PDF 文档 ===
python scripts\ingest_pdf.py

echo.
echo ===================================
echo  安装完成！
echo  运行: python app.py
echo  浏览器打开 http://127.0.0.1:7860
echo ===================================
pause

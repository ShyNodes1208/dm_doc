#!/usr/bin/env python3
"""达梦数据库 PDF 知识库 — 搜索界面（离线版）。"""

from __future__ import annotations

import html
import os
import re
import sys

# ═══════════════════════════════════════════════════════════
# 离线模式：禁止 huggingface_hub / transformers 发起网络请求
# 必须在 import sentence_transformers（通过 scripts.embed）之前设置
# ═══════════════════════════════════════════════════════════
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_DATASETS_OFFLINE"] = "1"

import gradio as gr
import markdown
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))

from scripts.config import (  # noqa: E402
    DEFAULT_TOP_K,
    GRADIO_HOST,
    GRADIO_PORT,
    MAX_TOP_K,
    MIN_TOP_K,
    PDF_DIR,
    SEARCH_SNIPPET_LENGTH,
)
from scripts.embed import search, warmup  # noqa: E402


def query_keywords(query: str) -> list[str]:
    """保留中文查询词组，避免将中文拆成单字。"""
    pattern = r"[一-鿿]+|[a-zA-Z0-9_-]+"
    return [part for part in re.findall(pattern, query) if part]


def highlight_keywords(
    text: str, query: str, max_len: int = SEARCH_SNIPPET_LENGTH
) -> str:
    """高亮匹配关键词并截取摘要。"""
    keywords = query_keywords(query)
    lowered = text.lower()
    positions = [lowered.find(kw.lower()) for kw in keywords]
    positions = [p for p in positions if p >= 0]
    match_at = min(positions) if positions else 0
    start = max(0, match_at - max_len // 3)
    end = min(len(text), start + max_len)
    snippet = ("..." if start else "") + text[start:end]
    if end < len(text):
        snippet += "..."

    snippet = html.escape(snippet)
    for kw in sorted(set(keywords), key=len, reverse=True):
        escaped_kw = html.escape(kw)
        snippet = re.sub(
            re.escape(escaped_kw),
            f'<mark style="background:#fff3cd;padding:0 2px;">{escaped_kw}</mark>',
            snippet,
            flags=re.IGNORECASE,
        )
    return snippet


def do_search(query: str, top_k: int) -> str:
    """执行混合搜索，返回格式化的 HTML 结果。"""
    if not query.strip():
        return "请输入搜索内容"

    results = search(query, top_k=int(top_k))

    if not results:
        return "未找到相关结果"

    html_parts: list[str] = []
    for r in results:
        snippet = highlight_keywords(r.get("text", ""), query)
        source_url = r.get("source_url", "")
        heading_path = r.get("heading_path", "")
        chunk_text = r.get("text", "")
        score = r.get("_hybrid_score", 1 - r.get("_distance", 0))

        # 解析 PDF 路径和页码
        pdf_link = ""
        page_info = ""
        pdf_embed = ""
        if source_url.startswith("file://"):
            parsed = re.match(r"file://(.+?)(?:#page=(\d+))?$", source_url)
            if parsed:
                pdf_path = parsed.group(1)
                page_num = parsed.group(2)
                filename = os.path.basename(pdf_path)
                safe_name = html.escape(filename)
                if page_num:
                    view_url = f"/pdf-viewer/{safe_name}?page={page_num}"
                    page_info = f" &nbsp;|&nbsp; 📍 第 {page_num} 页"
                else:
                    view_url = f"/pdf-viewer/{safe_name}"
                pdf_link = f'<a href="{html.escape(view_url)}" target="_blank" style="color:#1a73e8;">📄 新标签页打开 PDF</a>'
                if page_num:
                    pdf_embed = f'''
                <details style="margin-top:8px;" open>
                    <summary>📖 内嵌查看（第{page_num}页）</summary>
                    <iframe src="{html.escape(view_url)}"
                        style="width:100%; height:650px; border:1px solid #ddd; margin-top:8px;">
                    </iframe>
                </details>'''

        # 渲染 chunk 文本为 HTML
        chunk_html = markdown.markdown(chunk_text, extensions=["fenced_code", "tables"])

        html_parts.append(f"""
        <div style="border:1px solid #ddd; padding:15px; margin:10px 0; border-radius:8px;">
            <h3 style="margin:0 0 8px 0;">{html.escape(r.get('article_title', ''))}</h3>
            <div style="color:#666; margin-bottom:8px; font-size:0.9em;">
                相似度: {score:.3f} &nbsp;|&nbsp; {pdf_link}{page_info}
            </div>
            <div style="color:#999; font-size:0.8em; margin-bottom:6px;">{html.escape(heading_path)}</div>
            <div style="color:#333; line-height:1.6;">{snippet}</div>
            <details style="margin-top:10px;">
                <summary>展开全文</summary>
                <div style="margin-top:10px; font-size:0.9em; line-height:1.7;">{chunk_html}</div>
            </details>
            {pdf_embed}
        </div>
        """)

    return "\n".join(html_parts)


def build_ui() -> gr.Blocks:
    """构建 Gradio 搜索界面。"""
    with gr.Blocks(title="达梦数据库 PDF 知识库") as demo:
        gr.Markdown("# 🔍 达梦数据库 PDF 知识库")

        with gr.Row():
            query_input = gr.Textbox(
                label="搜索内容",
                placeholder="输入关键词，如：GRANT_SCHEMA、备份恢复、dmfldr",
                scale=4,
            )
            search_btn = gr.Button("搜索", variant="primary", scale=1)

        with gr.Row():
            top_k_slider = gr.Slider(
                minimum=MIN_TOP_K,
                maximum=MAX_TOP_K,
                value=DEFAULT_TOP_K,
                step=1,
                label="返回结果数",
            )

        search_output = gr.HTML(label="搜索结果")

        search_btn.click(
            fn=do_search,
            inputs=[query_input, top_k_slider],
            outputs=search_output,
        )
        query_input.submit(
            fn=do_search,
            inputs=[query_input, top_k_slider],
            outputs=search_output,
        )

    return demo


def _serve_pdf_file(filename: str) -> FileResponse | None:
    filepath = os.path.join(PDF_DIR, filename)
    if not os.path.isfile(filepath):
        return None
    try:
        if os.path.commonpath([PDF_DIR, os.path.realpath(filepath)]) != PDF_DIR:
            return None
    except ValueError:
        return None
    return FileResponse(filepath, media_type="application/pdf",
                       headers={"Content-Disposition": "inline"})


if __name__ == "__main__":
    print("预加载模型...")
    warmup()
    print("模型就绪，启动界面...")
    demo = build_ui()

    app = FastAPI()
    gr.mount_gradio_app(app, demo, path="/")

    # ASGI 中间件：在 Gradio 之前拦截 PDF 请求
    from starlette.middleware.base import BaseHTTPMiddleware
    from urllib.parse import unquote

    _static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

    class PDFMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            path = request.url.path
            if path.startswith("/pdf-file/"):
                filename = unquote(path[len("/pdf-file/"):])
                resp = _serve_pdf_file(filename)
                if resp is not None:
                    return resp
            elif path.startswith("/static/"):
                rel = unquote(path[len("/static/"):])
                # 防路径穿越
                safe_rel = rel.replace("\\", "/").lstrip("/")
                if ".." in safe_rel:
                    return await call_next(request)
                filepath = os.path.join(_static_dir, safe_rel)
                if os.path.isfile(filepath):
                    mt = "application/javascript" if filepath.endswith(".js") else None
                    return FileResponse(filepath, media_type=mt)
            elif path.startswith("/pdf-viewer/"):
                filename = unquote(path[len("/pdf-viewer/"):])
                page = request.query_params.get("page", "1")
                return HTMLResponse(f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{filename}</title>
<style>
  body{{margin:0;background:#525659;display:flex;flex-direction:column;height:100vh}}
  #toolbar{{padding:8px 16px;background:#323639;color:#fff;font:14px sans-serif;display:flex;align-items:center;gap:12px}}
  #toolbar a{{color:#8ab4f8}}
  #viewer{{flex:1;overflow:auto}}
  canvas{{display:block;margin:20px auto;box-shadow:0 2px 8px rgba(0,0,0,.3)}}
</style></head>
<body>
<div id="toolbar">
  <span>{filename}</span>
  <span id="pageInfo"></span>
  <a href="/pdf-file/{filename}">⬇ 下载</a>
</div>
<div id="viewer"></div>
<script src="/static/pdfjs/pdf.min.js"></script>
<script>
pdfjsLib.GlobalWorkerOptions.workerSrc='/static/pdfjs/pdf.worker.min.js';
const url='/pdf-file/{filename}';
const targetPage=parseInt('{page}')||1;
pdfjsLib.getDocument(url).promise.then(function(pdf){{
  document.getElementById('pageInfo').textContent='第 '+targetPage+' / '+pdf.numPages+' 页';
  function render(pageNum){{
    pdf.getPage(pageNum).then(function(page){{
      var scale=1.5;
      var viewport=page.getViewport({{scale:scale}});
      var canvas=document.createElement('canvas');
      canvas.width=viewport.width;
      canvas.height=viewport.height;
      document.getElementById('viewer').appendChild(canvas);
      page.render({{canvasContext:canvas.getContext('2d'),viewport:viewport}});
    }});
  }}
  render(targetPage);
  for(var i=targetPage+1;i<=Math.min(targetPage+4,pdf.numPages);i++)render(i);
}});
</script>
</body></html>""")
            return await call_next(request)

    app.add_middleware(PDFMiddleware)
    uvicorn.run(app, host=GRADIO_HOST, port=GRADIO_PORT)

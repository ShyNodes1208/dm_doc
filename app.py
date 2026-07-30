#!/usr/bin/env python3
"""Gradio 搜索界面 — 达梦数据库知识库。"""

from __future__ import annotations

import html
import os
import re
import sys

import gradio as gr
import markdown
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse
from starlette.staticfiles import StaticFiles

# 项目根目录加入 path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))

from scripts.config import (  # noqa: E402
    BLOG_COLUMNS,
    DEFAULT_TOP_K,
    GRADIO_HOST,
    GRADIO_PORT,
    IMAGES_DIR,
    MARKDOWN_DIR,
    MAX_TOP_K,
    MIN_TOP_K,
    PDF_DIR,
    SEARCH_SNIPPET_LENGTH,
)
from scripts.chunk import parse_frontmatter  # noqa: E402
from scripts.embed import search, warmup  # noqa: E402


def query_keywords(query: str) -> list[str]:
    """保留中文查询词组，避免将中文拆成单字。"""
    pattern = r"[\u4e00-\u9fff]+|[a-zA-Z0-9_-]+"
    return [part for part in re.findall(pattern, query) if part]


def highlight_keywords(
    text: str, query: str, max_len: int = SEARCH_SNIPPET_LENGTH
) -> str:
    """高亮匹配关键词并截取摘要。"""
    keywords = query_keywords(query)
    lowered = text.lower()
    positions = [lowered.find(keyword.lower()) for keyword in keywords]
    positions = [position for position in positions if position >= 0]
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


def do_search(query: str, top_k: int, column_filter: str) -> str:
    """执行搜索，返回格式化的 HTML 结果。"""
    if not query.strip():
        return "请输入搜索内容"

    column = None if column_filter == "全部" else column_filter
    results = search(query, top_k=int(top_k), column_filter=column)

    if not results:
        return "未找到相关结果"

    html_parts: list[str] = []
    for r in results:
        score = 1 - r.get("_distance", 0)
        snippet = highlight_keywords(r.get("text", ""), query)
        source_url = r.get("source_url", "")
        heading_path = r.get("heading_path", "")

        # 解析 PDF 路径和页码
        pdf_embed = ""
        pdf_link = ""
        page_info = ""
        if source_url.startswith("file://"):
            parsed = re.match(r"file://(.+?)(?:#page=(\d+))?$", source_url)
            if parsed:
                pdf_path = parsed.group(1)
                page_num = parsed.group(2)
                filename = os.path.basename(pdf_path)
                safe_name = html.escape(filename)
                if page_num:
                    view_url = f"/pdf-viewer/{safe_name}?page={page_num}"
                    href = f"/pdf-file/{safe_name}"
                    page_info = f" &nbsp;|&nbsp; 📍 第 {page_num} 页"
                else:
                    view_url = f"/pdf-viewer/{safe_name}"
                    href = f"/pdf-file/{safe_name}"
                pdf_link = f'<a href="{html.escape(view_url)}" target="_blank" style="color:#1a73e8;">📄 在新标签页打开（跳至指定页）</a>'
                pdf_embed = f'''
                <details style="margin-top:8px;" open>
                    <summary>📖 内嵌查看（第{page_num}页）</summary>
                    <iframe src="{html.escape(view_url)}"
                        style="width:100%; height:650px; border:1px solid #ddd; margin-top:8px;">
                    </iframe>
                </details>''' if page_num else ""
        elif source_url:
            pdf_link = f'<a href="{html.escape(source_url)}" target="_blank">查看原文</a>'
        elif source_url:
            pdf_link = f'<a href="{html.escape(source_url)}" target="_blank">查看原文</a>'

        full_md = load_search_result_article(r)
        full_html = markdown.markdown(
            full_md, extensions=["fenced_code", "tables"]
        )

        html_parts.append(
            f"""
        <div style="border:1px solid #ddd; padding:15px; margin:10px 0; border-radius:8px;">
            <h3 style="margin:0 0 8px 0;">{html.escape(r.get('article_title', ''))}</h3>
            <div style="color:#666; margin-bottom:8px; font-size:0.9em;">
                相似度: {score:.3f} &nbsp;|&nbsp; {pdf_link}{page_info}
            </div>
            <div style="color:#999; font-size:0.8em; margin-bottom:6px;">{html.escape(heading_path)}</div>
            <div style="color:#333; line-height:1.6;">{snippet}</div>
            <details style="margin-top:10px;">
                <summary>展开全文</summary>
                <div style="margin-top:10px; font-size:0.9em; line-height:1.7;">{full_html}</div>
            </details>
            {pdf_embed}
        </div>
        """
        )

    return "\n".join(html_parts)


def strip_column_label(label: str) -> str:
    """从带文章数的标签中提取专栏名，如 '启蒙篇 (23)' → '启蒙篇'。"""
    return re.sub(r"\s*\(\d+\)$", "", label)


def available_columns() -> list[str]:
    """返回可浏览专栏，并在存在文章时包含未分类目录。"""
    columns = list(BLOG_COLUMNS)
    uncategorized = os.path.join(MARKDOWN_DIR, "uncategorized")
    if os.path.isdir(uncategorized) and any(
        name.endswith(".md") for name in os.listdir(uncategorized)
    ):
        columns.append("uncategorized")
    return columns


def safe_article_path(column: str, filename: str) -> str | None:
    """解析文章路径，并确保路径始终位于 Markdown 根目录内。"""
    root = os.path.realpath(MARKDOWN_DIR)
    candidate = os.path.realpath(os.path.join(root, column, filename))
    try:
        if os.path.commonpath([root, candidate]) != root:
            return None
    except ValueError:
        return None
    return candidate if os.path.isfile(candidate) else None


def render_local_images(markdown: str) -> str:
    """将本地图片链接转换为 Gradio 允许访问的文件路由。"""
    image_root = os.path.realpath(IMAGES_DIR)

    def replace(match: re.Match[str]) -> str:
        filename = os.path.basename(match.group(1))
        image_path = os.path.realpath(os.path.join(image_root, filename))
        if os.path.commonpath([image_root, image_path]) != image_root:
            return match.group(0)
        return f"](/gradio_api/file={image_path})"

    return re.sub(r"\]\(\.\./\.\./images/([^/)]+)\)", replace, markdown)


def list_articles(column: str) -> list[str]:
    """列出某专栏下所有文章。"""
    column = strip_column_label(column)
    if column == "全部":
        articles: list[str] = []
        for col in available_columns():
            articles.extend(list_articles(col))
        return sorted(set(articles))

    root = os.path.realpath(MARKDOWN_DIR)
    col_dir = os.path.realpath(os.path.join(root, column))
    try:
        if os.path.commonpath([root, col_dir]) != root:
            return []
    except ValueError:
        return []
    if not os.path.isdir(col_dir):
        return []
    return sorted(
        name
        for name in os.listdir(col_dir)
        if name.endswith(".md") and safe_article_path(column, name)
    )


def load_article(column: str, filename: str) -> str:
    """加载文章内容。"""
    column = strip_column_label(column)
    if not filename:
        return "请选择一篇文章"

    filepath = safe_article_path(column, filename)
    if not filepath:
        # 跨专栏搜索
        for col in available_columns():
            filepath = safe_article_path(col, filename)
            if filepath:
                break
        else:
            return "文章未找到"

    with open(filepath, "r", encoding="utf-8") as f:
        return render_local_images(f.read())


def article_source_url(article_text: str) -> str:
    """从 frontmatter 精确读取 source_url。"""
    meta, _ = parse_frontmatter(article_text)
    return meta.get("source_url", "")


def load_search_result_article(result: dict) -> str:
    """根据搜索结果的来源 URL 加载整篇 Markdown（去除 frontmatter + 渲染图片）。"""
    source_url = result.get("source_url", "")
    id_match = re.search(r"/article/details/(\d+)", source_url)
    suffix = f"_{id_match.group(1)}.md" if id_match else ""
    for column in available_columns():
        col_dir = os.path.join(MARKDOWN_DIR, column)
        if not os.path.isdir(col_dir):
            continue
        for filename in os.listdir(col_dir):
            if not filename.endswith(".md"):
                continue
            filepath = safe_article_path(column, filename)
            if not filepath:
                continue
            with open(filepath, "r", encoding="utf-8") as f:
                article = f.read()
            if (suffix and filename.endswith(suffix)) or (
                source_url and article_source_url(article) == source_url
            ):
                _, body = parse_frontmatter(article)
                return render_local_images(body)
    return result.get("text", "")


def update_article_list(column: str) -> gr.Dropdown:
    """专栏切换时更新文章列表。"""
    articles = list_articles(column)
    return gr.Dropdown(choices=articles, value=articles[0] if articles else None)


def get_column_counts() -> dict[str, int]:
    """统计各专栏文章数。"""
    counts = {}
    for col in available_columns():
        counts[col] = len(list_articles(col))
    return counts


def build_ui() -> gr.Blocks:
    """构建 Gradio 界面。"""
    counts = get_column_counts()
    columns = available_columns()
    column_choices = ["全部"] + columns
    browse_choices = [f"{col} ({counts.get(col, 0)})" for col in columns]

    with gr.Blocks(title="达梦数据库知识库") as demo:
        gr.Markdown("# 🔍 达梦数据库知识库")

        with gr.Tab("搜索"):
            with gr.Row():
                query_input = gr.Textbox(
                    label="搜索内容",
                    placeholder="输入搜索内容，如：数据库连接报错 -6007",
                    scale=4,
                )
                search_btn = gr.Button("搜索", variant="primary", scale=1)

            with gr.Row():
                top_k_slider = gr.Slider(
                    minimum=MIN_TOP_K,
                    maximum=MAX_TOP_K,
                    value=DEFAULT_TOP_K,
                    step=1,
                    label="Top K",
                )
                column_filter = gr.Dropdown(
                    choices=column_choices,
                    value="全部",
                    label="专栏过滤",
                )

            search_output = gr.HTML(label="搜索结果")

            search_btn.click(
                fn=do_search,
                inputs=[query_input, top_k_slider, column_filter],
                outputs=search_output,
            )
            query_input.submit(
                fn=do_search,
                inputs=[query_input, top_k_slider, column_filter],
                outputs=search_output,
            )

        with gr.Tab("浏览"):
            with gr.Row():
                with gr.Column(scale=1):
                    browse_column = gr.Radio(
                        choices=browse_choices,
                        label="专栏",
                        value=browse_choices[0],
                    )
                    article_list = gr.Dropdown(
                        label="文章",
                        choices=list_articles(columns[0]),
                        interactive=True,
                    )

                with gr.Column(scale=3):
                    article_display = gr.Markdown(label="文章内容")

            browse_column.change(
                fn=update_article_list,
                inputs=[browse_column],
                outputs=[article_list],
            )
            article_list.change(
                fn=load_article,
                inputs=[browse_column, article_list],
                outputs=[article_display],
            )
            demo.load(
                fn=load_article,
                inputs=[browse_column, article_list],
                outputs=[article_display],
            )

    return demo


def _serve_pdf_file(filename: str) -> FileResponse | None:
    """安全地返回 PDF 文件响应。"""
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

    class PDFMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            path = request.url.path
            # /pdf-file/xxx.pdf → 返回 inline PDF
            if path.startswith("/pdf-file/"):
                filename = unquote(path[len("/pdf-file/"):])
                resp = _serve_pdf_file(filename)
                if resp is not None:
                    return resp
            # /pdf-viewer/xxx.pdf?page=N → PDF.js 查看器（支持页码跳转）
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
<script src="https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js"></script>
<script>
pdfjsLib.GlobalWorkerOptions.workerSrc='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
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
  // 继续渲染后续几页
  for(var i=targetPage+1;i<=Math.min(targetPage+4,pdf.numPages);i++)render(i);
}});
</script>
</body></html>""")
            return await call_next(request)

    app.add_middleware(PDFMiddleware)
    uvicorn.run(app, host=GRADIO_HOST, port=GRADIO_PORT)

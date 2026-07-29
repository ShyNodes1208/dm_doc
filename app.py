#!/usr/bin/env python3
"""Gradio 搜索界面 — 达梦数据库知识库。"""

from __future__ import annotations

import html
import os
import re
import sys

import gradio as gr

# 项目根目录加入 path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))

from scripts.config import (  # noqa: E402
    BLOG_COLUMNS,
    DEFAULT_TOP_K,
    GRADIO_HOST,
    GRADIO_PORT,
    MARKDOWN_DIR,
    MAX_TOP_K,
    MIN_TOP_K,
)
from scripts.embed import search  # noqa: E402


def highlight_keywords(text: str, query: str, max_len: int = 300) -> str:
    """高亮匹配关键词并截取摘要。"""
    keywords = re.findall(r"[\u4e00-\u9fff]|[a-zA-Z0-9_-]+", query)
    keywords = [k for k in keywords if len(k) >= 2 or re.match(r"[\u4e00-\u9fff]", k)]

    snippet = text[:max_len]
    if len(text) > max_len:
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
        url_link = (
            f'<a href="{html.escape(source_url)}" target="_blank">查看原文</a>'
            if source_url
            else ""
        )
        full_text = html.escape(r.get("text", ""))

        html_parts.append(
            f"""
        <div style="border:1px solid #ddd; padding:15px; margin:10px 0; border-radius:8px;">
            <h3 style="margin:0 0 8px 0;">{html.escape(r.get('article_title', ''))}</h3>
            <div style="color:#666; margin-bottom:8px;">
                专栏: {html.escape(r.get('column', ''))} &nbsp;|&nbsp;
                相似度: {score:.3f} &nbsp;|&nbsp; {url_link}
            </div>
            <div style="color:#333; line-height:1.6;">{snippet}</div>
            <details style="margin-top:10px;">
                <summary>展开全文</summary>
                <div style="white-space: pre-wrap; margin-top:10px; font-size:0.9em;">{full_text}</div>
            </details>
        </div>
        """
        )

    return "\n".join(html_parts)


def strip_column_label(label: str) -> str:
    """从带文章数的标签中提取专栏名，如 '启蒙篇 (23)' → '启蒙篇'。"""
    return re.sub(r"\s*\(\d+\)$", "", label)


def list_articles(column: str) -> list[str]:
    """列出某专栏下所有文章。"""
    column = strip_column_label(column)
    if column == "全部":
        articles: list[str] = []
        for col in BLOG_COLUMNS:
            articles.extend(list_articles(col))
        return sorted(set(articles))

    col_dir = os.path.join(MARKDOWN_DIR, column)
    if not os.path.exists(col_dir):
        return []
    return sorted(f for f in os.listdir(col_dir) if f.endswith(".md"))


def load_article(column: str, filename: str) -> str:
    """加载文章内容。"""
    column = strip_column_label(column)
    if not filename:
        return "请选择一篇文章"

    filepath = os.path.join(MARKDOWN_DIR, column, filename)
    if not os.path.exists(filepath):
        # 跨专栏搜索
        for col in BLOG_COLUMNS:
            filepath = os.path.join(MARKDOWN_DIR, col, filename)
            if os.path.exists(filepath):
                break
        else:
            return "文章未找到"

    with open(filepath, "r", encoding="utf-8") as f:
        return f.read()


def update_article_list(column: str) -> gr.Dropdown:
    """专栏切换时更新文章列表。"""
    articles = list_articles(column)
    return gr.Dropdown(choices=articles, value=articles[0] if articles else None)


def get_column_counts() -> dict[str, int]:
    """统计各专栏文章数。"""
    counts = {}
    for col in BLOG_COLUMNS:
        counts[col] = len(list_articles(col))
    return counts


def build_ui() -> gr.Blocks:
    """构建 Gradio 界面。"""
    counts = get_column_counts()
    column_choices = ["全部"] + list(BLOG_COLUMNS.keys())
    browse_choices = [f"{col} ({counts.get(col, 0)})" for col in BLOG_COLUMNS]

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
                        choices=list_articles("启蒙篇"),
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


if __name__ == "__main__":
    demo = build_ui()
    demo.launch(server_name=GRADIO_HOST, server_port=GRADIO_PORT)

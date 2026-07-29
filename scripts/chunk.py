#!/usr/bin/env python3
"""Markdown 文档切片 — 标题优先 + 固定长度兜底。"""

from __future__ import annotations

import os
import re
import sys
from glob import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import CHUNK_OVERLAP, CHUNK_SIZE, MARKDOWN_DIR  # noqa: E402

# YAML frontmatter 解析
FRONTMATTER_PATTERN = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """解析 YAML frontmatter，返回 (metadata_dict, body)。"""
    match = FRONTMATTER_PATTERN.match(text)
    if not match:
        return {}, text

    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, _, val = line.partition(":")
            meta[key.strip()] = val.strip()
    body = text[match.end() :]
    return meta, body


def extract_title(md_text: str, frontmatter: dict[str, str]) -> str:
    """提取文章标题。"""
    if frontmatter.get("title"):
        return frontmatter["title"]
    for line in md_text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return "untitled"


def extract_column(filepath: str, frontmatter: dict[str, str]) -> str:
    """从路径或 frontmatter 提取专栏名。"""
    if frontmatter.get("column"):
        return frontmatter["column"]
    # 从目录路径提取
    parts = filepath.replace("\\", "/").split("/")
    if "markdown" in parts:
        idx = parts.index("markdown")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return "uncategorized"


def extract_source_url(frontmatter: dict[str, str], md_text: str) -> str:
    """提取原文 URL。"""
    if frontmatter.get("source_url"):
        return frontmatter["source_url"]
    # 从正文中搜索 CSDN 链接
    match = re.search(r"https?://blog\.csdn\.net/[^\s)]+", md_text)
    return match.group(0) if match else ""


def split_by_headings(md_text: str) -> list[dict]:
    """按 h2/h3 标题边界切分 Markdown。"""
    sections: list[dict] = []
    current_heading: str | None = None
    current_text: list[str] = []

    for line in md_text.split("\n"):
        if line.startswith("## ") or line.startswith("### "):
            if current_text:
                sections.append(
                    {"heading": current_heading, "content": "\n".join(current_text)}
                )
            current_heading = line
            current_text = [line]
        else:
            current_text.append(line)

    if current_text:
        sections.append(
            {"heading": current_heading, "content": "\n".join(current_text)}
        )

    return sections


def is_single_code_block(content: str) -> bool:
    """判断内容是否仅为一个代码块（标题行除外）。"""
    lines = [l for l in content.split("\n") if l.strip()]
    if not lines:
        return False
    # 跳过标题行
    start = 1 if lines[0].startswith("#") else 0
    body_lines = lines[start:]
    if len(body_lines) <= 2:
        return any(l.strip().startswith("```") for l in body_lines)
    return False


def chunk_section(section: dict, chunk_size: int, overlap: int) -> list[str]:
    """对单个标题段落做固定长度切分（段落超过 chunk_size 时）。"""
    text = section["content"]
    heading = section.get("heading")

    # 短段落或标题+单代码块：整段作为一个 chunk
    if len(text) <= chunk_size or is_single_code_block(text):
        return [text]

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk_text = text[start:end]
        if heading and start > 0:
            chunk_text = heading + "\n" + chunk_text
        chunks.append(chunk_text)
        if end >= len(text):
            break
        start += chunk_size - overlap

    return chunks


def build_heading_path(chunk_text: str) -> str:
    """从 chunk 文本中提取标题路径。"""
    headings: list[str] = []
    for line in chunk_text.split("\n"):
        if line.startswith("## ") or line.startswith("### "):
            headings.append(line.strip())
    return " > ".join(headings) if headings else ""


def chunk_article(filepath: str) -> list[dict]:
    """对单篇文章执行完整切片流程。"""
    with open(filepath, "r", encoding="utf-8") as f:
        raw_text = f.read()

    frontmatter, md_text = parse_frontmatter(raw_text)
    title = extract_title(md_text, frontmatter)
    column = extract_column(filepath, frontmatter)
    url = extract_source_url(frontmatter, md_text)

    sections = split_by_headings(md_text)

    if len(sections) < 2:
        text_chunks = chunk_section(
            {"heading": None, "content": md_text}, CHUNK_SIZE, CHUNK_OVERLAP
        )
    else:
        text_chunks: list[str] = []
        for sec in sections:
            text_chunks.extend(chunk_section(sec, CHUNK_SIZE, CHUNK_OVERLAP))

    results: list[dict] = []
    for i, chunk_text in enumerate(text_chunks):
        results.append(
            {
                "text": chunk_text.strip(),
                "metadata": {
                    "article_title": title,
                    "column": column,
                    "chunk_index": i,
                    "source_url": url,
                    "heading_path": build_heading_path(chunk_text),
                },
            }
        )
    return results


def chunk_all_articles() -> list[dict]:
    """读取 markdown 目录下所有文章并切片。"""
    pattern = os.path.join(MARKDOWN_DIR, "**", "*.md")
    files = sorted(glob(pattern, recursive=True))
    all_chunks: list[dict] = []

    for filepath in files:
        chunks = chunk_article(filepath)
        all_chunks.extend(chunks)
        rel = os.path.relpath(filepath, MARKDOWN_DIR)
        print(f"  {rel}: {len(chunks)} chunks")

    return all_chunks


def main() -> None:
    print(f"正在切片 {MARKDOWN_DIR} 下的 Markdown 文件...\n")
    chunks = chunk_all_articles()
    print(f"\n共生成 {len(chunks)} 个 chunks")


if __name__ == "__main__":
    main()

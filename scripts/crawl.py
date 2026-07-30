#!/usr/bin/env python3
"""爬取 CSDN 博客文章，下载图片，按专栏整理 Markdown。"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from firecrawl import FirecrawlApp

# 将 scripts 目录加入 path，便于直接运行
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import (  # noqa: E402
    BLOG_COLUMNS,
    BLOG_URL,
    CRAWL_DELAY,
    CRAWL_TIMEOUT,
    EXPECTED_ARTICLE_COUNT,
    FILENAME_MAX_LENGTH,
    FIRECRAWL_API_KEY,
    FIRECRAWL_API_URL,
    FIRECRAWL_MAP_LIMIT,
    HTTP_TIMEOUT,
    IMAGES_DIR,
    LOG_DIR,
    MARKDOWN_DIR,
    MAX_RETRIES,
    RAW_DIR,
    ensure_dirs,
)

# 匹配 Markdown 图片语法
IMG_PATTERN = re.compile(r"!\[.*?\]\((https?://[^\s)]+)\)")
# CSDN 文章 URL
ARTICLE_URL_PATTERN = re.compile(
    r"https?://blog\.csdn\.net/ai20110304/article/details/\d+"
)
# 从 URL 提取文章 ID
ARTICLE_ID_PATTERN = re.compile(r"/article/details/(\d+)")

CRAWL_ERROR_LOG = os.path.join(LOG_DIR, "crawl_errors.log")
CSDN_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://blog.csdn.net/",
}


def log(msg: str) -> None:
    """打印带时间戳的日志。"""
    print(msg, flush=True)


def log_error(url: str, error: str) -> None:
    """记录爬取失败到日志文件。"""
    os.makedirs(LOG_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(CRAWL_ERROR_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {url} - {error}\n")


def sanitize_filename(name: str, max_len: int = FILENAME_MAX_LENGTH) -> str:
    """清理文件名中的非法字符。"""
    name = re.sub(r'[\\/:*?"<>|]', "_", name.strip())
    name = re.sub(r"\s+", " ", name)
    return name[:max_len] if name else "untitled"


def extract_article_id(url: str) -> str:
    """从文章 URL 提取数字 ID。"""
    match = ARTICLE_ID_PATTERN.search(url)
    return match.group(1) if match else "unknown"


def get_firecrawl_app() -> FirecrawlApp:
    """初始化 Firecrawl 客户端。"""
    kwargs = {"api_url": FIRECRAWL_API_URL}
    if FIRECRAWL_API_KEY:
        kwargs["api_key"] = FIRECRAWL_API_KEY
    return FirecrawlApp(**kwargs)


def discover_urls_via_map(app: FirecrawlApp) -> list[str]:
    """使用 Firecrawl map 发现博客下所有文章 URL。"""
    log("正在通过 Firecrawl map 发现文章 URL...")
    result = app.map_url(BLOG_URL, limit=FIRECRAWL_MAP_LIMIT)

    links: list[str] = []
    if hasattr(result, "links") and result.links:
        for item in result.links:
            url = item.url if hasattr(item, "url") else str(item)
            links.append(url)
    elif isinstance(result, dict):
        for item in result.get("links", []):
            url = item.get("url", item) if isinstance(item, dict) else item
            links.append(str(url))

    # 只保留文章详情页
    articles = sorted(set(u for u in links if ARTICLE_URL_PATTERN.match(u)))
    log(f"发现 {len(articles)} 篇文章 URL")
    return articles


def fetch_column_article_map() -> dict[str, str]:
    """从 CSDN 专栏页面抓取 URL → 专栏目录名 映射。"""
    url_to_column: dict[str, str] = {}

    for column_dir, column_name in BLOG_COLUMNS.items():
        # 在博客首页搜索专栏链接
        try:
            resp = requests.get(BLOG_URL, headers=CSDN_HEADERS, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            column_link = None
            for a in soup.find_all("a", href=True):
                text = a.get_text(strip=True)
                if column_name in text or column_dir in text:
                    href = a["href"]
                    if "category" in href or "article/list" in href:
                        column_link = urljoin(BLOG_URL, href)
                        break

            if not column_link:
                # 备选：直接搜索含专栏名的链接
                for a in soup.find_all("a", href=True):
                    if column_name.replace("--", "") in a.get_text():
                        column_link = urljoin(BLOG_URL, a["href"])
                        break

            if column_link:
                _collect_articles_from_column(column_link, column_dir, url_to_column)
        except Exception as e:
            log(f"专栏 [{column_dir}] 列表抓取失败: {e}")

    return url_to_column


def _collect_articles_from_column(
    column_url: str, column_dir: str, url_to_column: dict[str, str]
) -> None:
    """分页抓取专栏下的文章链接。"""
    for page in range(1, 20):
        page_url = column_url
        if "?" in page_url:
            page_url = re.sub(r"page=\d+", f"page={page}", page_url)
        elif page > 1:
            sep = "&" if "?" in page_url else "?"
            page_url = f"{page_url}{sep}page={page}"

        try:
            resp = requests.get(page_url, headers=CSDN_HEADERS, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
        except Exception:
            break

        soup = BeautifulSoup(resp.text, "html.parser")
        found = 0
        for a in soup.find_all("a", href=True):
            href = urljoin(BLOG_URL, a["href"])
            if ARTICLE_URL_PATTERN.match(href):
                url_to_column[href] = column_dir
                found += 1

        if found == 0 and page > 1:
            break


def fetch_urls_via_csdn_api() -> list[str]:
    """从 CSDN 用户文章列表 API 获取全部文章 URL（备选）。"""
    urls: list[str] = []
    page = 1
    while page <= 10:
        api = (
            "https://blog.csdn.net/community/home-api/v1/get-business-list"
            f"?page={page}&size=20&businessType=blog"
            f"&username=ai20110304&orderby=&noMore=false"
        )
        try:
            resp = requests.get(api, headers=CSDN_HEADERS, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            log(f"CSDN API 请求失败 (page={page}): {e}")
            break

        items = data.get("data", {}).get("list", [])
        if not items:
            break

        for item in items:
            art_url = item.get("url") or item.get("articleUrl")
            if art_url and ARTICLE_URL_PATTERN.match(art_url):
                urls.append(art_url)

        if not data.get("data", {}).get("hasMore", False):
            break
        page += 1

    return sorted(set(urls))


def dedupe_urls_by_article_id(
    api_urls: list[str], map_urls: list[str]
) -> list[str]:
    """按 article_id 去重；同一 ID 优先保留 CSDN API 的 URL。"""
    by_id: dict[str, str] = {}
    for url in map_urls:
        article_id = extract_article_id(url)
        key = article_id if article_id != "unknown" else url
        by_id[key] = url
    for url in api_urls:
        article_id = extract_article_id(url)
        key = article_id if article_id != "unknown" else url
        by_id[key] = url
    return sorted(
        by_id.values(),
        key=lambda u: (extract_article_id(u) == "unknown", extract_article_id(u)),
    )


def discover_urls_via_scrape(app: FirecrawlApp) -> list[str]:
    """通过 Firecrawl scrape 渲染博客首页，提取文章链接（绕过 Cloudflare）。"""
    log("正在通过 Firecrawl scrape 发现文章 URL...")
    seen: set[str] = set()
    urls: list[str] = []
    for page in range(1, 20):
        page_url = f"{BLOG_URL}?page={page}"
        try:
            result = app.scrape_url(
                page_url,
                formats=["markdown"],
                only_main_content=False,
                wait_for=3000,
            )
            md = (
                result.markdown
                if hasattr(result, "markdown")
                else result.get("markdown", "")
            )
            found = sorted(set(ARTICLE_URL_PATTERN.findall(md)))
            new = [u for u in found if extract_article_id(u) not in seen
                   and extract_article_id(u) != "unknown"]
            if not new and page > 1:
                break
            for u in new:
                seen.add(extract_article_id(u))
            urls.extend(new)
            log(f"  第 {page} 页: {len(new)} 篇 (累计 {len(urls)})")
        except Exception as e:
            log(f"  第 {page} 页失败: {e}")
            if page == 1:
                raise
            break
    log(f"Firecrawl scrape 共发现 {len(urls)} 篇文章 URL")
    return urls


def discover_all_urls(app: FirecrawlApp, *, require_full_count: bool = False) -> list[str]:
    """综合多种方式发现文章 URL：优先 Firecrawl scrape，备选 map + API。"""
    try:
        urls = discover_urls_via_scrape(app)
    except Exception as e:
        log(f"Firecrawl scrape 失败: {e}，尝试备选方案...")
        api_urls = fetch_urls_via_csdn_api()
        try:
            map_urls = discover_urls_via_map(app)
        except Exception as ex:
            log(f"Firecrawl map 请求失败: {ex}")
            map_urls = []
        urls = dedupe_urls_by_article_id(api_urls, map_urls)
    else:
        # 用 api 结果做 URL 优先（确定性更强），同时合并 map
        try:
            api_urls = fetch_urls_via_csdn_api()
        except Exception:
            api_urls = []
        try:
            map_urls = discover_urls_via_map(app)
        except Exception:
            map_urls = []
        urls = dedupe_urls_by_article_id(api_urls, map_urls + urls)
    log(f"合并后共 {len(urls)} 篇文章（按 article_id 去重）")
    if require_full_count and len(urls) < EXPECTED_ARTICLE_COUNT:
        raise RuntimeError(
            f"只发现 {len(urls)} 篇文章，少于预期的 {EXPECTED_ARTICLE_COUNT} 篇；"
            "为避免静默漏爬，已停止，请检查 CSDN API 和 Firecrawl"
        )
    return urls


def scrape_markdown(app: FirecrawlApp, url: str) -> tuple[str, object | None]:
    """爬取单篇文章，返回 (markdown, metadata)。"""
    result = app.scrape_url(
        url,
        formats=["markdown"],
        only_main_content=True,
        wait_for=1000,
        timeout=CRAWL_TIMEOUT * 1000,
    )

    # 兼容 v1 dict / v2 Document 两种返回格式
    if hasattr(result, "markdown"):
        md = result.markdown or ""
        meta = getattr(result, "metadata", None)
    elif isinstance(result, dict):
        md = result.get("markdown", "")
        meta = result.get("metadata")
    else:
        md = str(result)
        meta = None

    return md, meta


def extract_title(md_text: str, metadata: object | None = None) -> str:
    """从 Markdown 或元数据提取文章标题。"""
    if metadata:
        title = getattr(metadata, "title", None)
        if title:
            return str(title).strip()
        if isinstance(metadata, dict) and metadata.get("title"):
            return str(metadata["title"]).strip()

    for line in md_text.splitlines():
        line = line.strip()
        if line.startswith("# "):
            return line[2:].strip()

    return "untitled"


def detect_column(
    url: str, md_text: str, metadata: object | None, url_to_column: dict[str, str]
) -> str:
    """识别文章所属专栏，返回目录名。"""
    if url in url_to_column:
        return url_to_column[url]

    # 从元数据提取
    meta_text = ""
    if metadata:
        if hasattr(metadata, "model_dump"):
            meta_text = str(metadata.model_dump())
        elif isinstance(metadata, dict):
            meta_text = str(metadata)
        else:
            meta_text = str(metadata)

    search_text = md_text[:3000] + meta_text
    for column_dir, column_name in BLOG_COLUMNS.items():
        if column_name in search_text or column_dir in search_text:
            return column_dir

    return "uncategorized"


def download_images(md_text: str, article_id: str) -> tuple[str, int]:
    """下载 Markdown 中的图片，改写为相对路径。"""
    urls = IMG_PATTERN.findall(md_text)
    if not urls:
        return md_text, 0

    count = 0
    for i, img_url in enumerate(urls):
        try:
            resp = requests.get(img_url, headers=CSDN_HEADERS, timeout=HTTP_TIMEOUT)
            resp.raise_for_status()
            ext = img_url.split(".")[-1].split("?")[0] or "png"
            if len(ext) > 5:
                ext = "png"
            filename = f"{article_id}_{i + 1}.{ext}"
            filepath = os.path.join(IMAGES_DIR, filename)
            with open(filepath, "wb") as f:
                f.write(resp.content)
            md_text = md_text.replace(img_url, f"../../images/{filename}")
            count += 1
        except Exception as e:
            log(f"  图片下载失败: {img_url} - {e}")
            # 保留原始 URL 作为 fallback

    return md_text, count


def build_frontmatter(title: str, source_url: str, column: str) -> str:
    """生成 YAML frontmatter。"""
    return (
        f"---\n"
        f"title: {title}\n"
        f"source_url: {source_url}\n"
        f"column: {column}\n"
        f"---\n\n"
    )


def read_source_url_from_file(filepath: str) -> str | None:
    """从 Markdown frontmatter 读取 source_url。"""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            head = f.read(2048)
    except OSError:
        return None
    match = re.search(r"^source_url:\s*(.+)$", head, re.MULTILINE)
    return match.group(1).strip() if match else None


def cleanup_legacy_article_files(
    source_url: str,
    article_id: str,
    new_filename: str,
    column: str,
) -> None:
    """删除同篇文章的旧格式文件，避免 标题.md 与 标题_ID.md 并存。"""
    target_col_dir = os.path.join(MARKDOWN_DIR, column)
    preserve_dirs = {
        os.path.realpath(RAW_DIR),
        os.path.realpath(target_col_dir),
    }

    scan_dirs = [RAW_DIR]
    scan_dirs.extend(
        os.path.join(MARKDOWN_DIR, col)
        for col in list(BLOG_COLUMNS.keys()) + ["uncategorized"]
    )

    for directory in scan_dirs:
        if not os.path.isdir(directory):
            continue
        real_dir = os.path.realpath(directory)
        for name in os.listdir(directory):
            if not name.endswith(".md"):
                continue
            # 仅跳过即将写入的目标专栏目录和 RAW_DIR 中的新文件名
            if name == new_filename and real_dir in preserve_dirs:
                continue

            path = os.path.join(directory, name)
            file_url = read_source_url_from_file(path)

            should_remove = False
            if name.endswith(f"_{article_id}.md"):
                should_remove = True
            elif file_url == source_url:
                # 含旧格式 标题.md：须 frontmatter source_url 一致，避免同标题跨专栏误删
                should_remove = True

            if should_remove:
                os.remove(path)


def save_article(
    raw_md: str,
    processed_md: str,
    title: str,
    source_url: str,
    column: str,
) -> None:
    """保存 raw 和整理后的 Markdown 文件。"""
    article_id = extract_article_id(source_url)
    filename = f"{sanitize_filename(title)}_{article_id}.md"
    cleanup_legacy_article_files(source_url, article_id, filename, column)
    frontmatter = build_frontmatter(title, source_url, column)

    raw_path = os.path.join(RAW_DIR, filename)
    with open(raw_path, "w", encoding="utf-8") as f:
        f.write(raw_md)

    col_dir = os.path.join(MARKDOWN_DIR, column)
    os.makedirs(col_dir, exist_ok=True)
    md_path = os.path.join(col_dir, filename)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(frontmatter + processed_md)


def crawl_one(
    app: FirecrawlApp,
    url: str,
    url_to_column: dict[str, str],
    index: int,
    total: int,
) -> bool:
    """爬取单篇文章（含重试）。"""
    article_id = extract_article_id(url)
    title_hint = urlparse(url).path.split("/")[-1]

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            md_text, metadata = scrape_markdown(app, url)
            if not md_text.strip():
                raise ValueError("返回内容为空")

            title = extract_title(md_text, metadata)
            column = detect_column(url, md_text, metadata, url_to_column)

            # 保存原始 Markdown
            raw_md = md_text
            processed_md, img_count = download_images(md_text, article_id)
            save_article(raw_md, processed_md, title, url, column)

            img_info = f" ({img_count} images)" if img_count else ""
            log(f"[{index}/{total}] 爬取: {title} ... ✓{img_info}")
            return True

        except Exception as e:
            if attempt < MAX_RETRIES:
                log(f"[{index}/{total}] 爬取: {title_hint} ... 重试 {attempt}/{MAX_RETRIES} ({e})")
                time.sleep(2 * attempt)
            else:
                log(f"[{index}/{total}] 爬取: {title_hint} ... ✗ (重试 {MAX_RETRIES} 次后跳过)")
                log_error(url, str(e))
                return False

    return False


def pick_dry_run_url(urls: list[str], explicit_url: str | None) -> str:
    """选择 dry run 目标 URL，优先选「故障013」类代表性文章。"""
    if explicit_url:
        return explicit_url

    # 从 CSDN API 查找标题含「故障013」的文章
    page = 1
    while page <= 5:
        api = (
            "https://blog.csdn.net/community/home-api/v1/get-business-list"
            f"?page={page}&size=20&businessType=blog"
            f"&username=ai20110304&orderby=&noMore=false"
        )
        try:
            resp = requests.get(api, headers=CSDN_HEADERS, timeout=HTTP_TIMEOUT)
            data = resp.json()
            for item in data.get("data", {}).get("list", []):
                title = item.get("title", "")
                art_url = item.get("url") or item.get("articleUrl", "")
                if "故障013" in title and art_url:
                    return art_url
        except Exception:
            break
        if not data.get("data", {}).get("hasMore", False):
            break
        page += 1

    if urls:
        return urls[0]
    raise RuntimeError("未发现任何文章 URL，请检查 Firecrawl 是否运行正常")


def main() -> None:
    parser = argparse.ArgumentParser(description="爬取 CSDN 博客文章")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="爬取单篇验证")
    group.add_argument("--all", action="store_true", help="爬取全部文章")
    parser.add_argument("--url", type=str, help="指定单篇 URL（配合 --dry-run）")
    args = parser.parse_args()

    ensure_dirs()
    app = get_firecrawl_app()

    log("正在构建专栏 URL 映射...")
    url_to_column = fetch_column_article_map()
    log(f"专栏映射: {len(url_to_column)} 条")

    if args.dry_run:
        if args.url:
            target_url = args.url
        else:
            all_urls = discover_all_urls(app)
            target_url = pick_dry_run_url(all_urls, None)
        log(f"\n=== Dry Run: {target_url} ===\n")
        success = crawl_one(app, target_url, url_to_column, 1, 1)
        log(f"\n===== 汇总 =====\n成功: {1 if success else 0} 篇\n失败: {0 if success else 1} 篇")
        if not success:
            log(f"（详见 {CRAWL_ERROR_LOG}）")
        return

    # --all 模式
    urls = discover_all_urls(app, require_full_count=True)
    if not urls:
        log("错误: 未发现任何文章 URL")
        sys.exit(1)

    total = len(urls)
    success_count = 0
    fail_count = 0

    log(f"\n开始批量爬取 {total} 篇文章（间隔 {CRAWL_DELAY}s）...\n")
    for i, url in enumerate(urls, 1):
        if crawl_one(app, url, url_to_column, i, total):
            success_count += 1
        else:
            fail_count += 1
        if i < total:
            time.sleep(CRAWL_DELAY)

    log(f"\n===== 汇总 =====")
    log(f"成功: {success_count} 篇")
    log(f"失败: {fail_count} 篇")
    if fail_count:
        log(f"（详见 {CRAWL_ERROR_LOG}）")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""达梦 PDF 知识库 — 模型下载 / 验证工具。

用法:
  python scripts/download_model.py            # 联网下载模型到 models/
  python scripts/download_model.py --check-only  # 离线验证模型是否就绪
"""

from __future__ import annotations

import os
import sys

# 项目路径常量（与 config.py 保持一致）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "models")
EMBEDDING_MODEL = "BAAI/bge-large-zh-v1.5"


def check_model() -> bool:
    """验证模型文件是否在 models/ 目录中。纯本地操作，不联网。

    Returns:
        True 如果模型存在，否则打印错误信息并返回 False。
    """
    import glob as _glob

    if not os.path.isdir(MODEL_DIR):
        print(f"\n[FAIL] 模型目录不存在: {MODEL_DIR}")
        return False

    entries = list(_glob.glob(os.path.join(MODEL_DIR, "*")))
    if not entries:
        print(f"\n[FAIL] 模型目录为空: {MODEL_DIR}")
        return False

    # 检查是否包含模型配置文件
    found_config = False
    for root, dirs, files in os.walk(MODEL_DIR):
        if "config.json" in files or "adapter_config.json" in files:
            found_config = True
            break
        if root.count(os.sep) - MODEL_DIR.count(os.sep) > 3:
            dirs.clear()

    if not found_config:
        print(f"\n[FAIL] 模型目录存在但缺少 config.json")
        print(f"目录内容: {entries}")
        return False

    # 统计模型文件大小
    total_size = 0
    for root, dirs, files in os.walk(MODEL_DIR):
        for f in files:
            try:
                total_size += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass

    print(f"\n[OK] 模型已就绪: {MODEL_DIR}")
    print(f"    模型: {EMBEDDING_MODEL}")
    print(f"    大小: {total_size / (1024**3):.2f} GB")
    return True


def download_model() -> bool:
    """从 Hugging Face 下载 embedding 模型到 models/。

    必须先联网，否则会失败。下载完成后自动验证模型完整性。

    Returns:
        True 如果下载成功并验证通过。
    """
    # 确保允许网络访问（config.py 默认设置 HF_HUB_OFFLINE=1，
    # 但此脚本作为独立入口运行时不会导入 config.py）
    os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ.pop("TRANSFORMERS_OFFLINE", None)
    os.environ["SENTENCE_TRANSFORMERS_HOME"] = MODEL_DIR

    print(f"正在下载模型: {EMBEDDING_MODEL}")
    print(f"缓存目录: {MODEL_DIR}")
    print("（首次下载约 1.3 GB，请耐心等待...）\n")

    os.makedirs(MODEL_DIR, exist_ok=True)

    try:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(EMBEDDING_MODEL, cache_folder=MODEL_DIR)
        # 立即释放模型以节省内存
        del _model

        print("\n下载完成，正在验证...")
        return check_model()

    except Exception as e:
        print(f"\n[FAIL] 下载失败: {e}")
        print("请检查网络连接后重试。")
        return False


def main() -> None:
    if "--check-only" in sys.argv or "-c" in sys.argv:
        # 离线模式：仅检查模型是否存在
        os.environ["HF_HUB_OFFLINE"] = "1"
        ok = check_model()
    else:
        ok = download_model()

    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

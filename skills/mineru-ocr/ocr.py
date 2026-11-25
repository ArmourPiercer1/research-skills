"""
MinerU OCR — 使用 MinerU 云端 API 对 PDF/图片进行 OCR 识别。

用法:
    python ocr.py <file_path> [--language ch] [--timeout 600] [--no-table] [--no-formula]

Token:
    优先从 MINERU_API_KEY 环境变量读取，其次从工作目录的 .env 文件读取。

输出:
    Markdown 文件保存为 <output_dir>/<basename>/<basename>.md，每份文件独立文件夹。
"""

import argparse
import os
import sys
import time
import zipfile
import io
import json

try:
    import requests
except ImportError:
    print("[MinerU OCR] 错误: 未安装 requests 库。")
    print("  请运行: pip install requests")
    print("  或:   .venv/Scripts/pip.exe install requests")
    sys.exit(1)

BASE_URL = "https://mineru.net/api/v4"


def load_token():
    """加载 API token：进程 env → 依赖根 secrets/.env → 工作目录/技能目录 .env。"""
    token = os.environ.get("MINERU_API_KEY", "")
    if token:
        return token

    # 共享依赖根（推荐）：密钥不在 skill 目录里，重装/重部署不会丢。
    root = (os.environ.get("RS_DEPS_ROOT")
            or os.environ.get("RESEARCH_SKILLS_HOME")
            or "").strip()
    if not root:
        default = os.path.join(os.path.expanduser("~"),
                               "research-skills-dependencies")
        if os.path.isdir(default):
            root = default
    seed_files = []
    if root:
        seed_files.append(os.path.join(root, "secrets", ".env"))
    for seed_dir in [os.getcwd(), os.path.dirname(os.path.abspath(__file__))]:
        seed_files.append(os.path.join(seed_dir, ".env"))

    for env_file in seed_files:
        if os.path.isfile(env_file):
            with open(env_file, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, _, value = line.partition("=")
                        if key.strip() == "MINERU_API_KEY":
                            return value.strip().strip("'").strip('"')
    return ""


RETRY_MAX = 3
RETRY_BACKOFF = 2


def request_with_retry(method, url, **kwargs):
    """带指数退避的 HTTP 请求重试，仅对幂等 GET 和轻量 POST 重试，不上传重试。"""
    last_err = None
    for attempt in range(RETRY_MAX):
        try:
            resp = method(url, timeout=30, **kwargs)
            return resp
        except requests.exceptions.RequestException as e:
            last_err = e
            if attempt < RETRY_MAX - 1:
                wait = RETRY_BACKOFF ** attempt
                print(f"[MinerU OCR] 请求失败 ({e}), {wait}s 后重试 ({attempt + 1}/{RETRY_MAX})...")
                time.sleep(wait)
    raise last_err


def parse_file(token, file_path, language="ch", enable_table=True, is_ocr=True,
               enable_formula=True, page_range=None, timeout=600, interval=3):
    """上传文件到 MinerU v4 API 进行 OCR 解析，轮询并返回 ZIP 内容。"""
    file_name = os.path.basename(file_path)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }

    # 1. 获取签名上传 URL
    data = {
        "files": [
            {"name": file_name, "is_ocr": is_ocr, "data_id": os.path.splitext(file_name)[0]}
        ],
        "model_version": "vlm",
        "language": language,
        "enable_table": enable_table,
        "enable_formula": enable_formula,
    }
    if page_range:
        data["files"][0]["page_ranges"] = page_range

    print(f"[MinerU OCR] 创建任务: {file_name}")
    resp = request_with_retry(requests.post, f"{BASE_URL}/file-urls/batch", headers=headers, json=data)
    result = resp.json()

    if result.get("code") != 0:
        print(f"[MinerU OCR] 获取上传 URL 失败: {result.get('msg')}")
        return None

    batch_id = result["data"]["batch_id"]
    file_urls = result["data"]["file_urls"]
    print(f"[MinerU OCR] batch_id: {batch_id}")

    # 2. 上传文件
    if not file_urls:
        print("[MinerU OCR] 未获取到上传 URL")
        return None

    print("[MinerU OCR] 上传文件中...")
    with open(file_path, "rb") as f:
        put_resp = requests.put(file_urls[0], data=f)
        if put_resp.status_code not in (200, 201):
            print(f"[MinerU OCR] 上传失败, HTTP {put_resp.status_code}")
            return None
    print("[MinerU OCR] 上传完成，等待解析...")

    # 3. 轮询结果
    state_labels = {
        "waiting-file": "等待文件上传",
        "pending": "排队中",
        "running": "解析中",
        "converting": "格式转换中",
    }
    start = time.time()
    while time.time() - start < timeout:
        resp = request_with_retry(
            requests.get,
            f"{BASE_URL}/extract-results/batch/{batch_id}",
            headers=headers,
        )
        result = resp.json()
        extract_results = result.get("data", {}).get("extract_result", [])
        if not extract_results:
            time.sleep(interval)
            continue

        item = extract_results[0]
        state = item.get("state")
        elapsed = int(time.time() - start)

        if state == "done":
            zip_url = item.get("full_zip_url")
            if not zip_url:
                print(f"[MinerU OCR] [{elapsed}s] 完成但未获取到结果 URL")
                return None
            print(f"[MinerU OCR] [{elapsed}s] 解析完成，下载结果...")
            zip_resp = request_with_retry(requests.get, zip_url)
            if zip_resp.status_code == 200:
                return zip_resp.content
            print(f"[MinerU OCR] 下载结果失败, HTTP {zip_resp.status_code}")
            return None

        if state == "failed":
            err_msg = item.get("err_msg", "未知错误")
            print(f"[MinerU OCR] [{elapsed}s] 解析失败: {err_msg}")
            return None

        label = state_labels.get(state, state)
        progress = ""
        if state == "running" and "extract_progress" in item:
            prog = item["extract_progress"]
            progress = f" ({prog.get('extracted_pages', 0)}/{prog.get('total_pages', '?')} 页)"
        print(f"[MinerU OCR] [{elapsed}s] {label}{progress}...")
        time.sleep(interval)

    print(f"[MinerU OCR] 轮询超时 ({timeout}s)，可手动查询 batch_id: {batch_id}")
    return None


def extract_zip(zip_bytes, output_dir):
    """将 ZIP 内容解压到指定目录，返回 full.md 的内容。"""
    os.makedirs(output_dir, exist_ok=True)
    output_dir = os.path.realpath(output_dir)
    md_content = None
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for name in zf.namelist():
            target_path = os.path.realpath(os.path.join(output_dir, name))
            # 防止 ZIP 路径穿越攻击
            if os.path.commonpath([output_dir, target_path]) != output_dir:
                print(f"[MinerU OCR] 警告: 跳过不安全的路径 {name}")
                continue
            if name.endswith("/"):
                os.makedirs(target_path, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                content = zf.read(name)
                with open(target_path, "wb") as f:
                    f.write(content)
                if name.endswith("full.md"):
                    md_content = content.decode("utf-8")
    return md_content


def main():
    parser = argparse.ArgumentParser(
        description="使用 MinerU 云端 API 对文件进行 OCR 识别"
    )
    parser.add_argument("file", help="要 OCR 的文件路径")
    parser.add_argument("--token", default=None, help="MinerU API token (也可通过 MINERU_API_KEY 环境变量或 .env 文件设置)")
    parser.add_argument("--language", default="ch", help="文档语言 (默认: ch)")
    parser.add_argument("--timeout", type=int, default=600, help="超时秒数 (默认: 600)")
    parser.add_argument("--interval", type=int, default=3, help="轮询间隔秒数 (默认: 3)")
    parser.add_argument("--no-table", action="store_true", help="禁用表格识别")
    parser.add_argument("--no-formula", action="store_true", help="禁用公式识别")
    parser.add_argument("--page-range", default=None, help="页面范围 (例: 1-10)")
    parser.add_argument("--output", default=None, help="输出 Markdown 路径；结果解压到同名子文件夹 <parent>/<basename>/ (默认: 源文件目录下 <原名>_ocr/<原名>.md)")

    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"文件不存在: {args.file}")
        sys.exit(1)

    token = args.token or load_token()
    if args.token:
        print("[MinerU OCR] 警告: --token 参数不安全，建议改用 MINERU_API_KEY 环境变量或 .env 文件")
    if not token:
        print("[MinerU OCR] 未找到 API token。请通过以下方式之一提供:")
        print("  1. 环境变量: MINERU_API_KEY=<token>")
        print("  2. .env 文件: MINERU_API_KEY=<token>")
        print("  3. 命令行参数: --token <your_token>")
        sys.exit(1)

    zip_bytes = parse_file(
        token=token,
        file_path=args.file,
        language=args.language,
        enable_table=not args.no_table,
        is_ocr=True,
        enable_formula=not args.no_formula,
        page_range=args.page_range,
        timeout=args.timeout,
        interval=args.interval,
    )

    if zip_bytes is None:
        sys.exit(1)

    # 确定输出目录
    dir_name = os.path.dirname(os.path.abspath(args.file)) or "."
    base_name = os.path.splitext(os.path.basename(args.file))[0]
    if args.output:
        md_name = os.path.basename(args.output)
        base = os.path.splitext(md_name)[0]
        parent_dir = os.path.dirname(os.path.abspath(args.output)) or "."
        output_dir = os.path.join(parent_dir, base)
    else:
        output_dir = os.path.join(dir_name, f"{base_name}_ocr")
        md_name = f"{base_name}.md"

    print(f"[MinerU OCR] 解压结果到: {output_dir}")
    md_content = extract_zip(zip_bytes, output_dir)

    if md_content is None:
        print("[MinerU OCR] ZIP 中未找到 full.md")
        sys.exit(1)

    # 将 full.md 重命名为指定文件名
    full_md_path = os.path.join(output_dir, "full.md")
    target_md_path = os.path.join(output_dir, md_name)
    if os.path.exists(full_md_path) and full_md_path != target_md_path:
        if os.path.exists(target_md_path):
            os.remove(target_md_path)
        os.rename(full_md_path, target_md_path)
        full_md_path = target_md_path

    print(f"[MinerU OCR] 结果已保存到: {output_dir}")
    print(f"[MinerU OCR]   Markdown: {md_name}")
    print(f"[MinerU OCR]   图片目录: {os.path.join(output_dir, 'images')}")
    print()
    print("=" * 60)
    try:
        print(md_content[:2000])
    except UnicodeEncodeError:
        print(md_content[:2000].encode("utf-8", errors="replace").decode("utf-8", errors="replace"))
    if len(md_content) > 2000:
        print(f"\n... (共 {len(md_content)} 字符，已截断显示)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""ocr.py - one entry point, many OCR backends (cloud API or local model).

Default behaviour is unchanged from earlier versions: MinerU cloud API, output
`<stem>_ocr/<stem>.md` plus `images/`. What is new is that the same command can
drive a local model, list what is available, and recommend a backend for this
machine:

    python ocr.py paper.pdf                      # auto: cloud key ? cloud : best local
    python ocr.py paper.pdf --backend mineru-cloud
    python ocr.py paper.pdf --backend paddleocr-vl
    python ocr.py --list                         # what can this skill run here?
    python ocr.py --recommend --task paper       # ranked picks + install commands
    python ocr.py --probe --json                 # raw hardware snapshot
    python ocr.py paper.pdf --backend mineru-local-vlm --dry-run

Contract with the rest of the repo: this script never decides by itself whether
the environment is ready. Run `scripts/preflight.py --json-only` first and route
on its JSON; `--list`/`--recommend` are advisory and read-only.

Backends are declared in scripts/catalog.json. `--backend <id>`:
  * adapter "builtin" -> handled in this file (MinerU cloud API v4);
  * adapter "cli"     -> the vendor CLI is shelled out to and its Markdown is
                         normalised into <output_dir>/<name>.md + images/;
  * adapter "manual"  -> refused with a pointer to the documented recipe
                         (we do not pretend to run vLLM for you).
"""

import argparse
import json
import os
import sys
import time
import zipfile
import io
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import _catalog as cat_lib  # noqa: E402
import _backends  # noqa: E402

BASE_URL = "https://mineru.net/api/v4"


# --------------------------------------------------------------------------- #
# secrets (only the MinerU cloud backend needs one)
# --------------------------------------------------------------------------- #

def load_secret(name):
    """env -> <deps_root>/secrets/.env -> cwd/.env -> skill/.env.

    Never prints or returns anything but the value to the caller; reporting of
    presence is preflight.py's job, not this script's.
    """
    val = os.environ.get(name, "")
    if val:
        return val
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
    for seed_dir in [os.getcwd(), HERE]:
        seed_files.append(os.path.join(seed_dir, ".env"))
    for env_file in seed_files:
        if not os.path.isfile(env_file):
            continue
        with open(env_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                if key.strip() == name:
                    return value.strip().strip("'").strip('"')
    return ""


def load_token():
    return load_secret("MINERU_API_KEY")


# --------------------------------------------------------------------------- #
# MinerU cloud API v4 (builtin adapter)
# --------------------------------------------------------------------------- #

RETRY_MAX = 3
RETRY_BACKOFF = 2


def _requests():
    try:
        import requests
    except ImportError:
        print("[OCR] 错误: 云端后端需要 requests 库（本地方案不需要）。")
        print("  preflight 会给出可用的运行前缀；或 pip install requests")
        sys.exit(1)
    return requests


def request_with_retry(requests_mod, method, url, **kwargs):
    last_err = None
    for attempt in range(RETRY_MAX):
        try:
            return method(url, timeout=30, **kwargs)
        except requests_mod.exceptions.RequestException as e:
            last_err = e
            if attempt < RETRY_MAX - 1:
                wait = RETRY_BACKOFF ** attempt
                print("[OCR] 请求失败 ({}), {}s 后重试 ({}/{})...".format(
                    e, wait, attempt + 1, RETRY_MAX))
                time.sleep(wait)
    raise last_err


def parse_file(token, file_path, language="ch", enable_table=True, is_ocr=True,
               enable_formula=True, page_range=None, timeout=600, interval=3,
               model_version="vlm"):
    """Upload to MinerU v4, poll, return the result ZIP bytes."""
    requests = _requests()
    file_name = os.path.basename(file_path)
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer {}".format(token),
    }

    data = {
        "files": [
            {"name": file_name, "is_ocr": is_ocr, "data_id": os.path.splitext(file_name)[0]}
        ],
        "model_version": model_version,
        "language": language,
        "enable_table": enable_table,
        "enable_formula": enable_formula,
    }
    if page_range:
        data["files"][0]["page_ranges"] = page_range

    print("[OCR] 创建任务: {} (model_version={})".format(file_name, model_version))
    resp = request_with_retry(requests, requests.post,
                              BASE_URL + "/file-urls/batch", headers=headers, json=data)
    result = resp.json()
    if result.get("code") != 0:
        print("[OCR] 获取上传 URL 失败: {}".format(result.get("msg")))
        return None

    batch_id = result["data"]["batch_id"]
    file_urls = result["data"]["file_urls"]
    print("[OCR] batch_id: {}".format(batch_id))
    if not file_urls:
        print("[OCR] 未获取到上传 URL")
        return None

    print("[OCR] 上传文件中...")
    with open(file_path, "rb") as f:
        put_resp = requests.put(file_urls[0], data=f)
    if put_resp.status_code not in (200, 201):
        print("[OCR] 上传失败, HTTP {}".format(put_resp.status_code))
        return None
    print("[OCR] 上传完成，等待解析...")

    state_labels = {
        "waiting-file": "等待文件上传",
        "pending": "排队中",
        "running": "解析中",
        "converting": "格式转换中",
    }
    start = time.time()
    while time.time() - start < timeout:
        resp = request_with_retry(requests, requests.get,
                                  BASE_URL + "/extract-results/batch/" + batch_id,
                                  headers=headers)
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
                print("[OCR] [{}s] 完成但未获取到结果 URL".format(elapsed))
                return None
            print("[OCR] [{}s] 解析完成，下载结果...".format(elapsed))
            zip_resp = request_with_retry(requests, requests.get, zip_url)
            if zip_resp.status_code == 200:
                return zip_resp.content
            print("[OCR] 下载结果失败, HTTP {}".format(zip_resp.status_code))
            return None

        if state == "failed":
            print("[OCR] [{}s] 解析失败: {}".format(elapsed, item.get("err_msg", "未知错误")))
            return None

        progress = ""
        if state == "running" and "extract_progress" in item:
            prog = item["extract_progress"]
            progress = " ({}/{} 页)".format(prog.get("extracted_pages", 0),
                                            prog.get("total_pages", "?"))
        print("[OCR] [{}s] {}{}...".format(
            elapsed, state_labels.get(state, state), progress))
        time.sleep(interval)

    print("[OCR] 轮询超时 ({}s)，可手动查询 batch_id: {}".format(timeout, batch_id))
    return None


def extract_zip(zip_bytes, output_dir):
    """Unzip into output_dir (path-traversal safe). Returns full.md contents."""
    os.makedirs(output_dir, exist_ok=True)
    output_dir = os.path.realpath(output_dir)
    md_content = None
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for name in zf.namelist():
            target_path = os.path.realpath(os.path.join(output_dir, name))
            if os.path.commonpath([output_dir, target_path]) != output_dir:
                print("[OCR] 警告: 跳过不安全的路径 {}".format(name))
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


def run_mineru_cloud(args, provider, output_dir, md_name):
    """Builtin backend. Returns the Markdown path (or raises RuntimeError)."""
    token = args.token or load_token()
    if args.token:
        print("[OCR] 警告: --token 参数不安全，建议改用 MINERU_API_KEY")
    if not token:
        raise RuntimeError(
            "未找到 MINERU_API_KEY。要么按 SETUP.md 配置 key，要么改用本地方案："
            "python ocr.py --recommend --privacy local")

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
        raise RuntimeError("MinerU 云端解析失败（见上面的 API 报错）")

    print("[OCR] 解压结果到: {}".format(output_dir))
    md_content = extract_zip(zip_bytes, output_dir)
    if md_content is None:
        raise RuntimeError("ZIP 中未找到 full.md")

    full_md_path = os.path.join(output_dir, "full.md")
    target_md_path = os.path.join(output_dir, md_name)
    if os.path.exists(full_md_path) and os.path.abspath(full_md_path) != os.path.abspath(target_md_path):
        if os.path.exists(target_md_path):
            os.remove(target_md_path)
        os.rename(full_md_path, target_md_path)
    return target_md_path


# --------------------------------------------------------------------------- #
# backend selection
# --------------------------------------------------------------------------- #

BUILTIN_IDS = ("mineru-cloud",)

#: when several local backends are installed, prefer in this order
LOCAL_PREFERENCE = ("mineru-local-vlm", "paddleocr-vl", "mineru-local-basic",
                    "ppstructurev3", "marker")


def choose_auto(catalog, binaries):
    """auto = cloud when a key exists (historical default), else best local."""
    if load_token() and cat_lib.get(catalog, "mineru-cloud"):
        return "mineru-cloud"
    for pid in LOCAL_PREFERENCE:
        prov = cat_lib.get(catalog, pid)
        if prov and cat_lib.runtime_ready(prov, binaries):
            return pid
    return None


def print_backends(catalog, binaries):
    ready = []
    for p in catalog["providers"]:
        runnable = cat_lib.runtime_ready(p, binaries)
        if p.get("adapter") == "manual":
            state = "仅配方"
        elif runnable:
            state = "可跑"
        else:
            state = "缺: " + ",".join((p.get("requires") or {}).get("binaries") or [])
        ready.append({
            "id": p["id"],
            "kind": "cloud" if p["kind"] == "cloud" else "local",
            "quality": p["quality"],
            "adapter": p["adapter"],
            "state": state,
            "vram_min_gb": (p.get("resource") or {}).get("vram_min_gb", "-"),
            "secrets": ",".join(p.get("secrets") or []) or "-",
        })
    print("== 可用 OCR 后端（catalog as_of {}）==".format(catalog.get("as_of")))
    print(cat_lib.render_table(ready))
    print("\n用 --backend <id> 指定；--recommend 按本机硬件排序；"
          "配方类后端见 references/local-models.md。")


def print_probe(args):
    import probe as probe_lib
    snap = probe_lib.probe(path=args.path)
    if not args.json:
        probe_lib.print_human(snap)
    print(json.dumps(snap, ensure_ascii=False))


def print_recommend(args):
    import recommend as rec_lib
    import probe as probe_lib
    hw = probe_lib.probe(path=args.path)
    result = rec_lib.build(hw, task=args.task, privacy=args.privacy, top=args.top)
    if not args.json:
        rec_lib.print_human(result)
    print(json.dumps(result, ensure_ascii=False))


# --------------------------------------------------------------------------- #
# output layout + manifest
# --------------------------------------------------------------------------- #

def resolve_outputs(file_path, output):
    """<parent>/<stem>/<stem>.md by default; --output sets parent + name."""
    dir_name = os.path.dirname(os.path.abspath(file_path)) or "."
    base_name = os.path.splitext(os.path.basename(file_path))[0]
    if output:
        md_name = os.path.basename(output)
        base = os.path.splitext(md_name)[0]
        parent_dir = os.path.dirname(os.path.abspath(output)) or "."
        return os.path.join(parent_dir, base), md_name
    return os.path.join(dir_name, base_name + "_ocr"), base_name + ".md"


def write_manifest(output_dir, payload):
    path = os.path.join(output_dir, "_ocr.json")
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as exc:
        print("[OCR] 提示: 写入 {} 失败（{}），结果本身不受影响".format(path, exc))


def preview(md_path):
    try:
        with open(md_path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return
    print()
    print("=" * 60)
    print(text[:2000])
    if len(text) > 2000:
        print("\n... (共 {} 字符，已截断显示)".format(len(text)))


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #

def build_parser():
    ap = argparse.ArgumentParser(
        description="OCR a PDF/image with MinerU cloud or a local model")
    ap.add_argument("file", nargs="?", help="要 OCR 的文件路径")
    ap.add_argument("--backend", default="auto",
                    help="auto | mineru-cloud | paddleocr-vl | mineru-local-vlm | ... "
                         "(见 --list；auto = 有云端 key 走云端，否则最佳本地)")
    ap.add_argument("--list", action="store_true", help="列出目录里的后端与本机就绪状态")
    ap.add_argument("--recommend", action="store_true", help="按本机硬件 + 任务类型排序推荐")
    ap.add_argument("--probe", action="store_true", help="只做硬件探测")
    ap.add_argument("--task", help="文档类型（paper/scan/formula/table/multilingual/...）")
    ap.add_argument("--privacy", default="any", choices=["any", "local", "cloud"],
                    help="local = 文档不出本机")

    ap.add_argument("--output", default=None,
                    help="输出 Markdown 路径；结果写入同名子文件夹 <parent>/<basename>/")
    ap.add_argument("--language", default="ch", help="文档语言（云端后端用，默认 ch）")
    ap.add_argument("--timeout", type=int, default=600, help="云端轮询超时秒数")
    ap.add_argument("--interval", type=int, default=3, help="云端轮询间隔秒数")
    ap.add_argument("--run-timeout", type=int, default=3600,
                    help="本地后端单次推理超时秒数（默认 3600）")
    ap.add_argument("--no-table", action="store_true", help="禁用表格识别（云端）")
    ap.add_argument("--no-formula", action="store_true", help="禁用公式识别（云端）")
    ap.add_argument("--page-range", default=None, help="页面范围（云端，例 1-10）")
    ap.add_argument("--token", default=None, help="MinerU token（不推荐：用环境变量/密钥文件）")
    ap.add_argument("--dry-run", action="store_true",
                    help="只打印将要执行的命令，不真正跑（本地后端）")
    ap.add_argument("--json", action="store_true", help="配 --recommend/--probe 时只输出 JSON")
    ap.add_argument("--top", type=int, default=None, help="--recommend 只留前 N 个")
    ap.add_argument("--path", default=None, help="探测磁盘可用空间时看的目录")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)

    try:
        catalog = cat_lib.load()
    except (OSError, ValueError) as exc:
        print("[OCR] 读不到 catalog.json: {}".format(exc))
        return 2
    problems = cat_lib.validate(catalog)
    if problems:
        print("[OCR] catalog.json 自检失败:")
        for p in problems:
            print("  - " + p)
        return 2

    if args.probe:
        print_probe(args)
        return 0
    if args.recommend:
        print_recommend(args)
        return 0

    binaries = cat_lib.discover_binaries()

    if args.list:
        print_backends(catalog, binaries)
        return 0

    if not args.file:
        ap.error("需要文件路径（或改用 --list / --recommend / --probe）")
    if not os.path.exists(args.file):
        print("文件不存在: {}".format(args.file))
        return 1

    backend_id = args.backend
    if backend_id == "auto":
        backend_id = choose_auto(catalog, binaries)
        if not backend_id:
            print("[OCR] auto 找不到可用后端：没有 MINERU_API_KEY，也没装任何本地 OCR 运行时。")
            print("  推荐跑一次：python scripts/recommend.py --task paper")
            return 1
        print("[OCR] auto 选择后端: {}".format(backend_id))

    provider = cat_lib.get(catalog, backend_id)
    if not provider:
        print("[OCR] 未知后端 '{}'。可用：{}".format(
            backend_id, ", ".join(cat_lib.ids(catalog))))
        return 2

    output_dir, md_name = resolve_outputs(args.file, args.output)
    started = datetime.now(timezone.utc)

    try:
        if provider.get("adapter") == "manual":
            print("[OCR] '{}' 本 skill 不代跑（{}）。".format(
                backend_id, provider.get("display_name")))
            print("  安装: " + (" && ".join(provider.get("install") or []) or "见文档"))
            print("  配方: references/local-models.md")
            for line in (provider.get("notes") or "").split("\n"):
                if line.strip():
                    print("  注意: " + line.strip())
            return 3

        if provider.get("adapter") == "builtin":
            md_path = run_mineru_cloud(args, provider, output_dir, md_name)
            result = {"md_path": md_path, "argv": ["mineru-cloud"]}
        else:
            if args.dry_run:
                plan = _backends.run(provider, args.file, output_dir, md_name,
                                     binaries=binaries, dry_run=True)
                print("[OCR] dry-run: " + " ".join(plan["argv"]))
                print("[OCR] 结果将写入: " + plan["md_path"])
                return 0
            result = _backends.run(provider, args.file, output_dir, md_name,
                                   binaries=binaries, timeout=args.run_timeout)
            md_path = result["md_path"]
    except _backends.MissingBinary as exc:
        print("[OCR] 缺可执行文件: {}".format(exc))
        print("  安装:")
        for cmd in provider.get("install") or []:
            print("    " + cmd)
        return 4
    except (_backends.BackendFailed, RuntimeError) as exc:
        print("[OCR] 失败: {}".format(exc))
        return 1

    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    write_manifest(output_dir, {
        "schema_version": 1,
        "backend": backend_id,
        "provider": provider.get("display_name"),
        "vendor": provider.get("vendor"),
        "kind": provider.get("kind"),
        "adapter": provider.get("adapter"),
        "offline": bool(provider.get("offline")),
        "input": os.path.abspath(args.file),
        "markdown": md_name,
        "argv": result.get("argv"),
        "catalog_as_of": catalog.get("as_of"),
        "started_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_s": round(elapsed, 1),
        "license": provider.get("license"),
    })

    print("[OCR] 结果已保存到: {}".format(output_dir))
    print("[OCR]   Markdown: {}".format(md_name))
    print("[OCR]   图片目录: {}".format(os.path.join(output_dir, "images")))
    print("[OCR]   运行记录: _ocr.json")
    preview(md_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

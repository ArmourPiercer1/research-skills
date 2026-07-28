#!/usr/bin/env python3
"""model_tool.py — bundle / verify the SPECTER2 model for offline deployment.

The relevance.py semantic channel needs allenai/specter2_base (~440MB). On an
online machine it downloads to the HF cache; on an air-gapped machine you must
copy the files in. This tool moves the model into the skill's own
`models/specter2_base/` dir so the whole skill folder is self-contained.

Load priority in relevance.py (`get_specter`):
    1. $WOS_SPECTER_PATH
    2. <skill>/models/specter2_base/     <-- this tool populates it
    3. allenai/specter2_base (HF cache / download)

Subcommands
-----------
  export   Copy the model from the HF cache (or --from DIR) into
           <skill>/models/specter2_base/. Run this on the ONLINE machine after
           a successful relevance.py run; then copy the whole skill folder
           (or just the models/ dir) to the offline machine.
  verify   Check that <skill>/models/specter2_base/ (or --path DIR) has all the
           files SentenceTransformer needs. Optionally --load to actually load
           it (needs sentence-transformers).
  where    Print the resolved model dir the skill will use, and the HF cache
           location, without copying anything.

Pure standard library (export/verify/where). --load needs sentence-transformers.

Run:
    uv run --no-project python model_tool.py export
    uv run --no-project python model_tool.py verify
    uv run --no-project --python 3.11 --with sentence-transformers --with numpy \
        python model_tool.py verify --load
"""

import argparse
import os
import shutil
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

_HERE = os.path.dirname(os.path.abspath(__file__))
_SKILL_DIR = os.path.dirname(_HERE)
_BUNDLE_DIR = os.path.join(_SKILL_DIR, "models", "specter2_base")

# Required files (bin OR safetensors is enough for the weights).
_REQUIRED = ("config.json", "tokenizer_config.json", "vocab.txt")
_WEIGHTS = ("pytorch_model.bin", "model.safetensors")
_OPTIONAL = ("special_tokens_map.json", "tokenizer.json")


def _hf_cache_snapshot():
    """Locate the main-snapshot dir of allenai/specter2_base in the HF cache."""
    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        hub = os.path.join(hf_home, "hub")
    else:
        hub = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")
    model_root = os.path.join(hub, "models--allenai--specter2_base")
    ref_main = os.path.join(model_root, "refs", "main")
    snap_dir = os.path.join(model_root, "snapshots")
    if os.path.exists(ref_main):
        with open(ref_main, "r", encoding="utf-8") as fh:
            rev = fh.read().strip()
        cand = os.path.join(snap_dir, rev)
        if _has_weights(cand):
            return cand
    # fall back: any snapshot that has weights
    if os.path.isdir(snap_dir):
        for name in sorted(os.listdir(snap_dir)):
            cand = os.path.join(snap_dir, name)
            if _has_weights(cand):
                return cand
    return None


def _has_weights(d):
    return os.path.isdir(d) and any(
        os.path.exists(os.path.join(d, w)) for w in _WEIGHTS)


def _missing(d):
    miss = [f for f in _REQUIRED if not os.path.exists(os.path.join(d, f))]
    if not any(os.path.exists(os.path.join(d, w)) for w in _WEIGHTS):
        miss.append("(pytorch_model.bin or model.safetensors)")
    return miss


def cmd_where(args):
    print("skill dir        : {}".format(_SKILL_DIR))
    print("bundle target    : {}".format(_BUNDLE_DIR))
    env = os.environ.get("WOS_SPECTER_PATH", "").strip()
    print("WOS_SPECTER_PATH : {}".format(env or "(unset)"))
    snap = _hf_cache_snapshot()
    print("HF cache snapshot: {}".format(snap or "(not found)"))
    # what get_specter would resolve to
    if env and _has_weights(env):
        resolved = env + "  [via WOS_SPECTER_PATH]"
    elif _has_weights(_BUNDLE_DIR):
        resolved = _BUNDLE_DIR + "  [bundled in skill]"
    else:
        resolved = "allenai/specter2_base  [HF cache/download]"
    print("skill will load  : {}".format(resolved))


def cmd_export(args):
    src = args.src or _hf_cache_snapshot()
    if not src:
        sys.exit("error: no source model found. Run relevance.py once on an "
                 "online machine to populate the HF cache, or pass --from DIR.")
    if not _has_weights(src):
        sys.exit("error: source dir {} has no weights (pytorch_model.bin / "
                 "model.safetensors).".format(src))
    dst = args.to or _BUNDLE_DIR
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.isdir(dst):
        if not args.force:
            sys.exit("error: {} exists — use --force to overwrite".format(dst))
        shutil.rmtree(dst)
    print("copying model ...")
    print("  from: {}".format(src))
    print("  to  : {}".format(dst))
    shutil.copytree(src, dst)
    total = 0
    for root, _dirs, files in os.walk(dst):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    miss = _missing(dst)
    print("done: {} files, {:.0f} MB".format(
        sum(len(fs) for _r, _d, fs in os.walk(dst)), total / 1e6))
    if miss:
        print("WARNING: missing required files: {}".format(", ".join(miss)))
    else:
        print("OK: bundle is complete. Copy the whole skill folder (or just "
              "models/) to the offline machine.")


def cmd_verify(args):
    d = args.path or _BUNDLE_DIR
    if not os.path.isdir(d):
        sys.exit("verify: dir does not exist: {}".format(d))
    miss = _missing(d)
    files = sorted(os.listdir(d))
    print("verify: {}".format(d))
    print("  files: {}".format(", ".join(files)))
    if miss:
        sys.exit("FAIL: missing required files: {}".format(", ".join(miss)))
    print("OK: all required files present.")
    if args.load:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            sys.exit("--load needs sentence-transformers (add --with "
                     "sentence-transformers --with numpy).")
        print("loading offline from path ...")
        m = SentenceTransformer(d)
        try:
            dim = m.get_embedding_dimension()
        except Exception:
            dim = m.get_sentence_embedding_dimension()
        e = m.encode(["graph neural networks [SEP] drug interaction",
                      "pasta [SEP] cooking recipe"],
                     convert_to_numpy=True, normalize_embeddings=True)
        cos = float(e[0] @ e[1])
        print("OK: loaded (dim {}); sanity cos(unrelated)={:.3f} "
              "(should be well below 1.0).".format(dim, cos))


def build_parser():
    p = argparse.ArgumentParser(description="Bundle/verify SPECTER2 for offline use.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("export", help="copy model from HF cache into <skill>/models/")
    s.add_argument("--from", dest="src", help="source dir (default: HF cache snapshot)")
    s.add_argument("--to", dest="to", help="target dir (default: <skill>/models/specter2_base)")
    s.add_argument("--force", action="store_true", help="overwrite existing bundle")
    s.set_defaults(func=cmd_export)

    s = sub.add_parser("verify", help="check bundle completeness (and optionally load)")
    s.add_argument("--path", help="dir to verify (default: <skill>/models/specter2_base)")
    s.add_argument("--load", action="store_true", help="actually load it offline")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("where", help="print resolved model dir + HF cache location")
    s.set_defaults(func=cmd_where)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())

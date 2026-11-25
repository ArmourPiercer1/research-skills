#!/usr/bin/env python3
"""model_tool.py — bundle / verify the SPECTER2 model for offline deployment.

The relevance.py semantic channel needs allenai/specter2_base (~440MB). The
shared dependency root (`~/research-skills-dependencies/models/specter2_base`,
or `$RS_DEPS_ROOT/models/specter2_base`) is the default target: it survives
skill/agent redeploys and needs no environment variable.

Load priority in relevance.py (`get_specter`):
    1. $WOS_SPECTER_PATH                      (explicit override)
    2. <deps_root>/models/specter2_base/      <-- `provision` default target
    3. <skill>/models/specter2_base/          (legacy per-skill bundle)
    4. allenai/specter2_base (HF cache)       (last-resort download)

Subcommands
-----------
  provision  Download the weights once into the dependency root (or --to DIR).
             Idempotent: a no-op if already resolvable. This is the
             "deploy once per machine" step; it never downloads at use time.
  export     Copy an existing snapshot (HF cache or --from DIR) into the
             dependency root, for air-gapped machines.
  verify     Check that the target dir has all the files SentenceTransformer
             needs. Optionally --load to actually load it.
  where      Print the resolved model dir, the HF cache location, and whether
             the model is provisioned, without copying.

Pure standard library (export/verify/where). `provision` needs huggingface_hub;
`--load` needs sentence-transformers.

Run:
    uv run --no-project --with huggingface_hub python model_tool.py provision
    uv run --no-project python model_tool.py where
    uv run --no-project --python 3.11 --with sentence-transformers --with numpy \
        python model_tool.py provision --load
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


def _deps_root():
    root = (os.environ.get("RS_DEPS_ROOT")
            or os.environ.get("RESEARCH_SKILLS_HOME")
            or "").strip()
    if not root:
        default = os.path.join(os.path.expanduser("~"),
                               "research-skills-dependencies")
        if os.path.isdir(default):
            root = default
    return root


# The shared dependency root is the preferred home: it survives agent/skill
# redeploys and is already on relevance.py's search path. Fall back to the
# legacy per-skill bundle only when no dependency root is configured.
_ROOT = _deps_root()
_BUNDLE_DIR = (os.path.join(_ROOT, "models", "specter2_base")
               if _ROOT else os.path.join(_SKILL_DIR, "models", "specter2_base"))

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


def _complete(d):
    """True if dir d exists and has every required file plus a weight file."""
    return bool(d) and os.path.isdir(d) and not _missing(d)


def _resolved_model():
    """What get_specter() would load offline: (path, source_label), or
    (None, None) if nothing is provisioned yet (skill would download from HF)."""
    env = os.environ.get("WOS_SPECTER_PATH", "").strip()
    if _complete(env):
        return os.path.abspath(env), "WOS_SPECTER_PATH"
    if _complete(_BUNDLE_DIR):
        return _BUNDLE_DIR, "bundled in skill"
    snap = _hf_cache_snapshot()
    if _complete(snap):
        return snap, "HF cache"
    return None, None


def _load_check(d):
    """Load the model offline from dir d and run a sanity encode."""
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


def cmd_where(args):
    print("skill dir        : {}".format(_SKILL_DIR))
    print("bundle target    : {}".format(_BUNDLE_DIR))
    env = os.environ.get("WOS_SPECTER_PATH", "").strip()
    print("WOS_SPECTER_PATH : {}".format(env or "(unset)"))
    snap = _hf_cache_snapshot()
    print("HF cache snapshot: {}".format(snap or "(not found)"))
    # what get_specter would resolve to, and whether it needs provisioning
    path, src = _resolved_model()
    if path:
        print("skill will load  : {}  [{}]".format(path, src))
        print("status           : provisioned OK (no download at use time)")
    else:
        print("skill will load  : allenai/specter2_base  [HF cache/download]")
        print("status           : NOT provisioned — run "
              "`model_tool.py provision` once on this machine")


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
        _load_check(d)


def cmd_provision(args):
    """Ensure the model exists for THIS machine (idempotent 'deploy once')."""
    if not args.force:
        path, src = _resolved_model()
        if path:
            print("already provisioned: {}  [{}]".format(path, src))
            if args.load:
                _load_check(path)
            return 0
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        sys.exit("provision needs huggingface_hub. Run with `uv run --no-project "
                 "--with huggingface_hub python model_tool.py provision`.")
    repo = "allenai/specter2_base"
    # Default target is the shared dependency root (auto-detected by
    # relevance.py), so no WOS_SPECTER_PATH is needed afterwards.
    target = os.path.abspath(args.to or _BUNDLE_DIR)
    os.makedirs(target, exist_ok=True)
    # Prefer pytorch_model.bin (present on the model's main revision) and skip the
    # duplicate ~440MB safetensors weight; self-heal below if main is safetensors-only.
    ignore = ["*.safetensors"]
    print("downloading {} -> {} ...".format(repo, target))
    snapshot_download(repo_id=repo, local_dir=target, ignore_patterns=ignore)
    if not _complete(target):
        snapshot_download(repo_id=repo, local_dir=target)  # self-heal
    d = target
    miss = _missing(d) if d else ["(snapshot not found after download)"]
    if miss:
        sys.exit("FAIL: provision incomplete, missing: {}".format(", ".join(miss)))
    print("OK: provisioned at {}".format(d))
    if args.to:
        print("   note: WOS_SPECTER_PATH={} is honored as an explicit "
              "override.".format(d))
    if args.load:
        _load_check(d)
    return 0


def build_parser():
    p = argparse.ArgumentParser(
        description="Provision/bundle/verify SPECTER2 for the relevance channel.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("provision",
                       help="ensure the model exists for this machine "
                            "(download once if missing; idempotent)")
    s.add_argument("--to", help="download into this dir instead of the HF cache "
                                "(then set WOS_SPECTER_PATH to it)")
    s.add_argument("--load", action="store_true",
                   help="also load it once to self-check (needs sentence-transformers)")
    s.add_argument("--force", action="store_true",
                   help="re-download even if already provisioned")
    s.set_defaults(func=cmd_provision)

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

#!/usr/bin/env python3
"""probe.py - read-only hardware snapshot for choosing an OCR backend.

Answers the only question that matters before picking a local model: how much
VRAM / RAM / free disk does this machine actually have? Deterministic, offline,
no imports beyond the stdlib, and it never installs, downloads, or writes.

    python probe.py                     # human table
    python probe.py --json              # one strict-JSON line
    python probe.py --json --path /data # measure free space where the corpus lives

Exit code is 0 whenever the probe completes, even if no GPU is found (that is a
fact, not an error). Exit 2 means the probe itself broke.

Apple Silicon reports `unified_memory: true` and a shared VRAM figure - on those
machines "VRAM" and "RAM" are the same pool, so do not add them up.
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone

GIB = 1024 ** 3
SCHEMA_VERSION = 1


def _run(cmd, timeout=5):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ""
    if out.returncode != 0:
        return ""
    return out.stdout or ""


def _cpu_model():
    system = platform.system()
    try:
        if system == "Linux":
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if line.lower().startswith("model name"):
                        return line.split(":", 1)[1].strip()
        elif system == "Darwin":
            return _run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip()
        elif system == "Windows":
            out = _run(["wmic", "cpu", "get", "name"])
            lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
            if len(lines) > 1:
                return lines[1]
    except Exception:
        pass
    return platform.processor() or "unknown"


def _physical_cores():
    try:
        if platform.system() == "Linux":
            pairs = set()
            phys = core = None
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    low = line.lower()
                    if low.startswith("physical id"):
                        phys = line.split(":", 1)[1].strip()
                    elif low.startswith("core id"):
                        core = line.split(":", 1)[1].strip()
                    elif not line.strip():
                        if phys is not None and core is not None:
                            pairs.add((phys, core))
                        phys = core = None
            if pairs:
                return len(pairs)
        elif platform.system() == "Darwin":
            v = _run(["sysctl", "-n", "hw.physicalcpu"]).strip()
            if v.isdigit():
                return int(v)
    except Exception:
        pass
    return None


def _total_ram_bytes():
    try:
        if platform.system() == "Windows":
            import ctypes

            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return {"total": int(stat.ullTotalPhys), "available": int(stat.ullAvailPhys)}
        elif platform.system() == "Darwin":
            out = _run(["sysctl", "-n", "hw.memsize"]).strip()
            if out.isdigit():
                return {"total": int(out), "available": None}
        else:
            page = os.sysconf("SC_PAGE_SIZE")
            total = page * os.sysconf("SC_PHYS_PAGES")
            available = None
            try:
                with open("/proc/meminfo", "r", encoding="utf-8") as fh:
                    for line in fh:
                        if line.startswith("MemAvailable:"):
                            available = int(line.split()[1]) * 1024
                            break
            except OSError:
                pass
            return {"total": int(total), "available": available}
    except Exception:
        pass
    return {"total": None, "available": None}


def _nvidia_gpus():
    out = _run(["nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits"])
    gpus = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3 or not parts[0]:
            continue
        try:
            vram = float(parts[1]) / 1024.0
        except ValueError:
            vram = 0.0
        gpus.append({
            "vendor": "nvidia",
            "name": parts[0],
            "vram_gb": round(vram, 1),
            "driver": parts[2],
            "unified_memory": False,
            "backend": "cuda",
        })
    return gpus


def _rocm_gpus():
    out = _run(["rocm-smi", "--showmeminfo", "vram", "--json"])
    gpus = []
    if not out.strip():
        return gpus
    try:
        data = json.loads(out)
    except ValueError:
        return gpus
    for key, val in (data or {}).items():
        if not isinstance(val, dict):
            continue
        total = val.get("VRAM Total Memory (B)") or val.get("vram_total")
        try:
            vram = float(total) / GIB
        except (TypeError, ValueError):
            vram = 0.0
        gpus.append({
            "vendor": "amd",
            "name": val.get("Card series") or val.get("Card SKU") or str(key),
            "vram_gb": round(vram, 1),
            "driver": val.get("Driver version", ""),
            "unified_memory": False,
            "backend": "rocm",
        })
    return gpus


def _apple_gpu(ram_bytes):
    if platform.system() != "Darwin" or platform.machine() not in ("arm64", "aarch64"):
        return []
    chip = _run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip() or "Apple Silicon"
    vram = round(ram_bytes / GIB, 1) if ram_bytes else 0.0
    return [{
        "vendor": "apple",
        "name": chip,
        "vram_gb": vram,
        "driver": "",
        "unified_memory": True,
        "backend": "mps",
    }]


def _intel_gpus():
    """Best-effort Windows/Linux iGPU detection; accuracy is not critical."""
    out = _run(["lspci"], timeout=4)
    gpus = []
    for line in out.splitlines():
        low = line.lower()
        if "vga" in low or "display" in low or "3d controller" in low:
            if "intel" in low:
                vendor = "intel"
            elif "amd" in low or "ati" in low:
                vendor = "amd"
            else:
                continue
            name = line.split(":", 2)[-1].strip()
            gpus.append({"vendor": vendor, "name": name, "vram_gb": 0.0,
                         "driver": "", "unified_memory": True,
                         "backend": "vulkan" if vendor == "intel" else "unknown"})
    return gpus


def probe(path=None, include_integrated=True):
    ram = _total_ram_bytes()
    ram_bytes = ram["total"]
    gpus = _nvidia_gpus() + _rocm_gpus() + _apple_gpu(ram_bytes)
    warnings = []
    if include_integrated and not gpus:
        gpus = _intel_gpus()
        if gpus:
            warnings.append("只探测到集成显卡且未取到显存：集成显卡的可用显存由系统动态分配，"
                            "建议按 CPU 方案估算。")
    if not gpus:
        warnings.append("未探测到 NVIDIA/AMD/Apple 显卡；本地 VLM 方案不可用，"
                        "只能用 CPU 档或云端 API。")

    target = os.path.abspath(path or os.getcwd())
    disk = {"path": target, "free_gb": 0.0, "total_gb": 0.0}
    try:
        usage = shutil.disk_usage(target)
        disk = {"path": target,
                "free_gb": round(usage.free / GIB, 1),
                "total_gb": round(usage.total / GIB, 1)}
    except OSError as exc:
        warnings.append("磁盘探测失败（{}）：{}".format(target, exc))

    cores = os.cpu_count() or 0
    phys = _physical_cores()

    return {
        "schema_version": SCHEMA_VERSION,
        "probed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "os": platform.system(),
        "os_release": platform.release(),
        "arch": platform.machine(),
        "cpu": {
            "model": _cpu_model(),
            "cores_logical": cores,
            "cores_physical": phys or cores,
        },
        "ram_gb": round(ram_bytes / GIB, 1) if ram_bytes else 0.0,
        "ram_available_gb": round(ram["available"] / GIB, 1) if ram["available"] else None,
        "gpus": gpus,
        "disk": disk,
        "python": {
            "version": platform.python_version(),
            "executable": sys.executable,
        },
        "warnings": warnings,
    }


def print_human(snap):
    print("== 硬件探测 (probe.py) ==")
    print("系统   : {} {} ({})".format(snap["os"], snap["os_release"], snap["arch"]))
    cpu = snap["cpu"]
    print("CPU    : {}  ({} 逻辑核 / {} 物理核)".format(
        cpu["model"], cpu["cores_logical"], cpu["cores_physical"]))
    print("内存   : {} GB{}".format(
        snap["ram_gb"],
        "（当前可用 {} GB）".format(snap["ram_available_gb"])
        if snap.get("ram_available_gb") else ""))
    if snap["gpus"]:
        for g in snap["gpus"]:
            print("显卡   : {}  {} GB{}  驱动 {}  后端 {}".format(
                g["name"], g["vram_gb"],
                "（统一内存，与内存共用）" if g.get("unified_memory") else "",
                g.get("driver") or "-", g.get("backend") or "-"))
    else:
        print("显卡   : 未探测到")
    print("磁盘   : {} 可用 {} GB / 共 {} GB".format(
        snap["disk"]["path"], snap["disk"]["free_gb"], snap["disk"]["total_gb"]))
    print("Python : {} ({})".format(snap["python"]["version"], snap["python"]["executable"]))
    for w in snap.get("warnings") or []:
        print("注意   : " + w)


def main(argv=None):
    ap = argparse.ArgumentParser(description="read-only hardware probe for OCR backend selection")
    ap.add_argument("--json", action="store_true", help="emit only one strict-JSON line")
    ap.add_argument("--path", default=None,
                    help="measure free disk space at this path (default: cwd)")
    ap.add_argument("--no-integrated", action="store_true",
                    help="do not fall back to integrated-GPU detection")
    args = ap.parse_args(argv)
    try:
        snap = probe(path=args.path, include_integrated=not args.no_integrated)
    except Exception as exc:  # pragma: no cover - defensive
        print(json.dumps({"schema_version": SCHEMA_VERSION, "error":
                          "{}: {}".format(type(exc).__name__, exc)}, ensure_ascii=False))
        return 2
    if not args.json:
        print_human(snap)
    print(json.dumps(snap, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

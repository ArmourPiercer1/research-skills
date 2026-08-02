#!/usr/bin/env python3
"""DEPRECATED shim -> scripts/preflight.py.

check_env.py was renamed/upgraded to scripts/preflight.py (the unified, read-only
capability preflight). This shim keeps old invocations working during the
compatibility window; it forwards all args to preflight.main(). Prefer:

    uv run --no-project python "${HOME}/.claude/skills/mineru-ocr/scripts/preflight.py" --json-only

Note: preflight defaults to exit 0 (availability is in the JSON); use --strict to
gate on availability. See SKILL.md "Mandatory preflight contract".
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
from preflight import main  # noqa: E402

if __name__ == "__main__":
    sys.stderr.write("[check_env.py] deprecated -> use scripts/preflight.py\n")
    sys.exit(main())

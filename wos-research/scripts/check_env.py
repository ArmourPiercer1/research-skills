#!/usr/bin/env python3
"""DEPRECATED shim -> scripts/preflight.py.

check_env.py was renamed/upgraded to preflight.py (the unified, read-only
capability preflight). This shim keeps old invocations working during the
compatibility window; it forwards all args to preflight.main(). Prefer:

    uv run --no-project python "${HOME}/.claude/skills/wos-research/scripts/preflight.py" --json-only

Note: preflight defaults to exit 0 (availability is in the JSON); use --strict to
gate on availability. See SKILL.md "Mandatory preflight contract".
"""
import sys

from preflight import main

if __name__ == "__main__":
    sys.stderr.write("[check_env.py] deprecated -> use scripts/preflight.py\n")
    sys.exit(main())

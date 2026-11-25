@AGENTS.md

# Claude Code note

This repository's canonical skills live in `skills/` (not `.claude/skills/`).
To make them project skills in this workspace:

```bash
python scripts/rs.py install --agents claude --scope project --mode link
```

`${CLAUDE_SKILL_DIR}` is still supported by the docs as an alias for the active
skill directory; `${SKILLS_ROOT}` is its parent (all sibling skills). Prefer
`rs run <skill> <script>` for cross-skill calls.

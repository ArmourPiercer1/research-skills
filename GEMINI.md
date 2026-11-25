@AGENTS.md

# Gemini CLI note

Canonical skills live in `skills/` (not `.gemini/skills/`). To project them into
this workspace:

```bash
python scripts/rs.py install --agents gemini --scope project --mode link
```

Gemini CLI also discovers the vendor-neutral `.agents/skills/` tree, so
`--agents agents` (or `--agents all`) works too.

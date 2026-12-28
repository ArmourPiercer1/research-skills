# AGENTS.md — working with research-skills

This repository ships portable [Agent Skills](https://agentskills.io/specification)
for academic literature workflows. Every client (Claude Code, Codex, Cursor,
Gemini CLI, VS Code/Copilot, DeepSeek Harness, …) reads the same `SKILL.md`
files; only the discovery directory differs.

**No download capability.** The repository deliberately ships no paper
downloader, mirror, proxy, or paywall workaround. Users bring their own
acquisition method and drop PDFs/Markdown into the working directory; the
skills only consume local files. Do not add a fetcher back, and do not describe
one as included.

## Fast start

```bash
python scripts/rs.py deps init                    # create ~/research-skills-dependencies
python scripts/rs.py deps install --all           # per-skill venvs from deps.json
python scripts/rs.py deps model                   # SPECTER2 (~441 MB, once per machine)
python scripts/rs.py install --agents all --scope user
python scripts/rs.py doctor
```

`rs install --agents all` covers `.agents/skills` plus Claude/Cursor/Copilot/
Gemini/DSH. Use `--agents agents,claude` for a narrower install, `--scope project`
for the current workspace, and `--mode link|copy` to choose projection style.
DeepSeek Harness reads `.dsh/skills` before `.agents/skills` at both scopes, so
`--agents dsh` alone is enough for it.

## Layout rules

- **Canonical source**: `skills/<name>/` — every skill is authored here.
- **Skill name = basename of the directory containing `SKILL.md`.** Never rename
  the folder without updating references; never change the `name` frontmatter to
  something that disagrees with it.
- `.agents/`, `.claude/`, `.cursor/`, `.gemini/`, `.dsh/`, `.github/skills/` are
  **install projections**. Edit `skills/` only; regenerate projections with
  `rs install --force`.
- Frontmatter should stick to the portable fields: `name`, `description`
  (required), plus optional `license`, `compatibility`, `metadata`.
  Client-specific keys are tolerated but must not carry required behaviour.

## Running scripts

Prefer the shared runner — it selects the skill's venv and injects the
dependency-root environment:

```bash
rs run <skill> <script.py> [args...]
# e.g.
rs run mineru-ocr scripts/preflight.py --json-only
rs run wos-research scripts/preflight.py --json-only
rs run lit-review scripts/litpool.py init --pool "<wd>/pool.json"
```

Inside skill documentation, `${SKILL_DIR}` means "the directory of the
`SKILL.md` you are reading" and `${SKILLS_ROOT}` its parent (the install root
containing all sibling skills). Claude Code exposes the former as
`${CLAUDE_SKILL_DIR}`; other clients should substitute the concrete path or use
`rs run`. Cross-skill calls must **not** hardcode `~/.claude/skills`.

## Dependencies and secrets

- One machine-local root: `~/research-skills-dependencies` (override with
  `RS_DEPS_ROOT` or `research-skills.toml`). Layout: `venvs/`, `models/`,
  `cache/`, `secrets/.env`, `state/`, `bin/rs`.
- Each skill declares its needs in `deps.json` (Python version/packages, models,
  required/optional secrets, external apps, MCP). Install and diagnostics read
  that manifest; do not improvise `pip install` into arbitrary locations.
- Secrets resolve as: process env → `<deps_root>/secrets/.env` → legacy
  `<skill>/.env` → Windows registry. Never print a secret, never commit one,
  never pass one on a command line.

## Mandatory preflight

Before any external capability (WoS search, MinerU OCR) run the skill's
deterministic, read-only `scripts/preflight.py` and consume its JSON. It is the
single legitimate environment/secret/dependency probe; do not read `.env`,
enumerate interpreters, or import-test packages instead. If a capability is
missing, follow the documented fallback and record it in the run manifest.

## Which skill?

See the routing table in [README.md](README.md#该用哪个-skill) and the per-skill
`description` fields. High-level: `lit-review` orchestrates end-to-end;
`wos-research` does relevance-driven WoS search; `mineru-ocr` turns a local PDF
into Markdown; `evidence-extraction` turns that full text into a calibrated
evidence ledger; `literature-ingest` writes Zotero + Obsidian; the
`literature-synthesis` → `review-writer` → `review-auditor` /
`readability-auditor` chain produces an audited review.

## Before committing

```bash
python3 scripts/lint-preflight-contract.py
python3 -m unittest discover -s tests -v
```

Keep `skills/shared/` in sync with per-skill schema copies when changing the
preflight contract. Do not commit real `.env`, downloaded PDFs, model weights,
or install projections.

## License

MITNC-1.0 (MIT + NO CLAUDE): MIT rights for everyone except Anthropic, PBC and
its affiliates. Every `SKILL.md` carries `license: MITNC-1.0`; the full text is
in [LICENSE](LICENSE). Do not relicense the repository to plain MIT without the
copyright holder's written consent.

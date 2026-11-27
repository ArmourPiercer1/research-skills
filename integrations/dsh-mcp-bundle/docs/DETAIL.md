# Research paper MCP servers

Connects two local MCP servers from the `research-skills` repository so their
tools are callable as native tools:

| Server name | Tools | Source | Purpose |
|---|---|---|---|
| `paper_fetch` | 10 | `paper-fetch-skill` 5.3.2 | DOI / URL / title → structured metadata + clean Markdown full text |
| `scansci_pdf` | 45 | `scansci-pdf` 1.9.0 | Search across 13+ sources, batch download, WebVPN/CARSI institutional access, BibTeX/RIS export |

Tool names follow `mcp__<serverName>__<tool>`, for example
`mcp__paper_fetch__resolve_paper` or `mcp__scansci_pdf__scansci_pdf_smart_download`.

## What this bundle does

It is configuration only — it ships no code. The patch inserts
`@deepseek-ai/dsh-mcp-client` twice, each row pointing at a console script
inside a dedicated virtualenv under `~/research-skills-dependencies/venvs/`.

Two separate virtualenvs are required, not one: `paper-fetch` needs `mcp>=2,<3`
while `scansci-pdf` imports `mcp.server.fastmcp`, which MCP SDK 2.x removed.
Installing both into one environment silently breaks `scansci-pdf`.

## Configuration

- `paper_fetch` reads configuration from
  `/home/user/research-skills-dependencies/secrets/.env`, the same file the
  research skills use. Recognized keys include `CROSSREF_MAILTO`,
  `ELSEVIER_API_KEY`, and `WILEY_TDM_CLIENT_TOKEN`; unrelated keys in that file
  are ignored. Nothing is required for basic open-access fetching.
- `scansci_pdf` keeps its own config store. Set keys through its tools, for
  example `scansci_pdf_config_set` or `scansci_pdf_elsevier_setup`.

## Limits

- Both rows use `failOnStartupError: true`, so a broken venv fails bundle
  activation instead of silently hiding tools. Repair the venv or set the flag
  to `false`.
- `paper-fetch` is installed with its `full` extra (PDF + browser libraries)
  and the `camoufox` browser binary. Publisher browser preflight passes for
  Wiley and Science; paywalled articles still need institutional login.
- `scansci-pdf` is installed with the `vpnsci`, `fast` and `patchright` extras
  plus a Chromium build, so the stealth login/browser path is available.
- Both servers run with `LD_LIBRARY_PATH` pointing at a locally extracted
  `libasound2t64` / `libnspr4` / `libnss3`; see the bundle README.
- Institutional access (WebVPN/CARSI) needs an account and a one-time login; it
  is not configured by this bundle.

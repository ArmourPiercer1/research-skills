# dsh-mcp-bundle

DSH **config-only bundle** that registers the two vendored MCP servers as stdio
plugins in DeepSeek Harness:

| serverName | tools surface as | command |
|------------|------------------|---------|
| `paper_fetch` | `mcp__paper_fetch__*` (10 tools) | `…/venvs/paper-fetch-mcp/bin/paper-fetch-mcp` |
| `scansci_pdf` | `mcp__scansci_pdf__*` (45 tools) | `…/venvs/scansci-mcp/bin/scansci-pdf run` |

There is no JavaScript here: `package.json` declares `dsh.bundle.patch`, and
`cordis.patch.yml` inserts two `@deepseek-ai/dsh-mcp-client` rows. `locale/` and
`icon.svg` only feed the Plugins page.

## Install / update

```text
plugin_manager(action: "install_bundle", target: "<abs path to this directory>")
```

If the package name is already installed from a different path, `remove_bundle`
first. The profile records a `link:` dependency, so editing
`cordis.patch.yml` here followed by `install_bundle` (or a profile reload) is
enough — no rebuild.

## Machine-local paths

`cordis.patch.yml` hardcodes the dependency root
(`~/research-skills-dependencies`) and both venv entry points. On another
machine, edit those three paths, then reinstall the bundle.

Secrets: the stdio child environment is scrubbed, so `paper-fetch` gets its
`.env` through an explicit `PAPER_FETCH_ENV_FILE`. `scansci-pdf` keeps its own
config store (`scansci_pdf_config_set`).

## Browser runtime

Publisher HTML paths (`paper-fetch` browser providers) and `scansci-pdf`'s
stealth login need a real browser plus a few system libraries this image lacks:

```bash
~/research-skills-dependencies/venvs/paper-fetch-mcp/bin/camoufox fetch
~/research-skills-dependencies/venvs/scansci-mcp/bin/python -m patchright install chromium

# non-root fix for libasound2 / libnspr4 / libnss3
cd /tmp && mkdir -p debs && cd debs
apt-get download libasound2t64 libnspr4 libnss3
for d in *.deb; do dpkg-deb -x "$d" ~/research-skills-dependencies/lib/; done
```

Both rows then need `LD_LIBRARY_PATH=~/research-skills-dependencies/lib/usr/lib/x86_64-linux-gnu`
(already in `cordis.patch.yml`). Without it camoufox fails with
`XPCOMGlueLoad error … libasound.so.2` and chromium with `libnspr4.so`. The dbus
warnings chromium prints on launch are harmless.

## Recreating the virtualenvs

```bash
export UV_CACHE_DIR=$HOME/research-skills-dependencies/cache/uv
V=$HOME/research-skills-dependencies/venvs
REPO=<path to the research-skills checkout>

uv venv --python 3.11 "$V/paper-fetch-mcp"
uv pip install --python "$V/paper-fetch-mcp/bin/python" "$REPO/paper-fetch-skill[full]"

uv venv --python 3.11 "$V/scansci-mcp"
uv pip install --python "$V/scansci-mcp/bin/python" "$REPO/scansci-pdf[vpnsci,fast]" "mcp[cli]<2"
```

The `mcp[cli]<2` pin is mandatory for `scansci-pdf` 1.9.0: it imports
`mcp.server.fastmcp`, removed in MCP SDK 2.x, while `paper-fetch` requires
`mcp>=2`. That conflict is why the two servers live in separate venvs.

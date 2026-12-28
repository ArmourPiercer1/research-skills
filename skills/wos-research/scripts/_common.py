"""Shared helpers for wos-research scripts: env resolution, HTTP retry, masking.

- load_env / hydrate_env_from_registry: process env -> skill .env -> Windows
  registry (HKCU/HKLM Environment). The registry fallback matters because a
  Claude/VS Code session launched *before* WOS_API_KEY was set won't see it
  in os.environ. (Pattern vendored from literature-ingest/import_pdf.py.)
- request_with_retry: exponential backoff on 429/5xx/network errors; auto
  disables SSL verify when an HTTP(S)_PROXY env var is set. (Adapted from
  scansci-pdf/http_utils.py, adapted before that project was
  dropped from this repository.)
- mask_key: redact the API key from any error/log output.
"""

import os
import re
import sys
import time
from pathlib import Path

try:  # keep non-ASCII output alive on a legacy Windows console
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

_SKILL_DIR = Path(__file__).resolve().parent


def _read_registry_env(name):
    """Best-effort read of a Windows user/machine env var from the registry."""
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    for root, subkey in (
        (winreg.HKEY_CURRENT_USER, "Environment"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ):
        try:
            with winreg.OpenKey(root, subkey) as key:
                value, regtype = winreg.QueryValueEx(key, name)
        except OSError:
            continue
        if value:
            if regtype == winreg.REG_EXPAND_SZ:
                value = os.path.expandvars(value)
            return value
    return None


def _load_dotenv(path):
    """Minimal .env parser (no python-dotenv dep). Returns dict."""
    out = {}
    if not path or not os.path.exists(path):
        return out
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k:
                out[k] = v
    return out


def deps_env_path():
    """The machine-wide secrets file under the shared dependency root, if any.

    ``RS_DEPS_ROOT`` (or the legacy ``RESEARCH_SKILLS_HOME``) wins; otherwise the
    recommended default ``~/research-skills-dependencies`` is used only when it
    actually exists. Keeping secrets here means they survive skill redeploys and
    never live inside a skill folder.
    """
    root = (os.environ.get("RS_DEPS_ROOT")
            or os.environ.get("RESEARCH_SKILLS_HOME")
            or "").strip()
    if not root:
        candidate = os.path.join(os.path.expanduser("~"),
                                 "research-skills-dependencies")
        if not os.path.isdir(candidate):
            return None
        root = candidate
    return os.path.join(root, "secrets", ".env")


def hydrate_env(names, dotenv_path=None):
    """Resolve env vars: process env -> deps secrets/.env -> skill .env -> registry.

    In-place on os.environ. Returns the list of names hydrated from a non-process
    source (for logging — never the values)."""
    if dotenv_path is None:
        dotenv_path = _SKILL_DIR.parent / ".env"
    dotenv = {}
    # <deps>/secrets/.env takes precedence over a legacy per-skill .env.
    for path in (deps_env_path(), dotenv_path):
        if not path:
            continue
        for key, value in _load_dotenv(path).items():
            dotenv.setdefault(key, value)
    hydrated = []
    for name in names:
        if os.environ.get(name):
            continue
        if dotenv.get(name):
            os.environ[name] = dotenv[name]
            hydrated.append(name + "(.env)")
            continue
        value = _read_registry_env(name)
        if value:
            os.environ[name] = value
            hydrated.append(name + "(registry)")
    return hydrated


def get_secret(name, *, required=True):
    """Return a secret env var, hydrating first. Never logs the value."""
    hydrate_env((name,))
    val = os.environ.get(name, "").strip()
    if required and not val:
        sys.exit(
            "error: env var {} is not set. Resolve order: process env -> "
            "<skill>/.env -> Windows registry. Get a WoS Starter key at "
            "https://developer.clarivate.com/apis/wos-starter".format(name)
        )
    return val


def mask_key(key):
    if not key:
        return "<empty>"
    if len(key) <= 8:
        return "***"
    return key[:4] + "…" + key[-4:]


# --- HTTP retry (adapted from scansci-pdf's http_utils.py) ----------------- #

try:
    import urllib3
except Exception:
    urllib3 = None

if os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY") or \
   os.environ.get("http_proxy") or os.environ.get("https_proxy"):
    _SSL_VERIFY = False
    if urllib3:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
else:
    _SSL_VERIFY = True


def request_with_retry(method, url, *, max_retries=3, retry_backoff=2.0, **kwargs):
    """HTTP request with exponential backoff on 429/5xx/network errors."""
    import requests
    kwargs.setdefault("timeout", 30)
    kwargs.setdefault("verify", _SSL_VERIFY)

    for attempt in range(max_retries + 1):
        try:
            resp = requests.request(method, url, **kwargs)
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < max_retries:
                    wait = retry_backoff ** attempt
                    sys.stderr.write(
                        "[warn] HTTP {} for {}, retrying in {:.1}s ({}/{})\n".format(
                            resp.status_code, _url_for_log(url), wait,
                            attempt + 1, max_retries))
                    time.sleep(wait)
                    continue
            return resp
        except Exception as e:
            if attempt < max_retries:
                wait = retry_backoff ** attempt
                sys.stderr.write(
                    "[warn] request error for {}: {}, retrying in {:.1}s ({}/{})\n".format(
                        _url_for_log(url), _safe_err(e), wait, attempt + 1, max_retries))
                time.sleep(wait)
            else:
                raise
    import requests
    return requests.request(method, url, **kwargs)


def _url_for_log(url):
    """Strip the query string (which may carry the api key as a param) for logs."""
    return re.sub(r"\?.*$", "?...", url)


def _safe_err(e):
    """Stringify an exception WITHOUT dumping response bodies (may echo the key)."""
    s = type(e).__name__ + ": " + str(e)
    # requests exceptions sometimes carry the URL; that's fine, but never .response.text
    return s[:300]

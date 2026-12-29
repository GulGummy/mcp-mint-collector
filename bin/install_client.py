#!/usr/bin/env python3
"""Install a per-project MCP client from the reviewed Muse template.

Usage:
  install_client.py --provider myproject --endpoint https://<host>/mcp
  install_client.py --provider myproject --allow mint_status,start_puzzle

Creates ~/workspace/custom-connectors/custom.<provider>/bin/client.py with
PROVIDER/ENDPOINT filled in. ALLOWED_TOOLS starts empty: run list-tools,
read every schema, then --allow only the exact tools the task needs.
Never writes a credential; the token lives in the registered connection
custom.<provider> and reaches requests via dynamic_credentials surrogate.
"""
import argparse
import py_compile
import re
import sys
from pathlib import Path

TEMPLATE = Path("/opt/muse/skills/custom-connector-setup/templates/mcp_client.py")
ROOT = Path.home() / "workspace" / "custom-connectors"


def client_path(provider):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", provider):
        raise SystemExit(f"error: bad provider slug {provider!r}")
    return ROOT / f"custom.{provider}" / "bin" / "client.py"


def install(provider, endpoint, force):
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::443)?(?:/[^\s?#]*)?", endpoint):
        raise SystemExit(f"error: endpoint must be a clean https URL: {endpoint}")
    dest = client_path(provider)
    if dest.exists() and not force:
        raise SystemExit(f"error: {dest} exists; pass --force to replace (allowlist resets)")
    src = TEMPLATE.read_text()
    src = src.replace('PROVIDER = ""', f'PROVIDER = "custom.{provider}"', 1)
    src = src.replace('ENDPOINT = ""', f'ENDPOINT = "{endpoint}"', 1)
    if f'custom.{provider}' not in src or endpoint not in src:
        raise SystemExit("error: template placeholders not found; template changed")
    # Declare ourselves: some mint hosts (Cloudflare) 403 the
    # default Python-urllib signature. Honest UA, no spoofing.
    src = src.replace(
        '"Accept": "application/json, text/event-stream",',
        '"Accept": "application/json, text/event-stream",\n'
        '            "User-Agent": "muse-mcp-collector/1.0",', 1)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(src)
    dest.chmod(0o755)
    py_compile.compile(str(dest), doraise=True)
    print(dest)


def allow(provider, tools):
    dest = client_path(provider)
    if not dest.exists():
        raise SystemExit(f"error: {dest} does not exist; install first")
    names = [t.strip() for t in tools.split(",") if t.strip()]
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise SystemExit(f"error: bad tool name {name!r}")
    src = dest.read_text()
    literal = "{" + ", ".join(repr(n) for n in sorted(set(names))) + "}"
    new, count = re.subn(r"ALLOWED_TOOLS: set\[str\] = (?:\{[^}]*\}|set\(\))",
                         f"ALLOWED_TOOLS: set[str] = {literal}", src, count=1)
    if count != 1:
        raise SystemExit("error: ALLOWED_TOOLS line not found")
    dest.write_text(new)
    py_compile.compile(str(dest), doraise=True)
    print(f"ALLOWED_TOOLS = {literal}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True, help="slug, e.g. myproject")
    parser.add_argument("--endpoint", help="MCP URL, e.g. https://<host>/mcp")
    parser.add_argument("--allow", help="comma-separated exact tool names to allowlist")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.endpoint:
        install(args.provider, args.endpoint, args.force)
    if args.allow:
        allow(args.provider, args.allow)
    if not args.endpoint and not args.allow:
        parser.error("give --endpoint to install and/or --allow to set the allowlist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

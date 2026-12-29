#!/usr/bin/env python3
"""Register a public OAuth client via RFC 7591 dynamic registration.

Muse's hosted connect page sometimes asks for a Client ID even when a
registration_url was supplied. This does the registration the way
Claude/Gemini do it internally and prints the public client_id for the
user to paste into that field. Public clients only
(token_endpoint_auth_method=none + PKCE): if the server issues a
client_secret anyway, it is never printed; stop and use a route where
the secret goes straight into secure storage.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

CALLBACK = "https://agent.meta.ai/api/hatch/oauth/callback"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registration-url", required=True)
    parser.add_argument("--scope", help="space-separated scopes, if the server needs them")
    parser.add_argument("--client-name", default="Muse MCP Mint Collector")
    args = parser.parse_args()
    if not args.registration_url.startswith("https://"):
        parser.error("registration-url must be https")
    body = {
        "client_name": args.client_name,
        "redirect_uris": [CALLBACK],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "application_type": "web",
    }
    if args.scope:
        body["scope"] = args.scope
    req = urllib.request.Request(
        args.registration_url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "User-Agent": "muse-mcp-collector/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read(262144))
    except urllib.error.HTTPError as e:
        print(f"error: registration HTTP {e.code}: "
              f"{e.read(500).decode('utf-8', 'replace')}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"error: registration failed: {e}", file=sys.stderr)
        return 1
    if data.get("client_secret"):
        print("error: server issued a client_secret for a public-client "
              "request; not printing it. Use secure-storage entry instead.",
              file=sys.stderr)
        return 2
    print(json.dumps({
        "client_id": data.get("client_id"),
        "redirect_uris": data.get("redirect_uris"),
        "token_endpoint_auth_method": data.get("token_endpoint_auth_method"),
        "scope": data.get("scope"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

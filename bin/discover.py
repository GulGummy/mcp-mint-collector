#!/usr/bin/env python3
"""Discover OAuth metadata for a remote MCP server, from its URL only.

No credentials are sent. Prints JSON with every field
credentials.request_api_access needs for an oauth2_code + DCR setup:
provider slug suggestion, api_hosts, authorization_url, token_url,
registration_url, revoke_url, issuer_domain, resource, scopes and
token_endpoint_auth_method. Follows the MCP authorization spec:
401 WWW-Authenticate resource_metadata -> RFC 9728 protected-resource
metadata -> RFC 8414 / OIDC authorization-server metadata.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

MAX_BYTES = 262144
TIMEOUT = 20


class DiscoverError(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise DiscoverError(f"redirect refused: {req.full_url} -> {newurl}")


OPENER = urllib.request.build_opener(NoRedirect())


def check_https(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise DiscoverError(f"not a clean https URL: {url}")
    if parts.port not in (None, 443):
        raise DiscoverError(f"non-443 port refused: {url}")
    return parts


def fetch(url, data=None, headers=None):
    check_https(url)
    merged = {"User-Agent": "muse-mcp-collector/1.0"}
    merged.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=merged,
                                 method="POST" if data is not None else "GET")
    try:
        with OPENER.open(req, timeout=TIMEOUT) as resp:
            return resp.status, resp.headers, resp.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read(MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise DiscoverError(f"fetch failed for {url}: {e}") from None


def fetch_json(url):
    status, _headers, body = fetch(url, headers={"Accept": "application/json"})
    if status != 200:
        raise DiscoverError(f"{url} returned HTTP {status}")
    if len(body) > MAX_BYTES:
        raise DiscoverError(f"{url} response too large")
    try:
        data = json.loads(body)
    except ValueError:
        raise DiscoverError(f"{url} did not return JSON") from None
    if not isinstance(data, dict):
        raise DiscoverError(f"{url} JSON is not an object")
    return data


def well_known(issuer, name):
    parts = urllib.parse.urlsplit(issuer)
    path = parts.path.rstrip("/")
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, f"/.well-known/{name}{path}", "", ""))


def probe_mcp(endpoint):
    """Unauthenticated initialize; expect 401 + WWW-Authenticate."""
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "muse-mcp-collector", "version": "1"}},
    }).encode()
    status, headers, raw = fetch(endpoint, data=body, headers={
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    })
    challenge = headers.get("WWW-Authenticate", "") if headers else ""
    meta = re.search(r'resource_metadata="([^"]+)"', challenge)
    scope = re.search(r'scope="([^"]+)"', challenge)
    return {
        "status": status,
        "resource_metadata": meta.group(1) if meta else None,
        "challenge_scope": scope.group(1) if scope else None,
        "body_preview": raw[:300].decode("utf-8", "replace"),
    }


def slug_from_host(host):
    label = host.split(".")[0].lower()
    label = re.sub(r"[^a-z0-9-]", "-", label).strip("-")
    return label or "mcp-server"


def on_issuer_domain(url, issuer_domain):
    host = urllib.parse.urlsplit(url).hostname or ""
    return host == issuer_domain or host.endswith("." + issuer_domain)


def discover(endpoint):
    parts = check_https(endpoint)
    if parts.query or parts.fragment:
        raise DiscoverError("endpoint must not carry a query or fragment")
    probe = probe_mcp(endpoint)

    prm_url = probe["resource_metadata"]
    if not prm_url:
        # RFC 9728 path-insertion fallback, then root fallback.
        path = parts.path.rstrip("/")
        candidates = [
            urllib.parse.urlunsplit((parts.scheme, parts.netloc,
                                      f"/.well-known/oauth-protected-resource{path}", "", "")),
            urllib.parse.urlunsplit((parts.scheme, parts.netloc,
                                      "/.well-known/oauth-protected-resource", "", "")),
        ]
        prm = None
        for cand in candidates:
            try:
                prm = fetch_json(cand)
                prm_url = cand
                break
            except DiscoverError:
                continue
        if prm is None:
            raise DiscoverError(
                f"no protected-resource metadata found (probe HTTP {probe['status']}, "
                f"body: {probe['body_preview']!r})")
    else:
        prm = fetch_json(prm_url)

    resource = prm.get("resource") or endpoint
    servers = prm.get("authorization_servers") or []
    if not servers:
        raise DiscoverError("protected-resource metadata lists no authorization_servers")

    as_meta = None
    issuer = None
    errors = []
    for server in servers:
        for name in ("oauth-authorization-server", "openid-configuration"):
            url = well_known(server, name)
            try:
                as_meta = fetch_json(url)
                issuer = as_meta.get("issuer") or server
                break
            except DiscoverError as e:
                errors.append(str(e))
        if as_meta:
            break
    if not as_meta:
        raise DiscoverError("authorization-server metadata not found: " + "; ".join(errors))

    authorization_url = as_meta.get("authorization_endpoint")
    token_url = as_meta.get("token_endpoint")
    registration_url = as_meta.get("registration_endpoint")
    revoke_url = as_meta.get("revocation_endpoint")
    if not authorization_url or not token_url:
        raise DiscoverError("authorization-server metadata lacks authorize/token endpoint")

    issuer_domain = urllib.parse.urlsplit(issuer).hostname
    endpoints = {"authorization_url": authorization_url, "token_url": token_url,
                 "registration_url": registration_url, "revoke_url": revoke_url}
    off_domain = [k for k, v in endpoints.items()
                  if v and not on_issuer_domain(v, issuer_domain)]

    methods = as_meta.get("token_endpoint_auth_methods_supported") or []
    if "none" in methods:
        auth_method = "none"  # public client + PKCE, the DCR norm for MCP
    elif "client_secret_post" in methods:
        auth_method = "client_secret_post"
    elif "client_secret_basic" in methods:
        auth_method = "client_secret_basic"
    elif registration_url:
        auth_method = "none"
    else:
        auth_method = None

    scopes = probe["challenge_scope"] or " ".join(prm.get("scopes_supported") or []) or None

    return {
        "endpoint": endpoint,
        "probe_status": probe["status"],
        "protected_resource_metadata": prm_url,
        "provider_slug_suggestion": slug_from_host(parts.hostname),
        "api_hosts": [parts.hostname],
        "auth_scheme": "oauth2_code",
        "authorization_url": authorization_url,
        "token_url": token_url,
        "registration_url": registration_url,
        "revoke_url": revoke_url,
        "issuer": issuer,
        "issuer_domain": issuer_domain,
        "resource": resource,
        "scopes": scopes,
        "token_endpoint_auth_method": auth_method,
        "dynamic_client_registration": bool(registration_url),
        "pkce_methods_supported": as_meta.get("code_challenge_methods_supported"),
        "grant_types_supported": as_meta.get("grant_types_supported"),
        "endpoints_off_issuer_domain": off_domain,
        "connectable": not off_domain and bool(registration_url) and auth_method is not None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint", help="MCP server URL, e.g. https://<host>/mcp")
    args = parser.parse_args()
    print(json.dumps(discover(args.endpoint), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DiscoverError as e:
        print(f"error: {e}", file=sys.stderr)
        raise SystemExit(1)

"""Per-run HTTP editing, data records and response assertions."""

from __future__ import annotations

import argparse
import asyncio
import base64
import csv
import io
import itertools
import json
import os
import re
import time
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

import httpx

from .models import ParsedRequest
from .postman import resolve_vars

options: ContextVar[HttpOptions | None] = ContextVar("http_options", default=None)
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
AUTH = ("none", "bearer", "basic", "api-key", "oauth2")


def add_http_flags(parser):
    group = parser.add_argument_group("HTTP request, data and checks")
    group.add_argument("--method", choices=METHODS, type=str.upper, help="HTTP method for --url")
    group.add_argument("--header", action="append", metavar="NAME:VALUE")
    group.add_argument("--query", action="append", metavar="NAME=VALUE")
    group.add_argument("--body", help="Request body for --url")
    group.add_argument("--auth", choices=AUTH, default="none")
    group.add_argument("--auth-user", help="Basic username or OAuth client ID")
    group.add_argument(
        "--auth-secret", help="Token, password or client secret. Prefer --secret-env."
    )
    group.add_argument("--secret-env", help="Name of a DELI_SECRET_* environment variable")
    group.add_argument("--api-key-header", default="X-API-Key")
    group.add_argument("--token-url", help="OAuth 2.0 client credentials token endpoint")
    group.add_argument("--scope")
    group.add_argument(
        "--data-file", help="UTF-8 CSV or JSON array of objects, one row per iteration"
    )
    group.add_argument("--expect-status", type=int)
    group.add_argument("--expect-text")
    group.add_argument(
        "--expect-json",
        action="append",
        metavar="PATH=JSON",
        help="Example: result.items.0.active=true",
    )


def _read_records(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    rows = (
        json.loads(text)
        if text.lstrip().startswith(("[", "{"))
        else list(csv.DictReader(io.StringIO(text), strict=True))
    )
    if (
        not isinstance(rows, list)
        or not rows
        or any(not isinstance(row, dict) or not row or None in row for row in rows)
    ):
        raise ValueError("Data must contain rows of named values")
    keys = rows[0].keys()
    if any(row.keys() != keys for row in rows):
        raise ValueError("Data columns must match")
    return [
        {k: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) for k, v in row.items()}
        for row in rows
    ]


def data_columns():
    policy = options.get()
    return policy.columns if policy else set()


def pairs(entries, sep):
    for entry in entries or []:
        key, found, value = entry.partition(sep)
        if not found or not key.strip() or any(c in entry for c in "\r\n"):
            raise ValueError(f"Expected NAME{sep}VALUE")
        yield key.strip(), value.strip()


class HttpOptions:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        if not args.manual_url and (
            args.method or args.header or args.body or args.query or args.auth != "none"
        ):
            raise ValueError("HTTP editing and authentication require --url")
        self.headers = dict(pairs(args.header, ":"))
        self.query = list(pairs(args.query, "="))
        data = _read_records(args.data_file) if args.data_file else []
        self.rows = itertools.cycle(data) if data else None
        self.columns = set(data[0]) if data else set()
        self.checks = [
            (path.split("."), json.loads(value)) for path, value in pairs(args.expect_json, "=")
        ]
        self.status = args.expect_status
        if self.status is not None and not 100 <= self.status <= 599:
            raise ValueError("Expected status must be 100–599")
        self.secret = args.auth_secret
        if args.secret_env and args.auth_secret:
            raise ValueError("Choose one secret source")
        if args.secret_env:
            if not re.fullmatch("DELI_SECRET_[A-Za-z0-9_]+", args.secret_env):
                raise ValueError("Use a DELI_SECRET_* variable")
            self.secret = os.environ.get(args.secret_env)
        if args.auth != "none" and not self.secret:
            raise ValueError("Missing authentication secret")
        if args.auth in ("basic", "oauth2") and not args.auth_user:
            raise ValueError("Missing username or client ID")
        if args.auth == "oauth2":
            endpoint = urlsplit(args.token_url or "")
            if not endpoint.hostname or not (
                endpoint.scheme == "https"
                or endpoint.scheme == "http"
                and endpoint.hostname in ("localhost", "127.0.0.1", "::1")
            ):
                raise ValueError("OAuth requires an HTTPS or loopback token endpoint")
        if args.auth == "api-key" and not re.fullmatch(r"[\w-]+", args.api_key_header, re.ASCII):
            raise ValueError("Invalid API key header")
        self.token = ""
        self.expiry = 0
        self.lock = asyncio.Lock()

    def manual(self, req: ParsedRequest):
        a = self.args
        req.method = a.method or req.method
        req.headers.update(self.headers)
        req.header_templates.update(self.headers)
        if a.body is not None:
            req.body = a.body
        return req

    async def authorize(self, headers):
        a = self.args
        if a.auth == "none":
            return headers
        name = "Authorization"
        if a.auth == "basic":
            value = "Basic " + base64.b64encode(f"{a.auth_user}:{self.secret}".encode()).decode()
        elif a.auth == "api-key":
            name, value = a.api_key_header, self.secret
        elif a.auth == "oauth2":
            if time.monotonic() >= self.expiry:
                async with self.lock:
                    if time.monotonic() >= self.expiry:
                        data = {"grant_type": "client_credentials"}
                        if a.scope:
                            data["scope"] = a.scope
                        async with httpx.AsyncClient(timeout=10) as client:
                            response = await client.post(
                                a.token_url, auth=(a.auth_user, self.secret), data=data
                            )
                            response.raise_for_status()
                            token = response.json()
                            self.token = token["access_token"]
                            self.expiry = time.monotonic() + max(
                                1, float(token.get("expires_in", 300)) * 0.9
                            )
            value = "Bearer " + self.token
        else:
            value = "Bearer " + self.secret
        return {**{k: v for k, v in headers.items() if k.lower() != name.lower()}, name: value}

    def render_jmeter(self, url, headers, body, env):
        # JMeter query and form variables have already been URL-encoded by the loader.
        for key in self.columns:
            variable = "${" + key + "}"
            value = env[key]
            encoded = quote_plus(variable)
            replacement = quote_plus(value)
            url = url.replace(encoded, replacement).replace(variable, value)
            headers = {k: v.replace(variable, value) for k, v in headers.items()}
            if body:
                body = body.replace(encoded.encode(), replacement.encode()).replace(
                    variable.encode(), value.encode()
                )
        return url, headers, body

    def url(self, url, env, original_url):
        if self.args.manual_url and self.rows:
            if urlsplit(url).netloc != urlsplit(original_url).netloc:
                raise ValueError("Dataset cannot change target host")
        if not self.query:
            return url
        return str(
            httpx.URL(url).copy_merge_params(
                [(key, resolve_vars(value, env or {})) for key, value in self.query]
            )
        )

    def check(self, response):
        if self.status is not None and response.status_code != self.status:
            return "Unexpected HTTP status"
        if self.args.expect_text and self.args.expect_text not in response.text:
            return "Expected response text missing"
        if self.checks:
            try:
                obj = response.json()
                for keys, expected in self.checks:
                    val = obj
                    for key in keys:
                        val = val[int(key)] if isinstance(val, list) else val[key]
                    if val != expected or type(val) is not type(expected):
                        return "JSON value mismatch"
            except (ValueError, KeyError, IndexError, TypeError):
                return "Invalid JSON or missing field"
        return None

"""Manual HTTP targets, from one URL or an ordered text file."""

from __future__ import annotations

from urllib.parse import urlparse

import httpx

from .exceptions import DeliRunnerError
from .models import ParsedRequest

MANUAL_REQUEST_NAME = "Manual Target"
MANUAL_FOLDER_PATH = ""


def validate_url(url: str) -> str:
    url = url.strip()
    if not url:
        raise DeliRunnerError("Manual URL must not be empty")
    try:
        parsed = urlparse(url)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.port == 0
            or any(c.isspace() for c in url)
            or "\\" in parsed.netloc
            or not httpx.URL(url).host
        ):
            raise ValueError
    except (ValueError, httpx.InvalidURL):
        raise DeliRunnerError("Invalid manual URL. Use an HTTP or HTTPS address.") from None
    return url


def parse_url_list(text: str) -> list[str]:
    """Validate the complete file before starting any request. Keep deliberate repeats."""
    urls = []
    errors = []
    for line, raw in enumerate(text.removeprefix("\ufeff").splitlines(), 1):
        value = raw.strip()
        if not value or value.startswith("#"):
            continue
        try:
            urls.append(validate_url(value))
        except DeliRunnerError:
            errors.append(str(line))
    if errors:
        raise DeliRunnerError("Invalid URL on lines: " + ", ".join(errors))
    if not urls:
        raise DeliRunnerError("The URL list is empty.")
    return urls


def build_manual_requests(
    url: str | list[str],
    method: str = "GET",
    headers: dict[str, str] | None = None,
) -> list[ParsedRequest]:
    """Each user visits all targets in file order during one iteration."""
    from .http_options import options

    http = options.get()
    urls = [url] if isinstance(url, str) else url
    if not urls:
        raise DeliRunnerError("The URL list is empty.")
    requests = []
    for index, value in enumerate(urls, 1):
        req = ParsedRequest(
            name=MANUAL_REQUEST_NAME if isinstance(url, str) else f"URL {index}",
            method=method.strip().upper() or "GET",
            url=validate_url(value),
            headers=dict(headers or {}),
            folder_path=MANUAL_FOLDER_PATH,
        )
        requests.append(http.manual(req) if http else req)
    return requests


def manual_report_name(url: str | list[str]) -> str:
    """Use the first host and target count, excluding credentials and query strings."""
    if isinstance(url, list):
        return f"{manual_report_name(url[0])} · {len(url)} URL"
    parsed = urlparse(url.strip())
    return parsed.netloc.rsplit("@", 1)[-1] or "manual"

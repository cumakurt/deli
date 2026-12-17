"""HTML report generator with ECharts - executive summary, charts, tables, offline-capable."""

from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse, urlunparse

import orjson
from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup

from . import __author__ as deli_author
from . import __email__ as deli_email
from . import __version__ as deli_version
from .integrations import enrich
from .metrics import MetricsCollector, sla_violations
from .models import AggregateMetrics, RunConfig

# Footer developer links (repo from pyproject; update if moved)
FOOTER_LINKEDIN_URL = "https://www.linkedin.com/in/cuma-kurt-34414917/"
FOOTER_GITHUB_REPO_URL = "https://github.com/cumakurt/deli"

# Headers that must be redacted in reports (case-insensitive)
SENSITIVE_HEADER_NAMES = frozenset(
    k.lower()
    for k in (
        "Authorization",
        "Cookie",
        "Set-Cookie",
        "X-Api-Key",
        "X-Auth-Token",
        "Api-Key",
        "ApiKey",
        "Token",
        "Proxy-Authorization",
    )
)
REDACTED_PLACEHOLDER = "[REDACTED]"


def mask_url(url: str, max_path_length: int = 120) -> str:
    """Remove query string and fragment from URL to avoid leaking tokens in reports."""
    if not url or not url.strip():
        return url
    try:
        parsed = urlparse(url)
        # Strip user information as well as query and fragment.
        clean = urlunparse(
            (parsed.scheme, parsed.netloc.rsplit("@", 1)[-1], parsed.path or "", "", "", "")
        )
        if len(clean) > max_path_length:
            clean = clean[: max_path_length - 3] + "..."
        return clean
    except Exception:
        return REDACTED_PLACEHOLDER


def mask_error_message(msg: str | None, max_length: int = 200) -> str:
    """Truncate error message and redact URLs to avoid leaking sensitive data."""
    if not msg:
        return ""
    # Redact URL-like substrings
    msg = re.sub(r"https?://[^\s]+", REDACTED_PLACEHOLDER, msg, flags=re.IGNORECASE)
    if len(msg) > max_length:
        return msg[: max_length - 3] + "..."
    return msg


def _get_echarts_script() -> str:
    """Embed ECharts from vendor file for fully offline single-file HTML. No CDN."""
    vendor_path = Path(__file__).resolve().parent / "templates" / "vendor" / "echarts.min.js"
    if vendor_path.exists():
        return "<script>\n" + vendor_path.read_text(encoding="utf-8") + "\n</script>"
    return "<!-- ECharts not bundled. Add templates/vendor/echarts.min.js for offline charts. -->"


# Raw data: retained request samples are written separately; HTML report stays light.
RAW_DATA_JSON_SUFFIX = "_raw.json"


def _serialize(obj: Any) -> str:
    """JSON-serialize for HTML embedding (orjson). Safe for script context (no </script>)."""
    s = orjson.dumps(obj).decode("utf-8")
    return s.replace("<", "\\u003c")


def _number(value: float) -> Markup:
    """Keep readable numeric fallbacks for print and JS-free viewing."""
    digits = 4 if 0 < abs(value) < 0.01 or 99.99 < value < 100 else 2
    en = f"{value:,.{digits}f}".rstrip("0").rstrip(".")
    tr = en.translate(str.maketrans(".,", ",."))
    if en == tr:
        return Markup.escape(en)
    return Markup('<span data-tr="{}">{}</span>').format(tr, en)


def render_report(
    output: Path,
    summary: dict[str, Any],
    config: Any,
    timeline: list[dict[str, Any]],
    **extra: Any,
) -> None:
    """Shared, self-contained shell for both report types."""
    env = Environment(loader=PackageLoader("deli", "templates"), autoescape=select_autoescape())
    env.filters["number"] = _number
    template = env.get_template("stress_report.html" if "phases" in summary else "report.html")
    html = template.render(
        data=summary,
        config=config,
        payload=_serialize({"summary": summary, "timeline": timeline, **extra}),
        version=deli_version,
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        python_version=sys.version.split()[0],
        author=deli_author,
        email=deli_email,
        linkedin=FOOTER_LINKEDIN_URL,
        github=FOOTER_GITHUB_REPO_URL,
        echarts_script=_get_echarts_script(),
        **extra,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


def _load_summary(
    collector: MetricsCollector,
    agg: AggregateMetrics,
    config: RunConfig,
    collection_name: str,
    start_dt: datetime | None,
    end_dt: datetime | None,
    scenario_label: str | None,
) -> dict[str, Any]:
    violations = sla_violations(agg, config)
    scenario_str = scenario_label or config.scenario.value
    low, high, std = collector.response_time_summary()
    endpoints = []
    for key, ep in sorted(
        collector.endpoint_aggregates().items(), key=lambda x: -x[1].total_requests
    ):
        method, _, url = key.partition(" ")
        endpoints.append(
            {
                "method": method,
                "url": mask_url(url),
                "total": ep.total_requests,
                "success": ep.successful_requests,
                "failed": ep.failed_requests,
                "tps": round(ep.tps, 2),
                "avg_ms": round(ep.avg_response_time_ms, 2),
                "p50_ms": round(ep.p50_ms, 2),
                "p95_ms": round(ep.p95_ms, 2),
                "p99_ms": round(ep.p99_ms, 2),
                "error_pct": round(ep.error_rate_pct, 4),
            }
        )
    errors: dict[str, int] = {}
    for message, count in agg.top_errors.items():
        clean = mask_error_message(message)
        errors[clean] = errors.get(clean, 0) + count
    summary = {
        "collection_name": collection_name,
        "scenario": scenario_str,
        "users": getattr(config, "users", 0),
        "duration_seconds": getattr(config, "duration_seconds", 0),
        "start_datetime": start_dt.strftime("%Y-%m-%dT%H:%M:%SZ") if start_dt else None,
        "end_datetime": end_dt.strftime("%Y-%m-%dT%H:%M:%SZ") if end_dt else None,
        "total_requests": agg.total_requests,
        "successful_requests": agg.successful_requests,
        "failed_requests": agg.failed_requests,
        "tps": round(agg.tps, 4),
        "avg_response_time_ms": round(agg.avg_response_time_ms, 4),
        "p50_ms": round(agg.p50_ms, 4),
        "p95_ms": round(agg.p95_ms, 4),
        "p99_ms": round(agg.p99_ms, 4),
        "error_rate_pct": round(agg.error_rate_pct, 4),
        "success_rate_pct": round(agg.success_rate_pct, 4) if agg.total_requests else 0.0,
        "sla_violations": violations,
        "interrupted": collector.interrupted,
        "passed": bool(agg.total_requests)
        and not violations
        and not agg.failed_requests
        and not collector.interrupted,
        "elapsed_seconds": round(agg.total_duration_ms / 1000, 4),
        "retained_samples": len(collector.results),
        "min_ms": round(low, 2),
        "max_ms": round(high, 2),
        "std_ms": round(std, 2),
        "apdex": round(agg.apdex_score, 4),
        "timeouts": collector.timeout_count,
        "methods": collector.method_counts(),
        "status_codes": agg.status_code_counts,
        "top_errors": errors,
        "endpoints": endpoints,
        "sla": {
            "p95_ms": config.sla_p95_ms,
            "p99_ms": config.sla_p99_ms,
            "error_rate_pct": config.sla_error_rate_pct,
        },
    }
    summary["stages"] = config.stages
    summary["rps"] = config.rps
    if config.scenario.value == "recovery":
        points = collector.time_series_1s()
        early = [
            p.p95_ms
            for p in points
            if p.timestamp_ms / 1000 - collector.start_time < config.duration_seconds * 0.25
        ]
        end = config.duration_seconds * 0.65
        baseline = max(early, default=0)
        summary["recovery_ms"] = next(
            (
                round(1000 * (p.timestamp_ms / 1000 - collector.start_time - end))
                for p in points
                if early
                and p.timestamp_ms / 1000 - collector.start_time >= end
                and p.error_rate_pct == 0
                and p.p95_ms <= 1.1 * baseline
            ),
            None,
        )
    return enrich(summary)


def _histogram(times: list[float]) -> list[dict[str, Any]]:
    if not times:
        return []
    low, high = min(times), max(times)
    step = max(0.01, (high - low) / 20)
    counts = [0] * (min(19, int((high - low) / step)) + 1)
    for t in times:
        counts[min(len(counts) - 1, int((t - low) / step))] += 1
    return [{"ms": round(low + step * i, 2), "count": count} for i, count in enumerate(counts)]


def generate_report(
    output_path: str | Path,
    collector: MetricsCollector,
    config: RunConfig,
    collection_name: str = "Load Test",
    start_dt: datetime | None = None,
    end_dt: datetime | None = None,
    scenario_label: str | None = None,
) -> None:
    """Write load dashboard and retained samples without embedding raw request data."""
    agg = collector.full_aggregate(include_response_times=True)
    summary = _load_summary(
        collector, agg, config, collection_name, start_dt, end_dt, scenario_label
    )
    timeline = [
        {
            "x": round(p.timestamp_ms / 1000 - collector.start_time),
            "tps": p.tps,
            "avg": round(p.avg_ms, 2),
            "p95": round(p.p95_ms, 2),
            "errors": round(p.error_rate_pct, 4),
        }
        for p in collector.time_series_1s()
    ]
    # Include idle seconds for ordinary runs. Keep sparse, very long sessions bounded.
    if timeline:
        start = timeline[0]["x"] if collector.overflow_count else 0
        span = timeline[-1]["x"] - start + 1
        if len(timeline) < span <= 100_000:
            points = {point["x"]: point for point in timeline}
            timeline = [
                points.get(i) or {"x": i, "tps": 0, "avg": None, "p95": None, "errors": None}
                for i in range(start, timeline[-1]["x"] + 1)
            ]
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = out.with_name(out.stem + RAW_DATA_JSON_SUFFIX)
    # Stream the array to avoid a second in-memory copy of all samples.
    with raw.open("wb") as stream:
        stream.write(b"[")
        for i, r in enumerate(collector.results):
            if i:
                stream.write(b",")
            stream.write(
                orjson.dumps(
                    {
                        "request_name": r.request_name,
                        "folder_path": r.folder_path,
                        "method": r.method,
                        "url": mask_url(r.url),
                        "status_code": r.status_code,
                        "response_time_ms": round(r.response_time_ms, 2),
                        "elapsed_ms": round((r.timestamp - collector.start_time) * 1000, 2),
                        "success": r.success,
                        "error": mask_error_message(r.error),
                    }
                )
            )
        stream.write(b"]")
    render_report(
        out,
        summary,
        config,
        timeline,
        histogram=_histogram(agg.response_times_ms),
        raw_file="./" + quote(raw.name),
        checks={
            key: getattr(agg, key) <= limit
            for key, limit in summary["sla"].items()
            if limit is not None
        },
    )


def generate_junit_report(
    output_path: str | Path,
    collector: MetricsCollector,
    config: RunConfig,
    collection_name: str = "Load Test",
    start_dt: datetime | None = None,
    end_dt: datetime | None = None,
    scenario_label: str | None = None,
) -> None:
    """Write JUnit XML report for CI (e.g. Jenkins, GitLab). SLA violations become failed testcases."""
    import xml.etree.ElementTree as ET
    from xml.dom import minidom

    agg = collector.full_aggregate()
    failure_messages = sla_violations(agg, config)
    if collector.interrupted:
        failure_messages.append("Load test interrupted")
    if not agg.total_requests:
        failure_messages.append("No requests recorded")
    if agg.failed_requests > 0:
        failure_messages.append(
            f"{agg.failed_requests}/{agg.total_requests} request(s) failed "
            f"({agg.error_rate_pct:.2f}% error rate)"
        )
    scenario_display = scenario_label if scenario_label else getattr(config, "scenario", None)
    scenario_str = (
        scenario_display.value if hasattr(scenario_display, "value") else str(scenario_display)
    )

    testsuite = ET.Element(
        "testsuite",
        name=f"deli.{collection_name}",
        tests="1",
        failures=str(1 if failure_messages else 0),
        errors="0",
        skipped="0",
        time=f"{(agg.total_duration_ms or 0) / 1000:.3f}",
    )
    if start_dt:
        testsuite.set("timestamp", start_dt.strftime("%Y-%m-%dT%H:%M:%S"))
    testcase = ET.SubElement(
        testsuite,
        "testcase",
        name=f"load_test_{scenario_str}",
        classname=f"deli.{collection_name}",
        time=f"{(agg.total_duration_ms or 0) / 1000:.3f}",
    )
    if failure_messages:
        failure = ET.SubElement(testcase, "failure", message="Load test failure(s)")
        failure.text = "\n".join(failure_messages)
    system_out = ET.SubElement(testcase, "system-out")
    system_out.text = (
        f"total_requests={agg.total_requests} tps={agg.tps:.2f} "
        f"p95_ms={agg.p95_ms:.2f} error_rate_pct={agg.error_rate_pct:.2f}"
    )

    tree = ET.ElementTree(ET.Element("testsuites"))
    root = tree.getroot()
    root.append(testsuite)
    xml_str = minidom.parseString(ET.tostring(root, encoding="unicode", method="xml")).toprettyxml(
        indent="  "
    )
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(xml_str, encoding="utf-8")


def generate_json_report(
    output_path: str | Path,
    collector: MetricsCollector,
    config: RunConfig,
    collection_name: str = "Load Test",
    start_dt: datetime | None = None,
    end_dt: datetime | None = None,
    scenario_label: str | None = None,
) -> None:
    """Write machine-readable JSON report with aggregate metrics and SLA violations."""
    payload = _load_summary(
        collector,
        collector.full_aggregate(),
        config,
        collection_name,
        start_dt,
        end_dt,
        scenario_label,
    )
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(orjson.dumps(payload, option=orjson.OPT_INDENT_2))

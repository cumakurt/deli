"""Regression coverage for CLI checks, offline dashboards and metric boundaries."""

import asyncio
import json
import re
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from rich.console import Console

from deli.cli import main
from deli.config import load_config
from deli.dashboard import create_live_panel
from deli.engine import execute_request, run_worker
from deli.exceptions import DeliConfigError, DeliRunnerError
from deli.manual import build_manual_requests, manual_report_name
from deli.metrics import MetricsCollector
from deli.models import LoadScenario, RequestResult, RunConfig, StressConfig, StressTestResult
from deli.report import generate_json_report, generate_junit_report, generate_report, mask_url
from deli.stress_config import load_stress_config
from deli.stress_report import (
    generate_stress_json_report,
    generate_stress_junit_report,
    generate_stress_report,
)
from deli.stress_runner import _phase_metrics_from_collector


def config() -> RunConfig:
    return RunConfig(1, 0, 10, 1, 0, LoadScenario.CONSTANT, sla_p95_ms=100)


def sample(second: float, ms: float = 30, error: str | None = None) -> RequestResult:
    return RequestResult(
        "test",
        "",
        "GET",
        f"https://user:secret@example.test/items?q={second}",
        None if error else 200,
        ms,
        not error,
        error,
        second,
    )


def embedded(file: Path) -> dict:
    html = file.read_text()
    logo = Path(__file__).parents[1] / "deli/templates/logo.svg"
    assert logo.read_text().strip() in html
    match = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html)
    assert match
    return json.loads(match[1])


def test_report_sanitizes_and_groups_routes(tmp_path: Path) -> None:
    c = MetricsCollector(max_results=2, start_time=0)
    c.add(sample(0))
    c.add_batch([sample(3, error="Connect failed HTTPS://user:secret@example.test"), sample(6)])
    c.set_end_time(7)
    name = "</script><script>alert(42)</script>"
    generate_report(tmp_path / "r #1.html", c, config(), name)
    generate_json_report(tmp_path / "summary.json", c, config(), name)
    raw = tmp_path / "r #1_raw.json"
    html = tmp_path / "r #1.html"
    assert 'href="./r%20%231_raw.json"' in html.read_text()
    assert name not in html.read_text()
    for path in (raw, html, tmp_path / "summary.json"):
        assert "secret" not in path.read_text()
        assert "items?q=" not in path.read_text()
    assert [r["elapsed_ms"] for r in json.loads(raw.read_text())] == [3000, 6000]
    payload = embedded(html)
    summary = payload["summary"]
    assert summary == json.loads((tmp_path / "summary.json").read_text())
    assert summary["total_requests"] == 3 and summary["retained_samples"] == 2
    assert summary["timeouts"] == 0
    assert len(summary["endpoints"]) == 1
    assert summary["endpoints"][0]["failed"] == 1
    assert [r["x"] for r in payload["timeline"]] == [3, 4, 5, 6]
    assert payload["timeline"][1]["tps"] == 0
    assert payload["timeline"][1]["avg"] is None
    assert sum(b["count"] for b in payload["histogram"]) == 2


@pytest.mark.parametrize("interrupted", [False, True])
def test_empty_or_interrupted_runs_never_pass(tmp_path: Path, interrupted: bool) -> None:
    c = MetricsCollector(start_time=0)
    if interrupted:
        c.add(sample(0))
    c.set_end_time(1, interrupted=interrupted)
    generate_report(tmp_path / "r.html", c, config())
    generate_junit_report(tmp_path / "r.xml", c, config())
    summary = embedded(tmp_path / "r.html")["summary"]
    assert summary["interrupted"] is interrupted
    assert summary["passed"] is False
    assert "<failure " in (tmp_path / "r.xml").read_text()


def test_empty_stress_run(tmp_path: Path) -> None:
    cfg = StressConfig(500, 1000, 1, 5, 5, 30, 50)
    result = StressTestResult([], 0, 0, 0, 0, 0, "", "", "demo", "linear_overload")
    generate_stress_report(tmp_path / "r.html", result, cfg)
    generate_stress_json_report(tmp_path / "r.json", result, cfg)
    generate_stress_junit_report(tmp_path / "r.xml", result, cfg)
    summary = embedded(tmp_path / "r.html")["summary"]
    assert summary == json.loads((tmp_path / "r.json").read_text())
    assert summary["passed"] is False
    assert "<failure " in (tmp_path / "r.xml").read_text()
    phase = _phase_metrics_from_collector(MetricsCollector(), 0, 5, 30, cfg)
    assert phase.threshold_exceeded
    assert phase.exceeded_reason == "No requests recorded"


@pytest.mark.parametrize(("strict", "ms", "code"), [(True, 99, 0), (True, 101, 2), (False, 101, 0)])
def test_cli_load_exit_after_reports(tmp_path: Path, strict: bool, ms: int, code: int) -> None:
    cfg = tmp_path / "config.yaml"
    cfg.write_text("users: 1\niterations: 1\nsla_p95_ms: 100\n")
    out = tmp_path / "run.html"
    argv = ["deli", "-m", "https://example.test", "-f", str(cfg), "-o", str(out), "--no-live"]
    if strict:
        argv.append("--fail-on-error")
    with (
        patch.object(sys, "argv", argv),
        patch("deli.engine.execute_request", return_value=sample(0, ms)),
    ):
        assert main() == code
    assert embedded(out)["summary"]["passed"] == (ms <= 100)


def test_stop_during_think_time() -> None:
    async def run():
        stop = asyncio.Event()
        queue = asyncio.Queue()
        client = AsyncMock()
        task = asyncio.create_task(
            run_worker(client, build_manual_requests("https://example.test"), 10000, queue, stop, 1)
        )
        await asyncio.sleep(0)
        stop.set()
        await asyncio.wait_for(task, 1)
        client.request.assert_not_called()
        assert queue.get_nowait() is None

    asyncio.run(run())


def test_timeout_and_network_error_are_distinct() -> None:
    c = MetricsCollector()
    req = build_manual_requests("https://example.test")[0]
    for err in (httpx.ReadTimeout(""), httpx.ConnectError("offline")):
        client = AsyncMock()
        client.request.side_effect = err
        c.add(asyncio.run(execute_request(client, req, 0)))
    assert c.timeout_count == 1
    assert c.full_aggregate().failed_requests == 2


def test_live_sla_and_out_of_order_results() -> None:
    c = MetricsCollector(start_time=0)
    c.add_batch([sample(2, 150), sample(1, 120)])
    assert c.end_time == 2
    assert c.full_aggregate().tps == 1
    console = Console(width=100)
    with console.capture() as captured:
        console.print(create_live_panel(c, config(), 0))
    assert "! SLA" in captured.get()


@pytest.mark.parametrize("url", ["ftp://x", "http://[bad", "https://host:invalid"])
def test_invalid_manual_url(url: str) -> None:
    with pytest.raises(DeliRunnerError):
        build_manual_requests(url)
    assert "secret" not in mask_url("https://[broken?secret")
    assert manual_report_name("https://u:secret@[::1]:8000/path") == "[::1]:8000"


@pytest.mark.parametrize("loader", [load_config, load_stress_config])
@pytest.mark.parametrize("value", [".nan", ".inf", "-.inf"])
def test_non_finite_values(tmp_path: Path, loader, value: str) -> None:
    cfg = tmp_path / "config.yaml"
    cfg.write_text("sla_p95_ms: " + value)
    with pytest.raises(DeliConfigError, match="finite"):
        loader(cfg)


@pytest.mark.parametrize("output", ["run.html", "run_raw.json", "source.json"])
def test_cli_refuses_colliding_outputs(tmp_path: Path, output: str) -> None:
    source = tmp_path / "source.json"
    source.write_text("{}")
    argv = [
        "deli",
        "-c",
        str(source),
        "-o",
        str(tmp_path / "run.html"),
        "--json",
        str(tmp_path / output),
    ]
    with patch.object(sys, "argv", argv), patch("deli.cli.run_test") as run:
        assert main() == 1
    run.assert_not_called()
    assert source.read_text() == "{}"

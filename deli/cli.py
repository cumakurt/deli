"""CLI entry point for deli lightweight execution engine.

Speed-first design:
- Uses uvloop for faster event loop (2-4x faster than default)
- GC disabled during test execution for consistent latency
- Minimal import overhead at startup
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import gc
import sys
from dataclasses import fields, replace
from pathlib import Path
from typing import Any, Coroutine, TypedDict

from . import __version__
from .config import load_config, validate_run_config
from .exceptions import DeliError, DeliRunnerError
from .http_options import HttpOptions, add_http_flags, options
from .integrations import Session, session
from .jmeter import load_jmx, load_jmx_run_config
from .logging_config import get_logger
from .manual import build_manual_requests, manual_report_name, parse_url_list
from .metrics import sla_violations
from .models import LoadScenario, RunConfig
from .postman import load_collection, order_requests_for_runtime_dependencies
from .report import RAW_DATA_JSON_SUFFIX
from .runner import (
    _resolve_report_path,
    run_jmeter_test,
    run_jmeter_test_mode,
    run_manual_test,
    run_postman_test_mode,
    run_test,
)
from .stress_config import load_stress_config
from .stress_runner import run_stress_test

# Try to use uvloop for 2-4x faster async performance
_HAS_UVLOOP = False
try:
    import uvloop

    _HAS_UVLOOP = True
except ImportError:
    pass

logger = get_logger("cli")


def _run_async(coro: Coroutine[Any, Any, Any]) -> Any:
    """Run async coroutine with optimal event loop.

    Uses uvloop.run() on Python 3.12+ for best performance.
    Falls back to asyncio.run() with uvloop policy on older versions.
    Disables GC during execution for consistent latency.
    """
    # Disable GC during test for consistent latency
    gc_was_enabled = gc.isenabled()
    gc.disable()

    try:
        if _HAS_UVLOOP:
            # uvloop.run() is the recommended way since Python 3.12
            return uvloop.run(coro)
        else:
            return asyncio.run(coro)
    finally:
        # Re-enable GC after test
        if gc_was_enabled:
            gc.enable()
        # Force a collection after test to clean up
        gc.collect()


def _parse_env_args(env_list: list[str] | None) -> dict[str, str]:
    if not env_list:
        return {}
    out: dict[str, str] = {}
    for s in env_list:
        if "=" in s:
            k, _, v = s.partition("=")
            out[k.strip()] = v.strip()
    return out


def _looks_like_environment_file_arg(value: str) -> bool:
    stripped = value.strip()
    if not stripped or "=" in stripped:
        return False
    return Path(stripped).suffix.lower() == ".json"


def _normalize_environment_args(
    env_list: list[str] | None,
    environment_path: Path | None,
) -> tuple[list[str] | None, Path | None]:
    """Accept legacy `-e environment.json` while preserving `-e KEY=VALUE` overrides."""
    if not env_list:
        return env_list, environment_path

    env_args: list[str] = []
    environment_files: list[Path] = []
    for value in env_list:
        if _looks_like_environment_file_arg(value):
            environment_files.append(Path(value.strip()))
        else:
            env_args.append(value)

    if len(environment_files) > 1:
        raise ValueError("Only one environment file can be provided with -e")

    if environment_files:
        inferred_path = environment_files[0]
        if environment_path is not None and environment_path != inferred_path:
            raise ValueError("Use only one environment file: -E/--environment or -e PATH")
        environment_path = inferred_path

    return env_args, environment_path


DEFAULT_LOAD_REPORT = "report.html"
DEFAULT_STRESS_REPORT = "stress_report.html"
DEFAULT_TEST_REPORT = "test_report.html"


class _ReportOptions(TypedDict):
    report_path: str
    live: bool
    junit_path: str | None
    json_path: str | None


def _build_load_config(
    args: argparse.Namespace,
    config_path: Path | None,
    env_override: dict[str, str] | None,
) -> RunConfig:
    """Apply explicit CLI values to the YAML, JMX or built-in defaults, in that order."""
    if config_path is not None:
        base = load_config(config_path)
    elif args.jmeter_path:
        base = load_jmx_run_config(Path(args.jmeter_path), env_override=env_override)
    else:
        base = RunConfig(
            users=10,
            ramp_up_seconds=0.0,
            duration_seconds=60.0,
            iterations=0,
            think_time_ms=0.0,
            scenario=LoadScenario.CONSTANT,
        )

    # Load flags use the corresponding RunConfig field as their argparse destination.
    overrides = {
        field.name: value
        for field in fields(RunConfig)
        if (value := getattr(args, field.name, None)) is not None
    }
    if args.scenario is not None:
        overrides["scenario"] = LoadScenario(args.scenario)
    config = replace(base, **overrides)
    validate_run_config(config)
    return config


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="deli",
        epilog="deli workspace --help · projects, schedules, reports and integrations",
        description="Lightweight load execution engine. Speed and performance first. "
        "Postman Collection v2.1, async HTTP/2, minimal overhead.",
    )
    parser.add_argument(
        "-c",
        "--collection",
        help="Path to Postman Collection v2.1 JSON file (target mode; mutually exclusive with -j/-m)",
    )
    parser.add_argument(
        "-j",
        "--jmeter",
        dest="jmeter_path",
        metavar="PATH",
        help="Path to Apache JMeter JMX file (target mode; mutually exclusive with -c/-m)",
    )
    parser.add_argument(
        "-f",
        "--config",
        default=None,
        help="Path to YAML config (optional: use --users, --duration, etc. without -f)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output path for HTML report (default: report.html, or stress_report.html with --stress)",
    )
    parser.add_argument(
        "--junit",
        metavar="PATH",
        dest="junit_path",
        help="Also write JUnit XML report to PATH (for CI)",
    )
    parser.add_argument(
        "--json",
        metavar="PATH",
        dest="json_path",
        help="Also write JSON report to PATH (machine-readable metrics)",
    )
    parser.add_argument(
        "-e",
        "--env",
        action="append",
        metavar="KEY=VALUE|PATH",
        help="Environment variable override for collection (KEY=VALUE; can be repeated). "
        "A JSON path is treated as --environment PATH for compatibility. Only with -c.",
    )
    parser.add_argument(
        "-E",
        "--environment",
        "--env-file",
        dest="environment_path",
        metavar="PATH",
        help="Path to Postman Environment JSON file. Used with -c; -e overrides its values.",
    )
    parser.add_argument(
        "-m",
        "--manual-url",
        "--url",
        metavar="URL",
        dest="manual_url",
        help="Manual target URL: load test this URL only (target mode; mutually exclusive with -c/-j).",
    )
    parser.add_argument(
        "--url-file",
        type=Path,
        metavar="PATH",
        help="UTF-8 text file, one HTTP(S) URL per line. All targets share request settings.",
    )
    parser.add_argument(
        "-s",
        "--stress",
        action="store_true",
        dest="stress",
        help="Run stress test mode (separate config, ramp until threshold exceeded). Use -f for stress config.",
    )
    parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Exit 2 after writing reports if load requests fail, SLA limits are exceeded or no data is recorded.",
    )
    parser.add_argument(
        "--no-live",
        action="store_true",
        help="Disable live Rich dashboard (headless mode)",
    )
    parser.add_argument(
        "--test-mode",
        "--smoke-test",
        action="store_true",
        dest="test_mode",
        help="Read collection/environment and run a 5-user one-iteration verification test.",
    )
    # Config overrides (override values from -f YAML when provided)
    parser.add_argument(
        "--users", type=int, default=None, help="Override config: number of virtual users"
    )
    parser.add_argument(
        "--duration",
        dest="duration_seconds",
        type=float,
        default=None,
        metavar="SEC",
        help="Override config: test duration in seconds",
    )
    parser.add_argument(
        "--ramp-up",
        type=float,
        default=None,
        metavar="SEC",
        dest="ramp_up_seconds",
        help="Override config: ramp-up time in seconds",
    )
    parser.add_argument(
        "--scenario",
        choices=[scenario.value for scenario in LoadScenario],
        default=None,
        help="Override config: load scenario",
    )
    parser.add_argument(
        "--think-time",
        type=float,
        default=None,
        metavar="MS",
        dest="think_time_ms",
        help="Override config: think time between requests (ms)",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=None,
        help="Override config: iterations per user (0 = run for duration)",
    )
    parser.add_argument(
        "--spike-users",
        type=int,
        default=None,
        metavar="N",
        dest="spike_users",
        help="Override config: extra users during spike (spike scenario)",
    )
    parser.add_argument(
        "--spike-duration",
        type=float,
        default=None,
        metavar="SEC",
        dest="spike_duration_seconds",
        help="Override config: spike duration in seconds (spike scenario)",
    )
    parser.add_argument(
        "--sla-p95",
        type=float,
        default=None,
        metavar="MS",
        dest="sla_p95_ms",
        help="Override config: SLA P95 latency (ms)",
    )
    parser.add_argument(
        "--sla-p99",
        type=float,
        default=None,
        metavar="MS",
        dest="sla_p99_ms",
        help="Override config: SLA P99 latency (ms)",
    )
    parser.add_argument(
        "--sla-error-rate",
        type=float,
        default=None,
        metavar="PCT",
        dest="sla_error_rate_pct",
        help="Override config: SLA max error rate (%%)",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"deli {__version__}",
    )
    parser.add_argument(
        "--webgui", action="store_true", help="Open the local test and report portal in a browser"
    )
    parser.add_argument("--rps", type=float, help="Target total requests per second")
    parser.add_argument("--step-seconds", type=float, help="Duration of a step or half wave")
    parser.add_argument("--step-users", type=int, help="Users added per step")
    parser.add_argument("--stages", help="Custom seconds:users pairs, e.g. 10:1,30:5,10:1")
    parser.add_argument("--notify", help="Comma-separated channels: slack,teams,email")
    add_http_flags(parser)
    return parser


def main() -> int:
    if sys.argv[1:2] == ["workspace"]:
        from .workspace_cli import workspace_main

        return workspace_main(sys.argv[2:])
    parser = _build_parser()
    args = parser.parse_args()
    if args.webgui:
        if len(sys.argv) != 2:
            parser.error("Use --webgui alone and configure the test in the browser")
        from .webgui import serve

        return serve()

    try:
        if args.url_file:
            if args.manual_url is not None or args.collection or args.jmeter_path:
                raise ValueError("Use --url-file without --url, --collection or --jmeter")
            args.manual_url = parse_url_list(args.url_file.read_text(encoding="utf-8-sig"))
        http = HttpOptions(args)
        integrations = Session(args)
    except (ValueError, OSError, csv.Error, DeliRunnerError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    token = options.set(http)
    session_token = session.set(integrations)
    try:
        return _execute(args)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except DeliError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception:
        logger.exception("Unexpected error")
        print("Error: An unexpected error occurred. Check logs for details.", file=sys.stderr)
        return 1
    finally:
        options.reset(token)
        session.reset(session_token)
        integrations.close()


def _validate_output_paths(
    args: argparse.Namespace, output_path: str, environment_path: Path | None
) -> None:
    # Validate resolved output names before running any HTTP requests.
    html = _resolve_report_path(output_path)
    outputs = [html] + [Path(v) for v in (args.json_path, args.junit_path) if v]
    if not args.stress:
        outputs.append(html.with_name(html.stem + RAW_DATA_JSON_SUFFIX))
    inputs = [
        args.config,
        environment_path,
        args.collection,
        args.jmeter_path,
        args.data_file,
        args.url_file,
    ]
    paths = {path.resolve() for path in outputs}
    if len(paths) != len(outputs) or any(v and Path(v).resolve() in paths for v in inputs):
        raise ValueError("report outputs must use distinct paths separate from input files")


def _execute(args: argparse.Namespace) -> int:
    config_path = Path(args.config) if args.config else None
    environment_path = Path(args.environment_path) if args.environment_path else None
    env_args, environment_path = _normalize_environment_args(args.env, environment_path)
    env_override = _parse_env_args(env_args) or None

    targets = sum(bool(v) for v in (args.collection, args.jmeter_path, args.manual_url))
    if targets > 1:
        raise ValueError("use only one target: -c/--collection, -j/--jmeter, or -m/--manual-url")
    if environment_path is not None and not args.collection:
        raise ValueError("--environment requires -c/--collection")
    if args.test_mode and args.stress:
        raise ValueError("--test-mode cannot be combined with --stress")

    default_report = DEFAULT_LOAD_REPORT
    if args.test_mode:
        default_report = DEFAULT_TEST_REPORT
    elif args.stress:
        default_report = DEFAULT_STRESS_REPORT
    reports = _ReportOptions(
        report_path=args.output or default_report,
        live=not args.no_live,
        junit_path=args.junit_path,
        json_path=args.json_path,
    )
    _validate_output_paths(args, reports["report_path"], environment_path)

    if args.test_mode:
        if args.jmeter_path:
            check = run_jmeter_test_mode(
                jmeter_path=Path(args.jmeter_path), env_override=env_override, **reports
            )
        elif args.collection:
            check = run_postman_test_mode(
                collection_path=Path(args.collection),
                env_override=env_override,
                environment_path=environment_path,
                **reports,
            )
        else:
            raise ValueError("--test-mode requires -c/--collection or -j/--jmeter")
        _run_async(check)
        return 0

    if args.stress:
        if config_path is None:
            raise ValueError("stress mode requires -f/--config (stress config YAML)")
        return _run_stress(args, config_path, env_override, environment_path, reports)

    if not targets:
        raise ValueError("-c/--collection or -j/--jmeter required when not using -m/--manual-url")
    return _run_load(args, config_path, env_override, environment_path, reports)


def _run_stress(
    args: argparse.Namespace,
    config_path: Path,
    env_override: dict[str, str] | None,
    environment_path: Path | None,
    reports: _ReportOptions,
) -> int:
    config = load_stress_config(config_path)
    if args.manual_url:
        requests = build_manual_requests(args.manual_url)
        collection_name = manual_report_name(args.manual_url)
    elif args.collection:
        collection = Path(args.collection)
        requests = load_collection(
            collection, env_override=env_override, environment_path=environment_path
        )
        requests = order_requests_for_runtime_dependencies(requests)
        collection_name = collection.stem
    elif args.jmeter_path:
        jmeter_path = Path(args.jmeter_path)
        requests = load_jmx(jmeter_path, env_override=env_override)
        collection_name = jmeter_path.stem
    else:
        raise ValueError(
            "stress mode requires -c/--collection, -j/--jmeter, or -m/--manual-url for target"
        )
    if not requests:
        raise ValueError("no requests to run for stress test")

    result = _run_async(
        run_stress_test(
            requests=requests, config=config, collection_name=collection_name, **reports
        )
    )
    if args.fail_on_error and not result.passed:
        print("Stress check failed. See the report for details.", file=sys.stderr)
        return 2
    return 0


def _run_load(
    args: argparse.Namespace,
    config_path: Path | None,
    env_override: dict[str, str] | None,
    environment_path: Path | None,
    reports: _ReportOptions,
) -> int:
    config = _build_load_config(args, config_path, env_override)
    if args.manual_url:
        run = run_manual_test(
            manual_url=args.manual_url, config_path=config_path, config_override=config, **reports
        )
    elif args.jmeter_path:
        run = run_jmeter_test(
            jmeter_path=Path(args.jmeter_path),
            env_override=env_override,
            config_path=config_path,
            config_override=config,
            **reports,
        )
    else:
        run = run_test(
            collection_path=Path(args.collection),
            env_override=env_override,
            environment_path=environment_path,
            config_path=config_path,
            config_override=config,
            **reports,
        )
    agg = _run_async(run)
    if args.fail_on_error and (
        not agg.total_requests or agg.failed_requests or sla_violations(agg, config)
    ):
        print("Load check failed. See the report for details.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

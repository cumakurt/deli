"""Unit tests for CLI (_parse_env_args, main exit codes)."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from deli.cli import _parse_env_args, main


def test_parse_env_args_empty() -> None:
    assert _parse_env_args(None) == {}
    assert _parse_env_args([]) == {}


def test_parse_env_args_single() -> None:
    assert _parse_env_args(["key=value"]) == {"key": "value"}


def test_parse_env_args_multiple() -> None:
    out = _parse_env_args(["a=1", "b=2", "base_url=https://api.example.com"])
    assert out == {"a": "1", "b": "2", "base_url": "https://api.example.com"}


def test_parse_env_args_no_equals_ignored() -> None:
    out = _parse_env_args(["novalue", "key=val"])
    assert out == {"key": "val"}


def test_parse_env_args_strips() -> None:
    out = _parse_env_args(["  key  =  value  "])
    assert out == {"key": "value"}


def test_main_version_exits_zero() -> None:
    with patch.object(sys, "argv", ["deli", "--version"]):
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 0


def test_main_missing_config_exits_one() -> None:
    with patch.object(sys, "argv", ["deli", "-f", "/nonexistent/config.yaml"]):
        code = main()
        assert code == 1


def test_main_help_exits_zero() -> None:
    with patch.object(sys, "argv", ["deli", "--help"]):
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 0


def test_main_stress_mode_requires_target(tmp_path: Path) -> None:
    config = tmp_path / "stress.yaml"
    config.write_text(
        "sla_p95_ms: 500\nsla_p99_ms: 1000\nsla_error_rate_pct: 1\n"
        "initial_users: 5\nstep_users: 5\nstep_interval_seconds: 30\nmax_users: 100\n"
    )
    with patch.object(sys, "argv", ["deli", "-s", "-f", str(config)]):
        code = main()
        assert code == 1


def test_main_postman_mode_requires_collection(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("users: 5\nduration_seconds: 10\nscenario: constant\n")
    with patch.object(sys, "argv", ["deli", "-f", str(config)]):
        code = main()
        assert code == 1


def test_main_environment_requires_collection(tmp_path: Path) -> None:
    env = tmp_path / "environment.json"
    env.write_text('{"values": []}')
    with patch.object(sys, "argv", ["deli", "-m", "https://example.com", "-E", str(env)]):
        code = main()
        assert code == 1


def test_main_test_mode_requires_collection() -> None:
    with patch.object(sys, "argv", ["deli", "--test-mode"]):
        code = main()
        assert code == 1


def test_main_test_mode_invokes_runner(tmp_path: Path) -> None:
    collection = tmp_path / "collection.json"
    collection.write_text('{"info": {}, "item": []}')
    sentinel = object()
    with patch.object(sys, "argv", ["deli", "--test-mode", "-c", str(collection), "--no-live"]):
        with patch("deli.cli.run_postman_test_mode", new=Mock(return_value=sentinel)) as run_mode:
            with patch("deli.cli._run_async", return_value=None) as run_async:
                code = main()

    assert code == 0
    run_async.assert_called_once_with(sentinel)
    run_mode.assert_called_once()


def test_main_test_mode_accepts_env_file_with_short_e(tmp_path: Path) -> None:
    collection = tmp_path / "collection.json"
    collection.write_text('{"info": {}, "item": []}')
    environment = tmp_path / "environment.json"
    environment.write_text('{"values": []}')
    sentinel = object()
    with patch.object(
        sys,
        "argv",
        ["deli", "--test-mode", "-c", str(collection), "-e", str(environment), "--no-live"],
    ):
        with patch("deli.cli.run_postman_test_mode", new=Mock(return_value=sentinel)) as run_mode:
            with patch("deli.cli._run_async", return_value=None) as run_async:
                code = main()

    assert code == 0
    run_async.assert_called_once_with(sentinel)
    _, kwargs = run_mode.call_args
    assert kwargs["environment_path"] == environment
    assert kwargs["env_override"] is None


def test_main_test_mode_invokes_jmeter_runner(tmp_path: Path) -> None:
    jmx = tmp_path / "plan.jmx"
    jmx.write_text("<jmeterTestPlan><hashTree/></jmeterTestPlan>")
    sentinel = object()
    with patch.object(sys, "argv", ["deli", "--test-mode", "-j", str(jmx), "--no-live"]):
        with patch("deli.cli.run_jmeter_test_mode", new=Mock(return_value=sentinel)) as run_mode:
            with patch("deli.cli._run_async", return_value=None) as run_async:
                code = main()

    assert code == 0
    run_async.assert_called_once_with(sentinel)
    _, kwargs = run_mode.call_args
    assert kwargs["jmeter_path"] == jmx


def test_main_rejects_multiple_targets(tmp_path: Path) -> None:
    collection = tmp_path / "collection.json"
    collection.write_text('{"info": {}, "item": []}')
    jmx = tmp_path / "plan.jmx"
    jmx.write_text("<jmeterTestPlan><hashTree/></jmeterTestPlan>")
    with patch.object(sys, "argv", ["deli", "-c", str(collection), "-j", str(jmx)]):
        code = main()

    assert code == 1


@pytest.mark.parametrize(
    ("target", "runner"),
    [
        (["-m", "https://example.test"], "run_manual_test"),
        (["-j", "plan.jmx"], "run_jmeter_test"),
        (["-c", "collection.json"], "run_test"),
    ],
)
def test_load_overrides_and_reports_are_consistent(tmp_path: Path, target, runner) -> None:
    config = tmp_path / "load.yaml"
    config.write_text(
        "users: 7\nramp_up_seconds: 5\niterations: 4\nthink_time_ms: 50\nsla_p95_ms: 25\n"
    )
    argv = [
        "deli",
        *target,
        "-f",
        str(config),
        "--duration",
        "15",
        "--ramp-up",
        "0",
        "--iterations",
        "0",
        "--think-time",
        "0",
        "--scenario",
        "spike",
        "--spike-users",
        "2",
        "--spike-duration",
        "3",
        "--sla-error-rate",
        "0",
        "--no-live",
        "--json",
        "run.json",
        "--junit",
        "run.xml",
    ]
    with (
        patch.object(sys, "argv", argv),
        patch(f"deli.cli.{runner}") as run,
        patch("deli.cli.load_jmx_run_config") as load_jmx_config,
    ):
        assert main() == 0

    load_jmx_config.assert_not_called()
    kwargs = run.await_args.kwargs
    merged = kwargs["config_override"]
    assert merged.users == 7 and merged.sla_p95_ms == 25
    assert merged.duration_seconds == 15
    assert merged.ramp_up_seconds == merged.iterations == merged.think_time_ms == 0
    assert merged.sla_error_rate_pct == 0
    assert merged.scenario.value == "spike"
    assert merged.spike_users == 2 and merged.spike_duration_seconds == 3
    assert kwargs["live"] is False
    assert kwargs["json_path"] == "run.json" and kwargs["junit_path"] == "run.xml"


def test_load_uses_jmx_defaults_with_explicit_overrides(tmp_path: Path) -> None:
    jmx = tmp_path / "plan.jmx"
    jmx.write_text(
        "<jmeterTestPlan><ThreadGroup>"
        '<stringProp name="ThreadGroup.num_threads">${N}</stringProp>'
        '<stringProp name="ThreadGroup.ramp_time">2</stringProp>'
        "</ThreadGroup></jmeterTestPlan>"
    )
    argv = ["deli", "-j", str(jmx), "-e", "N=3", "--duration", "15"]
    with patch.object(sys, "argv", argv), patch("deli.cli.run_jmeter_test") as run:
        assert main() == 0

    config = run.await_args.kwargs["config_override"]
    assert (config.users, config.ramp_up_seconds, config.duration_seconds) == (3, 2, 15)


def test_load_rejects_invalid_override_before_execution() -> None:
    argv = ["deli", "-m", "https://example.test", "--users", "0"]
    with patch.object(sys, "argv", argv), patch("deli.cli.run_manual_test") as run:
        assert main() == 1
    run.assert_not_called()

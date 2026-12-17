"""Offline integration checks for request settings, profiles and local history."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from deli.analysis import compare
from deli.config import validate_run_config
from deli.engine import run_worker
from deli.exceptions import DeliConfigError
from deli.http_options import HttpOptions, add_http_flags, options
from deli.integrations import send
from deli.manual import build_manual_requests
from deli.models import LoadScenario, RunConfig
from deli.scenarios import expected_active_users, run_scenario
from deli.webgui import Portal
from deli.workspace import Workspace
from deli.workspace_cli import workspace_main


def http(*flags):
    parser = argparse.ArgumentParser()
    add_http_flags(parser)
    args = parser.parse_args(flags)
    args.jmeter_path = None
    args.manual_url = "http://localhost/products/{{id}}"
    return HttpOptions(args)


def test_data_and_assertions(tmp_path):
    data = tmp_path / "d.csv"
    data.write_text("id,name\n12,Alice\n13,Sam\n")
    policy = http(
        "--method",
        "PATCH",
        "--query",
        "q={{name}}",
        "--header",
        "X-Name: {{name}}",
        "--body",
        '{"id":{{id}}}',
        "--auth",
        "bearer",
        "--auth-secret",
        "example",
        "--data-file",
        str(data),
        "--expect-status",
        "201",
        "--expect-text",
        "items",
        "--expect-json",
        "items.0.ok=true",
    )
    seen = []

    def respond(request):
        seen.append(request)
        return httpx.Response(201, json={"items": [{"ok": len(seen) == 1}]})

    async def run():
        options.set(policy)
        req = build_manual_requests(policy.args.manual_url)
        queue = asyncio.Queue()
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            await run_worker(client, req, 0, queue, asyncio.Event(), 2)
        assert queue.get_nowait().success
        failed = queue.get_nowait()
        assert not failed.success and failed.error == "JSON value mismatch"
        assert failed.url == policy.args.manual_url

    asyncio.run(run())
    assert [str(r.url) for r in seen] == [
        "http://localhost/products/12?q=Alice",
        "http://localhost/products/13?q=Sam",
    ]
    assert seen[0].method == "PATCH" and seen[0].headers["X-Name"] == "Alice"
    assert seen[0].headers["Authorization"] == "Bearer example"
    assert json.loads(seen[1].content) == {"id": 13}
    data.write_text('[{"x":1},{"x":2}]')
    stream = http("--data-file", str(data)).rows
    assert [next(stream)["x"] for i in range(3)] == ["1", "2", "1"]


def test_auth(monkeypatch):
    monkeypatch.setenv("DELI_SECRET_TEST", "p")
    basic = http("--auth", "basic", "--auth-user", "u", "--secret-env", "DELI_SECRET_TEST")
    assert asyncio.run(basic.authorize({})) == {"Authorization": "Basic dTpw"}
    api = http("--auth", "api-key", "--auth-secret", "example")
    assert asyncio.run(api.authorize({})) == {"X-API-Key": "example"}
    oauth = http(
        "--auth",
        "oauth2",
        "--auth-secret",
        "fake",
        "--auth-user",
        "client",
        "--token-url",
        "https://example.test/oauth",
    )
    res = httpx.Response(
        200,
        json={"access_token": "fake", "expires_in": 50},
        request=httpx.Request("POST", "https://example.test/oauth"),
    )

    async def get_tokens():
        with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=res)) as post:
            responses = await asyncio.gather(*[oauth.authorize({}) for _ in range(3)])
            assert responses == [{"Authorization": "Bearer fake"}] * 3
            assert post.await_count == 1

    asyncio.run(get_tokens())


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("step", [2, 4, 6, 8, 8]),
        ("wave", [1, 8, 1, 8, 1]),
        ("soak", [8] * 5),
        ("recovery", [1, 8, 8, 1, 1]),
        ("custom", [2, 6, 6, 1, 0]),
    ],
)
def test_profile(kind, expected):
    config = RunConfig(
        8, 0, 8, 0, 0, LoadScenario(kind), step_users=2, step_seconds=2, stages="2:2,4:6,2:1"
    )
    validate_run_config(config)
    assert [expected_active_users(config, i) for i in (0, 2, 4, 6, 8)] == expected


def test_rate_limit_and_cancel():
    config = RunConfig(3, 0, 0.32, 0, 0, LoadScenario.RPS, rps=10)

    def response(req):
        return httpx.Response(200)

    async def run():
        queue = asyncio.Queue()
        client = httpx.AsyncClient(transport=httpx.MockTransport(response))
        with patch("deli.scenarios.create_client", new=AsyncMock(return_value=client)):
            await asyncio.wait_for(
                run_scenario(config, build_manual_requests("http://localhost/test"), queue), 2
            )
        count = 0
        while not queue.empty():
            if queue.get_nowait():
                count += 1
        assert 2 <= count <= 4

    asyncio.run(run())
    config.scenario = LoadScenario.CUSTOM
    config.stages = "inf:2"
    with pytest.raises(DeliConfigError):
        validate_run_config(config)


@pytest.mark.skipif(not hasattr(os, "geteuid"), reason="POSIX file ownership")
def test_inaccessible_workspace_keeps_foreign_database_intact(tmp_path, monkeypatch):
    original = tmp_path / "workspace.sqlite3"
    original.write_bytes(b"private")
    touch = Path.touch
    stat = Path.stat

    def check_touch(path, *args, **kwargs):
        if path == original:
            raise PermissionError
        return touch(path, *args, **kwargs)

    def foreign_stat(path, *args, **kwargs):
        info = stat(path, *args, **kwargs)
        if path == original:
            return os.stat_result((*info[:4], os.geteuid() + 1, *info[5:]))
        return info

    monkeypatch.setattr(Path, "touch", check_touch)
    with pytest.raises(PermissionError):
        Workspace(tmp_path)
    monkeypatch.setattr(Path, "stat", foreign_stat)
    db = Workspace(tmp_path)
    assert db.path == tmp_path / f"workspace-{os.geteuid()}.sqlite3"
    db.change("save", dict(name="local", form={"users": "1"}))
    assert Workspace(tmp_path).get("local") == {"users": "1"}
    assert original.read_bytes() == b"private"


def test_saved_projects_jobs_and_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("DELI_WORKSPACE", str(tmp_path))
    db = Workspace(tmp_path)
    form = dict(mode="load", source="url", url="http://localhost/demo")
    with pytest.raises(ValueError):
        db.change("save", dict(name="a", form=dict(form, **{"auth-secret": "password"})))
    db.change("save", dict(name="a", form=form))
    now = time.time()
    db.change("schedule", dict(name="a", due=now + 60, period=3600))
    assert db.claim(now) is None
    assert db.claim(now + 70)[2] == form
    assert not db.claim(now + 75)
    db.change("save", dict(name="a", form=dict(form, users="2"), overwrite=True))
    assert not db.state()["jobs"]
    assert Workspace(tmp_path).get("a")["users"] == "2"
    assert workspace_main(["project", "a"]) == 0
    assert workspace_main(["remove-project", "a"]) == 0
    assert not db.state()["projects"]


def test_history_delete_is_scoped_and_persistent(tmp_path):
    key = "load-" + "a" * 32
    directory = tmp_path / key
    directory.mkdir()
    for filename in ("report.html", "report_raw.json", "report.xml", "other.txt"):
        (directory / filename).write_text("test")
    data = dict(collection_name="local", passed=True, total_requests=4)
    (directory / "report.json").write_text(json.dumps(data))
    portal = Portal(tmp_path)
    assert portal.summary(key) == data
    with pytest.raises(ValueError):
        portal.delete("../")
    portal.action("delete", {"id": key})
    assert not portal.history and not portal.files
    assert not Portal(tmp_path).history
    assert [p.name for p in directory.iterdir()] == ["other.txt"]
    assert compare(data, dict(data, total_requests=6))["total_requests"]["percent"] == 50


def test_notifications_are_aggregate_only(monkeypatch):
    summary = {"passed": True, "total_requests": 10, "collection_name": "private"}
    for key in ("SLACK_URL", "TEAMS_URL", "SMTP_HOST", "SMTP_FROM", "SMTP_TO"):
        monkeypatch.setenv("DELI_" + key, "example.test")
    with patch("deli.integrations.httpx.post") as post:
        for channel in ("slack", "teams"):
            send(channel, summary)
            assert "private" not in str(post.call_args)
            assert "PASS" in str(post.call_args)
    with patch("deli.integrations.smtplib.SMTP") as smtp:
        send("email", summary)
        mail = smtp.return_value.__enter__.return_value
        mail.starttls.assert_called_once()
        mail.send_message.assert_called_once()


def test_file_mode_with_data_and_stress(tmp_path, monkeypatch):
    import sys

    from deli.cli import main

    targets = tmp_path / "targets.txt"
    targets.write_text("http://localhost/one/{{id}}\nhttp://127.0.0.1/two/{{id}}")
    data = tmp_path / "data.csv"
    data.write_text("id\n42\n")
    report = tmp_path / "report.html"
    argv = [
        "deli",
        "--url-file",
        str(targets),
        "--no-live",
        "--users",
        "1",
        "--iterations",
        "1",
        "--data-file",
        str(data),
        "--method",
        "PUT",
        "-o",
        str(report),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    seen = []

    async def fake(client, method, url, **kwargs):
        seen.append((method, url))
        return httpx.Response(200)

    with patch.object(httpx.AsyncClient, "request", fake):
        assert main() == 0
        assert seen == [("PUT", "http://localhost/one/42"), ("PUT", "http://127.0.0.1/two/42")]
        assert "2 URL" in report.read_text()
        config = tmp_path / "stress.yaml"
        config.write_text(
            "initial_users: 1\nmax_users: 1\nstep_interval_seconds: 0.25\nthink_time_ms: 30"
        )
        seen.clear()
        monkeypatch.setattr(sys, "argv", argv + ["--stress", "-f", str(config)])
        assert main() == 0
        assert [url.split("/")[-2] for _, url in seen[:2]] == ["one", "two"]
    monkeypatch.setattr(sys, "argv", argv + ["--url", "http://localhost"])
    assert main() == 1
    monkeypatch.setattr(sys, "argv", argv + ["--json", str(targets)])
    assert main() == 1

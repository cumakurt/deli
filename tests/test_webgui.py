"""Portal round trips use only the portal's own loopback demo endpoint."""

import json
import sys
import threading
from unittest.mock import patch

import httpx
import pytest

from deli import cli
from deli.webgui import Portal, Server, arguments


@pytest.fixture
def server(tmp_path):
    with Server(tmp_path / "reports") as app:
        thread = threading.Thread(target=app.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            yield app
        finally:
            app.shutdown()
            app.portal.stop("", closing=True)
            thread.join()


@pytest.fixture
def browser(server):
    url = "http://" + server.host
    with httpx.Client(
        base_url=url, trust_env=False, headers={"Origin": url, "X-Deli": server.token}
    ) as client:
        yield client


def test_cli_opens_portal(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["deli", "--webgui"])
    with patch("deli.webgui.serve", return_value=0) as serve:
        assert cli.main() == 0
        serve.assert_called_once()


def test_cli_url_without_files(server, tmp_path, monkeypatch):
    report = tmp_path / "test.html"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "deli",
            "--url",
            "http://" + server.host + "/demo",
            "--users",
            "1",
            "--iterations",
            "1",
            "--fail-on-error",
            "--no-live",
            "-o",
            str(report),
        ],
    )
    assert cli.main() == 0
    assert report.is_file()


def test_language_controls(browser):
    page = browser.get("/").text
    for lang, name in (("tr", "Türkçe"), ("en", "English")):
        assert f'<button lang="{lang}" title="{name}"' in page
        assert f'class="flag flag-{lang}"' in page
    assert 'data-en="Start test">Testi başlat' in page
    assert 'data-en="Live metrics">Canlı ölçümler' in page


def test_access_controls(server, browser):
    assert server.token in browser.get("/").text
    assert browser.get("/", headers={"Host": "other.invalid"}).status_code == 403
    assert browser.get("/api/state", headers={"X-Deli": ""}).status_code != 200
    for header in [{"Origin": "https://other.invalid"}, {"X-Deli": "wrong"}]:
        assert browser.post("/api/start", headers=header, json={}).status_code == 403
    assert browser.get("/reports/not-a-test/report.html").status_code == 404
    assert (
        browser.post(
            "/api/start", json={"mode": "load", "source": "url", "url": "file:///etc/hosts"}
        ).status_code
        == 400
    )
    assert server.portal.process is None


def test_form_is_not_an_arbitrary_cli(tmp_path):
    data = dict(
        source="collection",
        mode="load",
        collection="{}",
        env="x=1\ny=2",
        config="users: 3",
        users="2",
        output="/untrusted",
        duration="--webgui",
    )
    args = arguments(data, tmp_path, tmp_path)
    assert "--users=2" in args and "--env=y=2" in args
    assert "--webgui" not in args
    assert not any("/untrusted" in arg for arg in args)
    assert (tmp_path / "config.yaml").read_text() == "users: 3"
    with pytest.raises(ValueError):
        arguments(dict(data, env="/untrusted.json"), tmp_path, tmp_path)


@pytest.mark.parametrize(
    "mode,source",
    [("load", "url"), ("stress", "url"), ("smoke", "collection"), ("smoke", "jmeter")],
)
def test_portal_workflow(server, browser, mode, source):
    url = "http://" + server.host + "/demo"
    data = dict(mode=mode, source=source, url=url, users="1", iterations="1", fail="on")
    if mode == "stress":
        data["config"] = (
            "initial_users: 1\nmax_users: 1\nstep_interval_seconds: 0.4\nthink_time_ms: 100"
        )
    if source == "collection":
        data["collection"] = json.dumps(
            {
                "info": {"name": "demo"},
                "item": [{"name": "ping", "request": {"method": "GET", "url": "{{target}}"}}],
            }
        )
        data["env"] = "target=" + url
    if source == "jmeter":
        data["jmeter"] = f"""<jmeterTestPlan><hashTree><TestPlan/><hashTree>
        <ThreadGroup/><hashTree><HTTPSamplerProxy testname="ping">
        <stringProp name="HTTPSampler.protocol">http</stringProp>
        <stringProp name="HTTPSampler.domain">127.0.0.1</stringProp>
        <stringProp name="HTTPSampler.port">{server.server_port}</stringProp>
        <stringProp name="HTTPSampler.path">/demo</stringProp>
        <stringProp name="HTTPSampler.method">GET</stringProp>
        </HTTPSamplerProxy><hashTree/></hashTree></hashTree></hashTree></jmeterTestPlan>"""
    response = browser.post("/api/start", json=data)
    assert response.status_code == 200
    server.portal.thread.join(15)
    state = browser.get("/api/state").json()
    assert state["status"] == "done", state["log"]
    row = state["history"][0]
    assert row["passed"] and row["total"] == state["points"][-1]["total"] > 0
    assert row["mode"] == mode
    assert ("report_raw.json" in row["files"]) == (mode != "stress")
    assert Portal(server.portal.root).history == [row]
    for name in ["report.json", "report.xml", "report.html", "report.html?lang=en"]:
        file = browser.get(f"/reports/{row['id']}/{name}")
        assert file.is_success and file.content
        assert "sandbox" in file.headers["Content-Security-Policy"]


def test_stop_only_active_run(server, browser):
    data = dict(
        source="url",
        mode="load",
        url="http://" + server.host + "/demo",
        users="1",
        duration="30",
        **{"think-time": "100"},
    )
    key = browser.post("/api/start", json=data).json()["current"]
    assert browser.post("/api/start", json=data).status_code == 400
    assert browser.post("/api/stop", json={"id": "old"}).json()["status"] == "running"
    browser.post("/api/stop", json={"id": key})
    server.portal.thread.join(10)
    assert browser.get("/api/state").json()["status"] == "stopped"


def test_schedule_run_compare_delete(server, browser):
    import time

    data = dict(
        source="url",
        mode="load",
        url="http://" + server.host + "/demo",
        users="1",
        iterations="1",
        method="POST",
        body='{"n":1}',
        query="x=1",
        **{"expect-json": 'ok=true\nmethod="POST"'},
    )
    project = {"name": "scheduled"}
    assert browser.post("/api/save", json={**project, "form": data}).is_success
    assert browser.post("/api/schedule", json={**project, "due": time.time() + 0.25}).is_success
    deadline = time.monotonic() + 6
    while not server.portal.thread and time.monotonic() < deadline:
        time.sleep(0.05)
    server.portal.thread.join(8)
    state = browser.get("/api/state").json()
    assert state["jobs"][0]["status"] == "done", state["log"]
    first = state["history"][0]
    assert first["passed"] and first["project"] == "scheduled"
    assert browser.post("/api/run", json=project).is_success
    server.portal.thread.join(8)
    last = browser.get("/api/state").json()["history"][0]
    assert (
        browser.post("/api/compare", json={"before": first["id"], "after": last["id"]}).json()[
            "total_requests"
        ]["delta"]
        == 0
    )
    response = browser.post("/api/delete", json={"id": first["id"]})
    assert response.json()["history"] == [last]
    assert browser.get(f"/reports/{first['id']}/report.html").status_code == 404
    assert browser.post("/api/project", json=project).json() == data
    assert browser.post("/api/delete", json={"id": "../"}).status_code == 400


def test_url_list_workflow(server, browser):
    base = "http://" + server.host + "/demo"
    targets = f"# targets\n{base}?a=1\n{base}?a=2"
    form = {
        "source": "url",
        "mode": "load",
        "targets": targets,
        "method": "POST",
        "iterations": "1",
        "users": "2",
        "expect-json": 'method="POST"',
    }
    assert browser.post("/api/targets", json=form).json() == {"count": 2, "hosts": 1}
    invalid = browser.post("/api/start", json=dict(form, targets=targets + "\nftp://invalid"))
    assert invalid.status_code == 400 and "lines: 4" in invalid.json()["error"]
    assert server.portal.process is None
    assert browser.post("/api/start", json=form).is_success
    server.portal.thread.join(8)
    state = browser.get("/api/state").json()
    assert state["status"] == "done", state["log"]
    assert state["history"][0]["total"] == 4
    assert state["history"][0]["passed"]

"""Exercise a built image with no system Python or access to real user data."""

import json
import os
import re
import select
import shutil
import signal
import subprocess
import time
from pathlib import Path

import httpx
import pytest


@pytest.mark.skipif(not os.getenv("DELI_TEST_APPIMAGE"), reason="Set DELI_TEST_APPIMAGE to a build")
def test_portable_image(tmp_path):
    image = tmp_path / "portable deli.AppImage"
    shutil.copy(Path(os.environ["DELI_TEST_APPIMAGE"]), image)
    # A local module must not shadow the packaged CLI or the portal's worker.
    (tmp_path / "deli.py").write_text("raise RuntimeError('wrong module')")
    env = {"HOME": str(tmp_path), "PATH": "/nonexistent", "PYTHONPATH": str(tmp_path)}
    with subprocess.Popen(
        [image], cwd=tmp_path, env=env, stdout=subprocess.PIPE, text=True, start_new_session=True
    ) as app:
        try:
            assert select.select([app.stdout], [], [], 20)[0], "Portal did not start"
            url = re.search(r"http://127\.0\.0\.1:\d+", app.stdout.readline()).group()
            with httpx.Client(base_url=url, trust_env=False) as client:
                page = client.get("/").raise_for_status().text
                token = re.search(r'<meta name="deli" content="([^"]+)"', page)[1]
                client.headers.update({"Origin": url, "X-Deli": token})
                for asset in ("/portal.js", "/studio.js", "/portal.css"):
                    assert client.get(asset).raise_for_status().content
                form = dict(
                    mode="load",
                    source="url",
                    users="1",
                    iterations="1",
                    targets=f"{url}/demo?a\n{url}/demo?b",
                )
                client.post("/api/start", json=form).raise_for_status()
                deadline = time.monotonic() + 15
                while True:
                    state = client.get("/api/state").raise_for_status().json()
                    if state["status"] != "running" or time.monotonic() > deadline:
                        break
                    time.sleep(0.1)
                assert state["status"] == "done", state["log"]
                row = state["history"][0]
                assert row["passed"] and row["total"] == 2
                assert set(row["files"]) == {
                    "report.html",
                    "report.xml",
                    "report.json",
                    "report_raw.json",
                }
                for name in row["files"]:
                    assert client.get(f"/reports/{row['id']}/{name}").raise_for_status().content
        finally:
            if app.poll() is None:
                os.killpg(app.pid, signal.SIGINT)
                try:
                    app.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(app.pid, signal.SIGKILL)
                    raise
    result = subprocess.run(
        [image, "workspace", "history"],
        cwd=tmp_path,
        env=env,
        stdout=subprocess.PIPE,
        check=True,
        timeout=20,
    )
    assert json.loads(result.stdout) == [row]
    assert (tmp_path / ".local/share/deli/webgui/workspace.sqlite3").is_file()

"""Local, single-run browser console for deli."""

from __future__ import annotations

import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import orjson
from jinja2 import Environment, PackageLoader

from . import __version__
from .analysis import compare
from .exceptions import DeliError
from .integrations import available
from .manual import parse_url_list, validate_url
from .workspace import Workspace, workspace_root

MAX_BODY = 32 * 1024 * 1024
LOAD_FLAGS = (
    "rps",
    "stages",
    "step-seconds",
    "step-users",
    "users",
    "duration",
    "ramp-up",
    "iterations",
    "think-time",
    "scenario",
    "spike-users",
    "spike-duration",
    "sla-p95",
    "sla-p99",
    "sla-error-rate",
)


def arguments(data: dict, inputs: Path, output: Path) -> list[str]:
    """Translate form values to allowlisted arguments. No user-selected filesystem paths."""
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise ValueError("Geçersiz form.")
    args = [
        "--no-live",
        f"--output={output}/report.html",
        f"--json={output}/report.json",
        f"--junit={output}/report.xml",
    ]

    def upload(key: str, filename: str, flag: str) -> None:
        if not data.get(key):
            raise ValueError("Dosya boş.")
        path = inputs / filename
        path.write_text(data[key], encoding="utf-8")
        args.append(f"--{flag}={path}")

    if data.get("dataset"):
        upload("dataset", "data.txt", "data-file")
    for flag in ("expect-status", "expect-text", "notify"):
        if data.get(flag):
            args.append(f"--{flag}={data[flag]}")
    for line in data.get("expect-json", "").splitlines():
        if line.strip():
            args.append("--expect-json=" + line)
    source, mode = data.get("source"), data.get("mode")
    if source == "url":
        if "targets" in data:
            if data.get("url"):
                raise ValueError("Choose a URL or a URL list.")
            parse_url_list(data["targets"])
            upload("targets", "targets.txt", "url-file")
        else:
            args.append("--url=" + validate_url(data.get("url", "")))
        for flag in (
            "method",
            "body",
            "auth",
            "auth-user",
            "auth-secret",
            "secret-env",
            "token-url",
            "api-key-header",
            "scope",
        ):
            if data.get(flag):
                args.append(f"--{flag}={data[flag]}")
        for flag in ("query", "header"):
            for line in data.get(flag, "").splitlines():
                if line.strip():
                    args.append(f"--{flag}={line}")
    elif source in ("collection", "jmeter"):
        # Keep the plan name in report headings, without accepting a path from the browser.
        stem = Path(data.get("filename", "")).stem
        label = re.sub(r"[^\w -]", "_", stem[:60]).strip() or source
        suffix = ".json" if source == "collection" else ".jmx"
        (inputs / "plan").mkdir(exist_ok=True)
        upload(source, "plan/" + label + suffix, source)
        if source == "collection" and data.get("environment"):
            upload("environment", "environment.json", "environment")
        for line in data.get("env", "").splitlines():
            if line.strip():
                if "=" not in line or not line.partition("=")[0].strip():
                    raise ValueError("Her satırda ANAHTAR=değer kullanın.")
                args.append("--env=" + line)
    else:
        raise ValueError("Geçersiz hedef.")
    if mode == "smoke":
        if source == "url":
            raise ValueError("Doğrulama için Postman veya JMeter seçin.")
        args.append("--test-mode")
    elif mode in ("load", "stress"):
        if data.get("config") or mode == "stress":
            upload("config", "config.yaml", "config")
        if mode == "stress":
            args.append("--stress")
        else:
            args.extend(f"--{flag}={data[flag]}" for flag in LOAD_FLAGS if data.get(flag))
        if data.get("fail"):
            args.append("--fail-on-error")
    else:
        raise ValueError("Geçersiz test türü.")
    return args


class Portal:
    def __init__(self, root: Path):
        self.root = root
        self.lock = threading.RLock()
        self.workspace = Workspace(root)
        self.job = None
        self.returncode = None
        self.next_check = 0.0
        self.process = None
        self.thread = None
        self.points = deque(maxlen=300)
        self.log = deque(maxlen=60)
        self.status = "idle"
        self.current = None
        self.history = []
        self.files = {}
        self.closed = False
        for path in sorted(root.glob("*/report.json"), reverse=True):
            self.register(path.parent)
        self.history.sort(key=lambda row: row["time"], reverse=True)

    def register(self, directory: Path) -> None:
        key = directory.name
        if directory.is_symlink() or not re.fullmatch(r"(load|stress|smoke)-[0-9a-f]{32}", key):
            return
        for name in ("report.html", "report.json"):
            path = directory / name
            if path.is_symlink() or not path.is_file():
                return
        try:
            result = orjson.loads((directory / "report.json").read_bytes())
            if not isinstance(result, dict) or not isinstance(result.get("total_requests"), int):
                return
            names = []
            for name in ("report.html", "report.json", "report.xml", "report_raw.json"):
                path = directory / name
                if path.is_file() and not path.is_symlink():
                    self.files[f"/reports/{key}/{name}"] = path
                    names.append(name)
            self.history.insert(
                0,
                dict(
                    id=key,
                    time=directory.stat().st_mtime,
                    files=names,
                    name=result["collection_name"],
                    mode=key.partition("-")[0],
                    total=result["total_requests"],
                    passed=result["passed"],
                    scenario=result.get("scenario"),
                    project=(directory / "project.txt").read_text(encoding="utf-8")
                    if (directory / "project.txt").is_file()
                    and not (directory / "project.txt").is_symlink()
                    else None,
                    interrupted=result.get("interrupted", False),
                ),
            )
        except (OSError, ValueError, KeyError):
            return

    def delete(self, key):
        with self.lock:
            row = next((item for item in self.history if item["id"] == key), None)
            if not row or (self.process and self.current == key):
                raise ValueError("Report not available")
            directory = self.root / key
            if directory.is_symlink() or not directory.is_dir():
                raise ValueError("Invalid report directory")
            # Never remove arbitrary contents, even in a recognised run folder.
            for filename in [*row["files"], "project.txt"]:
                path = directory / filename
                if not path.is_symlink() and path.is_file():
                    path.unlink()
                self.files.pop(f"/reports/{key}/{filename}", None)
            if not any(directory.iterdir()):
                directory.rmdir()
            self.history.remove(row)
            if self.current == key:
                self.current = None
                self.points.clear()
                self.log.clear()
                self.status = "idle"

    def summary(self, key):
        with self.lock:
            path = self.files.get(f"/reports/{key}/report.json")
            if not path or path.is_symlink() or path.parent.is_symlink():
                raise ValueError("Report not available")
            return orjson.loads(path.read_bytes())

    def action(self, action, data):
        if action == "targets":
            if not isinstance(data.get("targets"), str):
                raise ValueError("Geçersiz form.")
            urls = parse_url_list(data["targets"])
            return {"count": len(urls), "hosts": len({urlsplit(url).hostname for url in urls})}
        if action == "delete":
            self.delete(data.get("id"))
        elif action == "compare":
            return compare(self.summary(data["before"]), self.summary(data["after"]))
        elif action == "summary":
            return self.summary(data["id"])
        elif action == "project":
            return self.workspace.get(data["name"])
        elif action == "run":
            self.start(self.workspace.get(data["name"]), project=data["name"])
        else:
            if action == "save":
                with tempfile.TemporaryDirectory() as folder:
                    arguments(data.get("form"), Path(folder), Path(folder))
            self.workspace.change(action, data)
        return None

    def schedule_tick(self):
        with self.lock:
            if self.closed or self.process or time.monotonic() < self.next_check:
                return
            self.next_check = time.monotonic() + 1
            job = self.workspace.claim(time.time())
            if job:
                key, project, form = job
                try:
                    self.start(form, project=project, job=key)
                except (ValueError, OSError, DeliError):
                    self.workspace.finish(key, "error", None)

    def start(self, data: dict, project=None, job=None) -> None:
        with self.lock:
            if self.closed or self.process:
                raise ValueError("Önce çalışan testi durdurun.")
            temp = tempfile.TemporaryDirectory()
            try:
                if not isinstance(data, dict) or data.get("mode") not in (
                    "load",
                    "stress",
                    "smoke",
                ):
                    raise ValueError("Geçersiz test türü.")
                key = data["mode"] + "-" + uuid4().hex
                output = self.root / key
                args = arguments(data, Path(temp.name), output)
                output.mkdir(parents=True, mode=0o700)
                if project:
                    (output / "project.txt").write_text(project, encoding="utf-8")
                with tempfile.TemporaryFile() as stream:
                    stream.write(orjson.dumps(args))
                    stream.seek(0)
                    self.process = subprocess.Popen(
                        [sys.executable, "-m", "deli.web_worker"],
                        stdin=stream,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        start_new_session=True,
                    )
            except Exception:
                temp.cleanup()
                raise
            self.job = job
            self.status = "running"
            self.current = key
            self.points.clear()
            self.log.clear()
            self.thread = threading.Thread(target=self.monitor, args=(temp, output))
            self.thread.start()

    def monitor(self, temp, output: Path) -> None:
        process = self.process
        with temp, process, process.stdout:
            for line in process.stdout:
                with self.lock:
                    if line.startswith("@deli "):
                        try:
                            self.points.append(orjson.loads(line[6:]))
                            continue
                        except ValueError:
                            pass
                    self.log.append(line.strip()[:1000])
        with self.lock:
            self.register(output)
            if self.status == "stopping":
                self.status = "stopped"
            else:
                self.status = {0: "done", 2: "failed"}.get(process.returncode, "error")
            self.returncode = process.returncode
            self.process = None
            if self.job:
                self.workspace.finish(self.job, self.status, self.current)
            if not (output / "report.json").is_file():
                (output / "project.txt").unlink(missing_ok=True)
            if not any(output.iterdir()):
                output.rmdir()

    def stop(self, key: str, closing: bool = False) -> None:
        with self.lock:
            if closing:
                self.closed = True
            if self.process and (closing or key == self.current):
                if self.status == "stopping":
                    self.process.kill()
                else:
                    self.process.terminate()
                self.status = "stopping"
        if closing and self.thread:
            self.thread.join(4)
            with self.lock:
                if self.process:
                    self.process.kill()
            self.thread.join()

    def state(self) -> bytes:
        with self.lock:
            return orjson.dumps(
                dict(
                    status=self.status,
                    current=self.current,
                    points=list(self.points),
                    log=list(self.log),
                    history=self.history,
                    integrations=available(),
                    **self.workspace.state(),
                )
            )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body=b"", kind="application/json", status=200, *, attachment=False):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        policy = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; "
        if self.path.startswith("/reports/"):
            policy += "sandbox allow-scripts allow-downloads allow-modals; img-src data: blob:; script-src 'unsafe-inline'; style-src 'unsafe-inline'"
        else:
            policy += "script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src data:"
        self.send_header("Content-Security-Policy", policy)
        if attachment:
            self.send_header("Content-Disposition", "attachment")
        if isinstance(body, Path):
            self.send_header("Content-Length", str(body.stat().st_size))
            self.end_headers()
            with body.open("rb") as stream:
                shutil.copyfileobj(stream, self.wfile)
        else:
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.reply(status=403)
        if urlsplit(self.path).path == "/demo":
            return self.reply(b'{"ok":true}')
        if self.path in self.server.assets:
            return self.reply(*self.server.assets[self.path])
        if self.path == "/api/state" and self.headers.get("X-Deli") == self.server.token:
            return self.reply(self.server.portal.state())
        path = self.server.portal.files.get(urlsplit(self.path).path)
        if path and path.is_file() and not path.is_symlink() and not path.parent.is_symlink():
            kind = {
                ".html": "text/html; charset=utf-8",
                ".json": "application/json",
                ".xml": "application/xml",
            }[path.suffix]
            return self.reply(
                path, kind, attachment=path.suffix != ".html" or self.path.endswith("?download")
            )
        self.reply(status=404)

    def demo_write(self):
        if self.headers.get("Host") != self.server.host or urlsplit(self.path).path != "/demo":
            return self.reply(status=404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= MAX_BODY:
                raise ValueError
        except ValueError:
            return self.reply(status=400)
        self.rfile.read(size)
        return self.reply(orjson.dumps({"ok": True, "method": self.command}))

    do_PUT = do_PATCH = do_DELETE = do_OPTIONS = demo_write  # noqa: N815 - HTTP method dispatch

    def do_HEAD(self):
        self.reply(
            status=200
            if self.headers.get("Host") == self.server.host and urlsplit(self.path).path == "/demo"
            else 404
        )

    def do_POST(self):
        if urlsplit(self.path).path == "/demo":
            return self.demo_write()
        if (
            self.headers.get("Host") != self.server.host
            or self.headers.get("Origin") != "http://" + self.server.host
            or self.headers.get("X-Deli") != self.server.token
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply(status=403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                raise ValueError("Form en fazla 32 MB olabilir.")
            data = orjson.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("Geçersiz form.")
            if self.path == "/api/start":
                self.server.portal.start(data)
            elif self.path == "/api/stop":
                self.server.portal.stop(data.get("id"))
            elif self.path.startswith("/api/"):
                result = self.server.portal.action(self.path[5:], data)
                if result is not None:
                    return self.reply(orjson.dumps(result))
            else:
                return self.reply(status=404)
        except (
            ValueError,
            OSError,
            DeliError,
            KeyError,
            TypeError,
            OverflowError,
            sqlite3.Error,
        ) as exc:
            return self.reply(orjson.dumps({"error": str(exc)}), status=400)
        self.reply(self.server.portal.state())


class Server(ThreadingHTTPServer):
    request_queue_size = 128

    def service_actions(self):
        self.portal.schedule_tick()

    def __init__(self, root: Path):
        self.portal = Portal(root)
        self.token = secrets.token_urlsafe()
        templates = Environment(loader=PackageLoader("deli", "templates"), autoescape=True)
        page = templates.get_template("portal.html").render(token=self.token, version=__version__)
        self.assets = {"/": (page.encode(), "text/html; charset=utf-8")}
        for ext, kind in (("css", "text/css"), ("js", "text/javascript")):
            name = "portal." + ext
            self.assets["/" + name] = (Path(__file__).with_name("templates") / name, kind)
        self.assets["/studio.js"] = (
            Path(__file__).with_name("templates") / "studio.js",
            "text/javascript",
        )
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"


def serve() -> int:
    with Server(workspace_root()) as server:
        url = "http://" + server.host + "/"
        print(f"deli Web GUI · {url} · Ctrl+C to stop", flush=True)
        try:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.portal.stop("", closing=True)
    return 0

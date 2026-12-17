"""Local workspace. SQLite owns projects and the scheduled run queue."""

from __future__ import annotations

import os
import sqlite3
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import orjson


def workspace_root():
    return Path(os.getenv("DELI_WORKSPACE", "reports/webgui"))


def name(value):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 100
        or not value.isprintable()
    ):
        raise ValueError("Invalid name")
    return value.strip()


class Workspace:
    def __init__(self, root):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = root / "workspace.sqlite3"
        if self.path.is_symlink():
            raise ValueError("Invalid workspace")
        try:
            self.path.touch(mode=0o600, exist_ok=True)
        except PermissionError:
            # Keep existing reports visible without changing another user's database.
            if not hasattr(os, "geteuid") or not self.path.is_file():
                raise
            uid = os.geteuid()
            if self.path.stat().st_uid == uid:
                raise
            self.path = root / f"workspace-{uid}.sqlite3"
            if self.path.is_symlink() or (self.path.exists() and self.path.stat().st_uid != uid):
                raise ValueError("Invalid workspace") from None
            self.path.touch(mode=0o600, exist_ok=True)
            print(
                f"workspace.sqlite3 belongs to another user. "
                f"Using {self.path} for projects and schedules.",
                file=sys.stderr,
            )
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS projects(name TEXT PRIMARY KEY,form BLOB NOT NULL,updated REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT REFERENCES projects(name) ON DELETE CASCADE, due REAL NOT NULL,period INTEGER NOT NULL,status TEXT NOT NULL,run TEXT);
            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def state(self):
        with self.db() as db:
            return {
                key: [dict(row) for row in db.execute(query)]
                for key, query in {
                    "projects": "SELECT name,updated FROM projects ORDER BY updated DESC",
                    "jobs": "SELECT * FROM jobs ORDER BY due",
                }.items()
            }

    def get(self, project):
        with self.db() as db:
            row = db.execute("SELECT form FROM projects WHERE name=?", (name(project),)).fetchone()
            if not row:
                raise ValueError("Unknown project")
            return orjson.loads(row[0])

    def change(self, action, data):
        with self.db() as db:
            if action == "save":
                project = name(data.get("name"))
                form = data.get("form")
                if not isinstance(form, dict) or not all(isinstance(v, str) for v in form.values()):
                    raise ValueError("Invalid form")
                if form.get("auth-secret"):
                    raise ValueError("Use a DELI_SECRET_* variable to save credentials")
                if data.get("overwrite"):
                    db.execute("DELETE FROM jobs WHERE project=? AND status='pending'", (project,))
                elif db.execute("SELECT 1 FROM projects WHERE name=?", (project,)).fetchone():
                    raise ValueError("Project already exists")
                db.execute(
                    """INSERT INTO projects VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET
                  form=excluded.form,updated=excluded.updated""",
                    (project, orjson.dumps(form), time.time()),
                )
            elif action == "remove-project":
                db.execute("DELETE FROM projects WHERE name=?", (name(data.get("name")),))
            elif action == "schedule":
                due = float(data.get("due", 0))
                period = int(data.get("period", 0))
                if not time.time() < due < 253402300800 or period not in (0, 3600, 86400, 604800):
                    raise ValueError("Invalid date or interval")
                db.execute(
                    "INSERT INTO jobs(project,due,period,status) VALUES (?,?,?,'pending')",
                    (name(data.get("name")), due, period),
                )
            elif action == "cancel":
                db.execute("DELETE FROM jobs WHERE id=?", (int(data["id"]),))
            else:
                raise ValueError("Unknown action")

    def claim(self, now):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT jobs.*,form FROM jobs JOIN projects ON project=projects.name
                WHERE status='pending' AND due<=? ORDER BY due LIMIT 1""",
                (now,),
            ).fetchone()
            if not row:
                return None
            period = row["period"]
            if period:
                due = row["due"] + period * (1 + (now - row["due"]) // period)
                db.execute("UPDATE jobs SET due=? WHERE id=?", (due, row["id"]))
            else:
                db.execute("UPDATE jobs SET status='running' WHERE id=?", (row["id"],))
            return row["id"], row["project"], orjson.loads(row["form"])

    def finish(self, job, status, key):
        with self.db() as db:
            db.execute(
                "UPDATE jobs SET status=CASE WHEN period=0 THEN ? ELSE status END,run=? WHERE id=?",
                (status, key, job),
            )

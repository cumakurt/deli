"""Headless workspace operations, sharing the portal's validation and worker."""

import argparse
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

import orjson

from .analysis import compare
from .exceptions import DeliError
from .webgui import Portal
from .workspace import workspace_root


def workspace_main(argv):
    parser = argparse.ArgumentParser(prog="deli workspace")
    commands = parser.add_subparsers(dest="action", required=True)
    for command in ("list", "scheduler", "history", "integrations"):
        commands.add_parser(command)
    for command in ("save", "project", "run", "remove-project", "schedule"):
        child = commands.add_parser(command)
        child.add_argument("name")
        if command == "save":
            child.add_argument("file", type=Path, help="Project form JSON")
            child.add_argument("--overwrite", action="store_true")
        if command == "schedule":
            child.add_argument("when", type=datetime.fromisoformat)
            child.add_argument("--period", type=int, choices=[0, 3600, 86400, 604800], default=0)
    for command in ("delete", "cancel", "summary"):
        commands.add_parser(command).add_argument("id")
    diff = commands.add_parser("compare")
    diff.add_argument("before")
    diff.add_argument("after")
    args = parser.parse_args(argv)
    portal = Portal(workspace_root())
    action = args.action
    data = vars(args)
    try:
        if action == "list":
            result = portal.workspace.state()
        elif action == "history":
            result = portal.history
        elif action == "integrations":
            result = orjson.loads(portal.state())["integrations"]
        elif action == "scheduler":
            while True:
                portal.schedule_tick()
                time.sleep(1)
        elif action == "compare":

            def read(key):
                path = Path(key)
                return orjson.loads(path.read_bytes()) if path.is_file() else portal.summary(key)

            result = compare(read(args.before), read(args.after))
        else:
            if action == "save":
                data["form"] = orjson.loads(args.file.read_bytes())
            if action == "schedule":
                data["due"] = args.when.timestamp()
            result = portal.action(action, data)
            if action == "run":
                while portal.thread.is_alive():
                    if portal.points:
                        print(orjson.dumps(portal.points[-1]).decode(), file=sys.stderr, flush=True)
                    portal.thread.join(1)
                print(*portal.log, sep="\n", file=sys.stderr)
                print(portal.root / portal.current)
                return portal.returncode
        if result is not None:
            print(orjson.dumps(result, option=orjson.OPT_INDENT_2).decode())
        return 0
    except KeyboardInterrupt:
        portal.stop("", closing=True)
        return 130
    except (DeliError, ValueError, OSError, sqlite3.Error, KeyError, TypeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

"""Fixed-argv JSON bridge for Node and the real MCP stdio server."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
from pathlib import Path

from .tasks import TaskStore, WorkerBusy, LeaseLost
from .agent import Rejected, run_task


def parser():
    result = argparse.ArgumentParser(description="Local archive research worker")
    sub = result.add_subparsers(dest="command", required=True)
    for name in ("index", "create", "run", "list", "get", "retry", "review", "mcp"):
        item = sub.add_parser(name)
        item.add_argument("--state", required=True, type=Path)
        if name in {"index", "create", "run", "mcp"}:
            item.add_argument("--snapshot", required=True, type=Path)
        else:
            item.add_argument("--snapshot", type=Path)
        if name in {"run", "get", "retry", "review"}:
            item.add_argument("--id", required=True)
        if name == "review":
            item.add_argument("--review", required=True, type=Path)
        if name == "create":
            item.add_argument("--request", required=True, type=Path)
    return result


def dispatch(args):
    store = TaskStore(args.state)
    if args.command == "create":
        require_file = args.request.resolve()
        if require_file.stat().st_size > 20000:
            raise ValueError("request_too_large")
        return store.create(json.loads(require_file.read_text(encoding="utf-8-sig")))
    if args.command == "run":
        return run_task(store, args.id, args.snapshot)
    if args.command == "get":
        return store.get(args.id)
    if args.command == "list":
        return store.list()
    if args.command == "retry":
        return store.retry(args.id)
    if args.command == "review":
        if args.review.stat().st_size > 10000: raise ValueError("review_too_large")
        value=json.loads(args.review.read_text(encoding="utf-8-sig"))
        return store.review_claim(args.id, **value)
    if args.command == "index":
        from .config import create_index
        # Index libraries may emit progress; the bridge has exactly one envelope.
        with open(os.devnull, "w", encoding="utf-8") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            result = create_index(store.root, args.snapshot, os.environ.get("RESEARCH_INDEX_MODE", "keyword")).build()
        return result if isinstance(result, dict) else {"indexed": True}
    raise ValueError("unknown_command")


def main(argv=None):
    args = parser().parse_args(argv)
    if args.command == "mcp":
        from .mcp_server import serve
        serve(args.state, args.snapshot)
        return 0
    try:
        data = dispatch(args)
        payload, code = {"ok": True, "data": data}, 0
    except Exception as error:
        message = str(error).strip("'")
        safe = message if isinstance(error, (ValueError, Rejected, WorkerBusy, LeaseLost, KeyError)) and re.fullmatch(r"[a-z0-9_]+", message) else "research_command_failed"
        payload, code = {"ok": False, "error": {"code": safe, "message": safe}}, 1
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

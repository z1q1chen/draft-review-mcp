"""CLI entry points. Only the serve and demo commands open a loopback listener."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .model import MAX_DRAFT_BYTES, ReviewError, require
from .store import Store

EXAMPLE = """凌晨两点，最后一班车开出了车库。车上没有乘客。

白天，河对岸的人总说，上桥那段路堵得厉害。司机把同一段路开了三遍，车里竖着一杯水。

第一遍，水洒了半杯。第二遍，他把速度降下来，水还是洒了。第三遍，他在路口拐了个弯，绕到桥下的旧车站。

第二天，站牌挪了三米。乘客上车时，司机终于能把车停在一段平路上。"""


def with_project(parser: argparse.ArgumentParser):
    parser.add_argument(
        "--project", type=Path, required=True, help="Existing local workspace directory"
    )


def mcp_options(parser: argparse.ArgumentParser):
    with_project(parser)
    parser.add_argument("--read-only", action="store_true", help="Expose only the three read tools")


def serve_options(parser: argparse.ArgumentParser):
    parser.add_argument("--open", action="store_true", help="Open in your default browser")
    parser.add_argument(
        "--port", type=int, default=0, help="Loopback port (default: automatically chosen)"
    )


def run_mcp(args):
    try:
        from .mcp_server import build_server
    except ModuleNotFoundError as exc:
        if exc.name == "mcp":
            raise SystemExit("Install the MCP extra with: python -m pip install '.[mcp]'") from None
        raise
    build_server(Store(args.project), read_only=args.read_only).run(transport="stdio")


def mcp_main():
    parser = argparse.ArgumentParser(description="Serve draft reviews via MCP stdio.")
    mcp_options(parser)
    run_mcp(parser.parse_args())


def main():
    parser = argparse.ArgumentParser(
        description="Review plain-text drafts in a private local workspace."
    )
    sub = parser.add_subparsers(dest="action", required=True)
    serve_options(sub.add_parser("demo", help="Try a fictional draft in a temporary directory"))
    serve = sub.add_parser("serve", help="Open a local human review desk")
    with_project(serve)
    serve_options(serve)
    send = sub.add_parser("submit", help="Submit UTF-8 text for review")
    with_project(send)
    send.add_argument("draft_id")
    send.add_argument("file", type=Path)
    send.add_argument("--from-revision", help="The latest returned revision when resubmitting")
    read = sub.add_parser("read", help="Print one original draft with its feedback as JSON")
    with_project(read)
    read.add_argument("draft_id")
    read.add_argument("--revision")
    listing = sub.add_parser("list", help="List review versions")
    with_project(listing)
    listing.add_argument(
        "--status", choices=["all", "pending", "approved", "rework"], default="all"
    )
    listing.add_argument("--offset", type=int, default=0)
    mcp_options(sub.add_parser("mcp", help="Run the MCP stdio server"))
    args = parser.parse_args()
    try:
        if args.action == "mcp":
            run_mcp(args)
            return
        if args.action in ("serve", "demo"):
            from .web import serve_local

            if args.action == "demo":
                with tempfile.TemporaryDirectory(prefix="draft-review-") as folder:
                    store = Store(Path(folder))
                    store.submit("夜班车", EXAMPLE)
                    serve_local(store, port=args.port, open_browser=args.open, demo=True)
            else:
                serve_local(Store(args.project), port=args.port, open_browser=args.open)
            return
        store = Store(args.project)
        if args.action == "submit":
            require(
                args.file.is_file() and args.file.stat().st_size <= MAX_DRAFT_BYTES,
                f"请选择小于或等于 {MAX_DRAFT_BYTES} 字节的 UTF-8 文本文件。",
            )
            data = store.submit(
                args.draft_id, args.file.read_text(encoding="utf-8-sig"), args.from_revision
            )
        elif args.action == "read":
            data = store.get(args.draft_id, args.revision)
        else:
            data = store.list(status=args.status, offset=args.offset)
        print(json.dumps(data, ensure_ascii=False, indent=2))
    except (ReviewError, OSError, UnicodeError) as error:
        parser.exit(2, f"{error}\n")
    except KeyboardInterrupt:
        sys.exit(0)

"""Capability-scoped, loopback-only review desk. No remote service and no file browser."""

from __future__ import annotations

import json
import secrets
import sqlite3
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .model import ReviewError, require
from .store import Store

ASSETS = Path(__file__).resolve().parent / "assets"
FILES = {
    "": ("desk.html", "text/html"),
    "desk.css": ("desk.css", "text/css"),
    "desk.js": ("desk.js", "text/javascript"),
    "annotations.js": ("annotations.js", "text/javascript"),
    "annotations.css": ("annotations.css", "text/css"),
}


class Desk(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, store: Store, port: int = 0, demo: bool = False):
        require(0 <= port <= 65535, "端口号无效。")
        super().__init__(("127.0.0.1", port), Handler)
        self.store = store
        self.demo = demo
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.prefix = "/" + secrets.token_urlsafe(24) + "/"
        self.url = self.origin + self.prefix


class Handler(BaseHTTPRequestHandler):
    server: Desk
    server_version = "DraftReview/1"
    timeout = 10

    def log_message(self, *_):
        # URLs include a local capability. Never log them with request data.
        pass

    def _reply(self, data: bytes, content_type: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def _json(self, data: dict, code: int = 200):
        self._reply(json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json", code)

    def _route(self) -> str:
        require(self.headers.get("Host") == self.server.host, "请从审核台本机地址进入。")
        path = urlsplit(self.path).path
        require(path.startswith(self.server.prefix), "请重新打开本机审核台。")
        return path[len(self.server.prefix) :]

    def do_GET(self):
        try:
            route = self._route()
            if route in FILES:
                file, mime = FILES[route]
                self._reply((ASSETS / file).read_bytes(), mime)
            elif route == "api":
                self._json({"demo": self.server.demo, "cards": self.server.store.browser_cards()})
            else:
                self._json({"error": "找不到页面。"}, 404)
        except ReviewError as exc:
            self._json({"error": str(exc)}, 403)
        except (sqlite3.Error, OSError, UnicodeError, ValueError):
            self._json({"error": "无法读取本机审核数据。"}, 500)

    def do_POST(self):
        try:
            require(
                self._route() == "api"
                and self.headers.get("Origin") == self.server.origin
                and self.headers.get_content_type() == "application/json",
                "请从当前审核台提交。",
            )
            size = int(self.headers.get("Content-Length", "0"))
            require(0 < size <= 100000, "请求过长。")
            data = json.loads(self.rfile.read(size))
            require(isinstance(data, dict), "操作无效。")
            action = data.get("action")
            name = data.get("episode")
            rev = data.get("revision")
            version = data.get("comment_version")
            require(
                isinstance(name, str) and isinstance(rev, str) and type(version) is int,
                "缺少稿件版本。",
            )
            if action in ("comment_add", "comment_edit", "comment_delete"):
                args = {
                    k: data[k] for k in ("start", "end", "quote", "note", "comment_id") if k in data
                }
                result = self.server.store.comment(name, rev, version, action, "human", **args)
                self._json(result)
            else:
                result = self.server.store.decide(name, rev, version, action, data.get("note", ""))
                self._json(result)
        except ReviewError as exc:
            self._json({"error": str(exc)}, 409)
        except (ValueError, TypeError, KeyError, RecursionError):
            self._json({"error": "无法识别请求。"}, 400)
        except (sqlite3.Error, OSError):
            self._json({"error": "未能保存。请检查本机目录后重试。"}, 500)


def serve_local(store: Store, port: int, open_browser: bool, demo: bool = False):
    with Desk(store, port, demo) as server:
        print(server.url, flush=True)
        if open_browser:
            webbrowser.open(server.url, new=2)
        server.serve_forever()

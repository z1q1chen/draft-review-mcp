import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from draft_review.store import Store
from draft_review.web import Desk


def test_browser_protocol(tmp_path):
    store = Store(tmp_path)
    rev = store.submit("test", "one two three")["revision"]
    with Desk(store) as desk:
        thread = Thread(target=desk.serve_forever, daemon=True)
        thread.start()
        try:
            url = desk.url

            def request(page="api", *, payload=None, origin=None, host=None):
                return urlopen(
                    Request(
                        url + page,
                        headers={
                            "Origin": origin or desk.origin,
                            "Host": host or desk.host,
                            "Content-Type": "application/json",
                        },
                        data=json.dumps(payload).encode() if payload else None,
                    ),
                    timeout=4,
                )

            with request("") as resp:
                assert b"annotations.js" in resp.read()
                assert "frame-ancestors 'none'" in resp.headers["Content-Security-Policy"]
                assert resp.headers["Cache-Control"] == "no-store"
            with pytest.raises(HTTPError):
                urlopen(desk.origin + "/api", timeout=4)
            with pytest.raises(HTTPError):
                request(host="localhost.invalid")
            payload = {
                "episode": "test",
                "revision": rev,
                "comment_version": 0,
                "action": "comment_add",
                "quote": "two",
                "start": 4,
                "end": 7,
                "author": "mcp",
                "note": "重点",
            }
            with pytest.raises(HTTPError):
                request(payload=payload, origin="https://example.invalid")
            with request(payload=payload) as resp:
                change = json.load(resp)
            assert change["comment"]["author"] == "human"
            with pytest.raises(HTTPError):
                request(payload=payload)
            with request() as r:
                assert json.load(r)["cards"][0]["comment_version"] == 1
            with request(
                payload={**payload, "action": "reject", "comment_version": 1, "note": "改"}
            ) as r:
                assert json.load(r)["decision"] == "rework"
            assert store.get("test")["comments"][0]["note"] == "重点"
            with pytest.raises(HTTPError):
                request("unknown.txt")
        finally:
            desk.shutdown()
            thread.join(timeout=3)

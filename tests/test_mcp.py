"""Smoke test the actual stdio transport, not only the Python handlers."""

import asyncio
import sys
from contextlib import asynccontextmanager

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from draft_review.store import Store


@asynccontextmanager
async def connect(project, *extra):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "draft_review", "mcp", "--project", str(project), *extra],
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        yield session


async def call(session, name, args=None, *, error=False):
    result = await session.call_tool(name, args or {}, read_timeout_seconds=5)
    assert result.is_error is error, str(result)
    return result.structured_content if not error else result.content[0].text


async def roundtrip(project):
    async with connect(project) as session:
        tools = (await session.list_tools()).tools
        names = {t.name for t in tools}
        assert names == {
            "list_reviews",
            "get_review",
            "list_comments",
            "submit_draft",
            "add_comment",
            "edit_comment",
            "delete_comment",
        }
        assert not (names & {"approve", "reject", "decide", "run", "read_file"})
        assert (await call(session, "list_reviews"))["reviews"] == []
        post = {"draft_id": "demo", "text": "🌕\r\n钟声响了。\n\n钟声响了。"}
        submission = await call(session, "submit_draft", post)
        assert submission["decision"] == "pending"
        query = {"draft_id": "demo", "revision": submission["revision"]}
        assert (await call(session, "get_review", query))["text"].startswith("🌕\n")
        params = {**query, "quote": "钟声", "note": "这次写出回声。", "comment_version": 0}
        assert "occurrence" in await call(session, "add_comment", params, error=True)
        comment = await call(session, "add_comment", {**params, "occurrence": 2})
        assert comment["comment"]["author"] == "mcp"
        assert comment["comment"]["start"] == 9
        assert comment["comment_version"] == 1
        await call(session, "add_comment", {**params, "occurrence": 2}, error=True)
        mutation = {**query, "comment_version": 1, "comment_id": comment["comment"]["id"]}
        await call(session, "edit_comment", {**mutation, "note": "保留回声。"})
        notes = await call(session, "list_comments", query)
        assert notes["comments"][0]["note"] == "保留回声。"
        await call(session, "delete_comment", {**mutation, "comment_version": 2})
        assert (await call(session, "list_comments", query))["comments"] == []
        await call(session, "submit_draft", post, error=True)
        await call(session, "submit_draft", {"draft_id": "../a", "text": "x"}, error=True)
        db = Store(project)
        human = db.comment(
            "demo",
            submission["revision"],
            3,
            "comment_add",
            "human",
            quote="🌕",
            start=0,
            end=1,
            note="不许代改",
        )
        await call(
            session,
            "delete_comment",
            {**query, "comment_id": human["comment"]["id"], "comment_version": 4},
            error=True,
        )
        db.decide("demo", submission["revision"], 4, "reject", "请改第二段。")
        returned = await call(session, "list_comments", query)
        assert returned["decision"] == "rework" and returned["note"] == "请改第二段。"
        rewrite = await call(
            session,
            "submit_draft",
            {
                "draft_id": "demo",
                "previous_revision": submission["revision"],
                "text": "🌕 有回声。",
            },
        )
        assert rewrite["version"] == 2 and rewrite["revision"] != query["revision"]
        assert len((await call(session, "list_comments", query))["comments"]) == 1
        assert (await call(session, "list_comments", {"draft_id": "demo"}))["comments"] == []
    async with connect(project, "--read-only") as session:
        assert {t.name for t in (await session.list_tools()).tools} == {
            "list_reviews",
            "get_review",
            "list_comments",
        }
        assert (await call(session, "list_reviews"))["reviews"][0]["version"] == 2


def test_stdio_roundtrip(tmp_path):
    asyncio.run(roundtrip(tmp_path))

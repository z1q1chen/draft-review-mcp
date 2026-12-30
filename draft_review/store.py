"""A single local database. Text is immutable, decisions and comments require a matching version."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .model import (
    checked_anchor,
    checked_id,
    checked_note,
    details,
    normalize,
    now,
    paragraph,
    require,
)


def _unpack(row: sqlite3.Row) -> dict:
    record = dict(row)
    record["comments"] = json.loads(record["comments"])
    if "latest" in record:
        record["undo"] = bool(record.pop("latest") and record["decision"] != "pending")
    return record


class Store:
    def __init__(self, project: Path):
        project = project.expanduser().resolve(strict=True)
        require(project.is_dir(), "请选择已存在的审核目录。")
        directory = project / ".draft-review"
        require(not directory.is_symlink(), "审核数据目录不能是符号链接。")
        directory.mkdir(mode=0o700, exist_ok=True)
        self.path = directory / "reviews.sqlite3"
        require(not self.path.is_symlink(), "审核数据库不能是符号链接。")
        if not self.path.exists():
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            except FileExistsError:
                pass
        with self._transaction(write=True) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS drafts (
                    draft_id TEXT NOT NULL,
                    revision TEXT PRIMARY KEY,
                    version INTEGER NOT NULL,
                    created TEXT NOT NULL,
                    text TEXT NOT NULL,
                    decision TEXT NOT NULL DEFAULT 'pending'
                      CHECK(decision IN ('pending','approved','rework')),
                    note TEXT NOT NULL DEFAULT '',
                    comments TEXT NOT NULL DEFAULT '[]',
                    comment_version INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(draft_id,version)
                )
            """)

    @contextmanager
    def _transaction(self, write: bool = False):
        require(
            not self.path.is_symlink() and not self.path.parent.is_symlink(), "请使用本地审核目录。"
        )
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _fetch(db: sqlite3.Connection, draft_id: str, revision: str | None = None) -> dict:
        checked_id(draft_id)
        row = db.execute(
            """
            SELECT *, version=(SELECT max(version) FROM drafts WHERE draft_id=?) AS latest
            FROM drafts WHERE draft_id=? AND (? IS NULL OR revision=?)
            ORDER BY version DESC LIMIT 1
        """,
            (draft_id, draft_id, revision, revision),
        ).fetchone()
        require(row, "找不到指定稿件或版本。")
        return _unpack(row)

    def list(self, status: str = "pending", limit: int = 50, offset: int = 0) -> dict:
        require(status in ("pending", "approved", "rework", "all"), "未知审核状态。")
        require(1 <= limit <= 100 and 0 <= offset <= 1_000_000, "请检查分页范围。")
        with self._transaction() as db:
            rows = db.execute(
                """
                SELECT draft_id, revision, version, created, decision, comment_version,
                       json_array_length(comments) AS comment_count
                  FROM drafts WHERE ?='all' OR decision=?
                  ORDER BY created DESC,revision DESC LIMIT ? OFFSET ?
            """,
                (status, status, limit + 1, offset),
            ).fetchall()
            return {
                "reviews": [dict(row) for row in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None,
            }

    def get(self, draft_id: str, revision: str | None = None) -> dict:
        with self._transaction() as db:
            return self._fetch(db, draft_id, revision)

    def browser_cards(self) -> list[dict]:
        with self._transaction() as db:
            rows = db.execute("""
                SELECT d.*, NOT EXISTS (
                    SELECT 1 FROM drafts n WHERE n.draft_id=d.draft_id AND n.version>d.version
                ) AS latest
                FROM drafts d ORDER BY decision='pending' DESC, created DESC, revision DESC
            """)
            return [_unpack(row) for row in rows]

    def submit(self, draft_id: str, text: str, previous_revision: str | None = None) -> dict:
        checked_id(draft_id)
        text = normalize(text)
        with self._transaction(write=True) as db:
            row = db.execute(
                "SELECT version,revision,decision,text FROM drafts WHERE draft_id=? ORDER BY version DESC LIMIT 1",
                (draft_id,),
            ).fetchone()
            version = 1
            if row:
                require(
                    row["decision"] == "rework" and row["revision"] == previous_revision,
                    "此稿已存在。仅最新退回版可使用其 previous_revision 送交修改稿。",
                )
                require(row["text"] != text, "新版内容没有改动。")
                version = row["version"] + 1
            else:
                require(previous_revision is None, "新稿无需 previous_revision。")
            rev = secrets.token_hex(10)
            db.execute(
                "INSERT INTO drafts (draft_id, revision, version, created, text) VALUES(?,?,?,?,?)",
                (draft_id, rev, version, now(), text),
            )
            return details(self._fetch(db, draft_id, rev))

    def comment(
        self, draft_id: str, revision: str, comment_version: int, action: str, author: str, **params
    ) -> dict:
        require(author in ("mcp", "human"), "未知批注来源。")
        require(action in ("comment_add", "comment_edit", "comment_delete"), "未知批注操作。")
        with self._transaction(write=True) as db:
            row = self._fetch(db, draft_id, revision)
            self._check(row, revision, comment_version)
            require(row["decision"] == "pending", "只能批注待审核的版本。")
            comments = row["comments"]
            if action == "comment_add":
                start, end, quote = (params.get(k) for k in ("start", "end", "quote"))
                checked_anchor(row["text"], start, end, quote)
                note = checked_note(params.get("note"))
                require(len(comments) < 300, "这一版的批注已达上限。")
                stamp = now()
                item = {
                    "id": secrets.token_hex(8),
                    "start": start,
                    "end": end,
                    "quote": quote,
                    "note": note,
                    "author": author,
                    "created": stamp,
                    "updated": stamp,
                    "paragraph": paragraph(row["text"], start + len(quote) - len(quote.lstrip())),
                    "end_paragraph": paragraph(row["text"], start + len(quote.rstrip()) - 1),
                }
                comments.append(item)
            else:
                item = next((c for c in comments if c["id"] == params.get("comment_id")), None)
                require(item, "未找到该批注，请刷新。")
                require(item["author"] == author, "只能修改自己添加的批注。")
                if action == "comment_edit":
                    item.update(note=checked_note(params.get("note")), updated=now())
                else:
                    comments.remove(item)
            db.execute(
                "UPDATE drafts SET comments=?,comment_version=comment_version+1 WHERE revision=?",
                (json.dumps(comments, ensure_ascii=False), revision),
            )
            return {
                "revision": revision,
                "comment": item,
                "comment_version": comment_version + 1,
                "comments": comments,
            }

    @staticmethod
    def _check(row: dict, revision: str, comment_version: int) -> None:
        require(revision and revision == row["revision"], "请明确选择版本。")
        require(
            type(comment_version) is int and row["comment_version"] == comment_version,
            "批注已更新。请刷新后再操作。",
        )

    def decide(
        self, draft_id: str, revision: str, comment_version: int, action: str, note: str
    ) -> dict:
        """Browser-only decision. Never register as an MCP tool."""
        require(action in ("approve", "reject", "undo"), "审核操作无效。")
        with self._transaction(write=True) as db:
            row = self._fetch(db, draft_id)
            self._check(row, revision, comment_version)
            if action == "undo":
                require(row["undo"], "不能撤销旧版本的决定。")
                status, note = "pending", ""
            else:
                require(row["decision"] == "pending", "当前版本已有审核决定。")
                status = "approved" if action == "approve" else "rework"
                note = checked_note(note, optional=True)
            db.execute(
                "UPDATE drafts SET decision=?,note=?,comment_version=comment_version+1 WHERE revision=?",
                (status, note, revision),
            )
            return self._fetch(db, draft_id, revision)

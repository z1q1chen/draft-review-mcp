"""Shared review vocabulary and exact Unicode anchors."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Protocol

MAX_DRAFT_BYTES = 160_000
MAX_QUOTE = 8_000
MAX_NOTE = 3_000


class ReviewError(ValueError):
    """Expected errors safe to show to local clients."""


def require(test: object, reason: str) -> None:
    if not test:
        raise ReviewError(reason)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def checked_id(draft_id: str) -> str:
    require(
        isinstance(draft_id, str) and re.fullmatch(r"[\w][\w.-]{0,119}", draft_id),
        "稿件名限 1 到 120 个文字、数字、下划线、点或连字符。首字符不能是点或连字符。",
    )
    return draft_id


def normalize(text: str) -> str:
    require(isinstance(text, str) and text.strip() and "\0" not in text, "请提供非空的纯文本。")
    try:
        encoded = text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ReviewError("文案需要有效的 UTF-8 文字。") from error
    require(len(encoded) <= MAX_DRAFT_BYTES, f"文案不能超过 {MAX_DRAFT_BYTES} 字节。")
    cleaned = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    require(cleaned.strip(), "文案不能为空。")
    return cleaned


def checked_note(note: str, *, optional: bool = False) -> str:
    require(isinstance(note, str), "意见需为文本。")
    clean = note.strip()
    require(optional or clean, "请填写批注。")
    require(len(clean) <= MAX_NOTE and "\0" not in clean, f"意见限 {MAX_NOTE} 字。")
    return clean


def checked_anchor(text: str, start: int, end: int, quote: str) -> None:
    require(
        type(start) is int and type(end) is int and 0 <= start < end <= len(text),
        "选区位置无效，请重新选择。",
    )
    require(text[start:end] == quote and quote.strip(), "选区原句与稿件不一致，请刷新后重新选择。")
    require(len(quote) <= MAX_QUOTE, f"一次选取最多 {MAX_QUOTE} 字。")


def locate(text: str, quote: str, occurrence: int | None) -> tuple[int, int]:
    """Resolve a quote, including overlapping occurrences. Never guess among repeated phrases."""
    require(
        isinstance(quote, str) and quote.strip() and len(quote) <= MAX_QUOTE,
        "请提供有效的逐字原句。",
    )
    if occurrence is not None:
        require(type(occurrence) is int and occurrence >= 1, "occurrence 从 1 开始。")
    position = text.find(quote)
    require(position >= 0, "未找到逐字匹配的原句。请重新读取这一版文案。")
    if occurrence is None:
        require(
            text.find(quote, position + 1) == -1, "原句出现多次，请指定 occurrence，从 1 开始。"
        )
    else:
        for _ in range(1, occurrence):
            position = text.find(quote, position + 1)
            require(position >= 0, "原句出现次数不足。")
    return position, position + len(quote)


def paragraph(text: str, index: int) -> int:
    """Count nonempty lines from 1. Exact spans remain authoritative."""
    return max(1, sum(bool(line.strip()) for line in text[: index + 1].split("\n")))


def details(row: dict[str, Any]) -> dict[str, Any]:
    return {
        k: row[k]
        for k in ("draft_id", "revision", "version", "decision", "created", "comment_version")
    }


class Backend(Protocol):
    """Both browser and MCP clients use exact revisions and optimistic comment versions."""

    def list(self, status: str, limit: int, offset: int) -> dict: ...
    def get(self, draft_id: str, revision: str | None = None) -> dict: ...
    def submit(self, draft_id: str, text: str, previous_revision: str | None = None) -> dict: ...
    def comment(
        self,
        draft_id: str,
        revision: str,
        comment_version: int,
        action: str,
        author: str,
        **params: Any,
    ) -> dict: ...

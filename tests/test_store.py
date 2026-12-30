from concurrent.futures import ThreadPoolExecutor

import pytest

from draft_review.model import ReviewError, locate
from draft_review.store import Store


def test_unicode_anchors_and_history(tmp_path):
    store = Store(tmp_path)
    new = store.submit("末班车", "\ufeff🌙\r\n   \r\n每一站\n都有人。")
    rev = new["revision"]
    text = store.get("末班车")["text"]
    assert text == "🌙\n   \n每一站\n都有人。"
    excerpt = "一站\n都有"
    start = text.index(excerpt)
    result = store.comment(
        "末班车",
        rev,
        0,
        "comment_add",
        "human",
        quote=excerpt,
        start=start,
        end=start + len(excerpt),
        note="合成一句",
    )
    assert result["comment"]["paragraph"] == 2
    assert result["comment"]["end_paragraph"] == 3
    assert result["comment"]["start"] == 7
    with pytest.raises(ReviewError):
        store.decide("末班车", rev, 0, "approve", "")
    with pytest.raises(ReviewError):
        store.comment(
            "末班车",
            rev,
            1,
            "comment_add",
            "mcp",
            quote="不在原文",
            start=start,
            end=start + 1,
            note="x",
        )
    store.decide("末班车", rev, 1, "reject", "换开场")
    with pytest.raises(ReviewError):
        store.submit("末班车", "未经核对的新稿", "unknown")
    v2 = store.submit("末班车", "改好的稿件", rev)
    with pytest.raises(ReviewError):
        store.decide("末班车", rev, 2, "undo", "")
    assert store.get("末班车")["comments"] == []
    assert store.get("末班车", rev)["comments"] == result["comments"]
    assert not store.get("末班车", rev)["undo"]
    assert Store(tmp_path).list()["reviews"][0]["revision"] == v2["revision"]


def test_two_clients_and_undo(tmp_path):
    store = Store(tmp_path)
    rev = store.submit("night", "The red door appears twice.")["revision"]

    def click(action):
        try:
            store.decide("night", rev, 0, action, "")
            return True
        except ReviewError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(click, ["approve", "reject"])) == [False, True]
    restored = store.decide("night", rev, 1, "undo", "")
    assert restored["decision"] == "pending"
    with pytest.raises(ReviewError):
        store.decide("night", rev, 0, "approve", "")
    store.decide("night", rev, 2, "approve", "")
    with pytest.raises(ReviewError):
        store.submit("night", "Not allowed", rev)


def test_repeated_overlapping_phrase():
    assert locate("aaab", "aa", 2) == (1, 3)
    with pytest.raises(ReviewError, match="occurrence"):
        locate("aaab", "aa", None)
    for n in [0, -1, 3, False]:
        with pytest.raises(ReviewError):
            locate("aaab", "aa", n)


@pytest.mark.parametrize("name", ["..", "", "a/b", "../x", ".hidden", "z" * 125])
def test_bad_name(tmp_path, name):
    with pytest.raises(ReviewError):
        Store(tmp_path).submit(name, "x")


def test_workspace_boundary(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    first.mkdir()
    second.mkdir()
    Store(first).submit("a", "不可跨目录")
    assert Store(second).list()["reviews"] == []
    other = tmp_path / "three"
    other.mkdir()
    try:
        (other / ".draft-review").symlink_to(first / ".draft-review", target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks are unavailable on this system")
    with pytest.raises(ReviewError):
        Store(other)

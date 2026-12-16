from datetime import datetime

from highlighter.storage import SEPARATOR, Archive, is_refinement

FMT = "%b %d, %-I:%M %p %Y"


def archive(tmp_path):
    return Archive(tmp_path, FMT)


def test_week_file_path(tmp_path):
    at = datetime(2026, 12, 14, 15, 42)
    assert archive(tmp_path).week_file("X", at) == tmp_path / "X/2026/12-December/W50.md"


def test_entries_group_under_day_headings(tmp_path):
    a = archive(tmp_path)
    a.add("first", "X", datetime(2026, 12, 14, 9, 5))
    a.add("second", "X", datetime(2026, 12, 14, 15, 42))
    entry = a.add("third", "X", datetime(2026, 12, 15, 8, 0))
    assert entry.path.read_text() == (
        "## Mon, Dec 14\n\n"
        'first\n\n"Dec 14, 9:05 AM 2026" "X"\n\n'
        f"{SEPARATOR}\n\n"
        'second\n\n"Dec 14, 3:42 PM 2026" "X"\n\n'
        "## Tue, Dec 15\n\n"
        'third\n\n"Dec 15, 8:00 AM 2026" "X"\n'
    )


def test_late_entry_lands_in_its_own_day(tmp_path):
    a = archive(tmp_path)
    a.add("mon", "X", datetime(2026, 12, 14, 9, 0))
    a.add("tue", "X", datetime(2026, 12, 15, 9, 0))
    entry = a.add("mon later", "X", datetime(2026, 12, 14, 23, 0))
    text = entry.path.read_text()
    assert text.index("mon later") < text.index("## Tue, Dec 15")


def test_clip_containing_markdown_heading_is_not_a_day(tmp_path):
    a = archive(tmp_path)
    a.add("## Notes\nbody", "Notes", datetime(2026, 12, 14, 9, 0))
    entry = a.add("next", "Notes", datetime(2026, 12, 14, 9, 1))
    assert entry.path.read_text().endswith('next\n\n"Dec 14, 9:01 AM 2026" "Notes"\n')


def test_replace_rewrites_in_place(tmp_path):
    a = archive(tmp_path)
    at = datetime(2026, 12, 14, 9, 0)
    first = a.add("hello wor", "X", at)
    a.replace(first, "hello world, extended")
    text = first.path.read_text()
    assert "hello wor\n" not in text
    assert text.count('"X"') == 1
    assert "hello world, extended" in text


def test_save_image_avoids_collisions(tmp_path):
    a = archive(tmp_path)
    at = datetime(2026, 12, 14, 15, 42, 7)
    assert a.save_image(b"png", "Chrome", at) == "![](../../../assets/20261214-154207-Chrome.png)"
    assert a.save_image(b"png", "Chrome", at) == "![](../../../assets/20261214-154207-Chrome-2.png)"
    assert (tmp_path / "assets/20261214-154207-Chrome-2.png").read_bytes() == b"png"


def test_app_names_are_path_safe(tmp_path):
    at = datetime(2026, 1, 2)
    assert archive(tmp_path).week_file("A/B: C", at).parts[-4] == "A-B- C"


def test_is_refinement():
    assert is_refinement("hello wor", "hello world")
    assert is_refinement("the quick brown fox", "quick brown")
    assert is_refinement("the quick brown fox jumps", "brown fox jumps over the dog")
    assert not is_refinement("the quick brown fox", "an unrelated sentence")
    assert not is_refinement("", "anything")


def test_source_link_follows_the_meta_line(tmp_path):
    a = archive(tmp_path)
    at = datetime(2026, 12, 16, 10, 2)
    entry = a.add("@a\nhello", "X", at, "https://x.com/a/status/1")
    assert entry.path.read_text().endswith('"Dec 16, 10:02 AM 2026" "X" <https://x.com/a/status/1>\n')
    a.replace(entry, "@a\nhello world")
    assert "hello world\n\n\"Dec 16, 10:02 AM 2026\" \"X\" <https://x.com/a/status/1>" in entry.path.read_text()

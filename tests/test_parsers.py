from highlighter.parsers import classify_url, clean, clean_x_post, source_link


def test_classify_url():
    assert classify_url("https://x.com/jack/status/20", "Chrome") == "X"
    assert classify_url("https://mobile.twitter.com/jack", "Safari") == "X"
    assert classify_url("https://www.youtube.com/watch?v=abc", "Arc") == "YouTube"
    assert classify_url("https://youtu.be/abc", "Brave") == "YouTube"
    assert classify_url("https://example.com/x.com", "Chrome") == "Chrome"
    assert classify_url("https://notx.com", "Chrome") == "Chrome"
    assert classify_url(None, "Safari") == "Safari"


def test_x_header_is_stripped():
    raw = "Jack Dorsey\n\n@jack\n·\n2h\njust setting up my twttr"
    assert clean_x_post(raw) == "@jack\njust setting up my twttr"


def test_x_multiline_body_and_date_time():
    raw = "Some Name 🚀\n\n@some_name\n·\nDec 3\nline one\n\nline two\n"
    assert clean_x_post(raw) == "@some_name\nline one\n\nline two"


def test_x_thread_cleans_every_header():
    raw = "A\n\n@a\n·\n5m\nfirst\nB\n\n@b\n·\n1h\nsecond"
    assert clean_x_post(raw) == "@a\nfirst\n\n@b\nsecond"


def test_x_body_only_is_untouched():
    assert clean_x_post("just the body, mentioning\n@someone\nhere") == "just the body, mentioning\n@someone\nhere"


def test_clean_only_parses_x():
    raw = "Jack\n\n@jack\n·\n2h\nbody"
    assert clean(raw, "Chrome") == raw
    assert clean(raw + "\r\n", "X") == "@jack\nbody"


def test_post_page_header_without_time():
    raw = "Jane Doe\n@janedoe\na short post"
    tab = "https://x.com/janedoe/status/123"
    assert clean_x_post(raw, tab) == "@janedoe\na short post"


def test_mention_on_its_own_line_keeps_the_line_above():
    raw = "thanks to\n@someone\nfor this"
    assert clean_x_post(raw) == raw
    assert clean_x_post(raw, "https://x.com/home") == raw
    assert clean_x_post(raw, "https://x.com/author/status/1") == raw


TIMELINE_HTML = (
    '<a href="https://x.com/sample_user" role="link">Sample</a>'
    '<a href="https://x.com/sample_user/status/1867000000000000001"><time>2h</time></a>'
    '<div>see <a href="https://x.com/other/status/1867000000000000009">this</a></div>'
)


def test_source_link_from_timeline_html():
    content = "@sample_user\nhello there"
    url = source_link("X", "https://x.com/home", TIMELINE_HTML, content)
    assert url == "https://x.com/sample_user/status/1867000000000000001"


def test_source_link_accepts_relative_hrefs():
    html = '<a href="/sample_user/status/42/analytics">x</a>'
    assert source_link("X", "https://x.com/home", html, "@sample_user\nbody") == "https://x.com/sample_user/status/42"


def test_source_link_from_post_page():
    tab = "https://x.com/janedoe/status/123?s=20"
    assert source_link("X", tab, None, "@janedoe\nbody") == "https://x.com/janedoe/status/123"
    assert source_link("X", tab, None, "body only") == "https://x.com/janedoe/status/123"
    assert source_link("X", tab, None, "@someone_else\nreply") is None


def test_source_link_skips_feeds_and_foreign_links():
    assert source_link("X", "https://x.com/home", TIMELINE_HTML, "body only") is None
    assert source_link("X", "https://x.com/home", None, "@sample_user\nbody") is None


def test_source_link_for_other_sources():
    assert source_link("YouTube", "https://youtube.com/watch?v=1", None, "t") == "https://youtube.com/watch?v=1"
    assert source_link("Notes", None, None, "t") is None

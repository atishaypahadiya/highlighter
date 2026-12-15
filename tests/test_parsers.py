from highlighter.parsers import classify_url, clean, clean_x_post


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

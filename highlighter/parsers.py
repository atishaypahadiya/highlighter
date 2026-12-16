import re
import subprocess
from dataclasses import dataclass
from urllib.parse import urlparse

BROWSERS = {
    "com.google.Chrome": "Chrome",
    "company.thebrowser.Browser": "Arc",
    "com.apple.Safari": "Safari",
    "com.brave.Browser": "Brave",
}

# Safari names the tab differently from the Chromium family.
_URL_SCRIPT = {
    "com.apple.Safari": 'tell application id "{id}" to return URL of current tab of front window',
}
_CHROMIUM_URL_SCRIPT = 'tell application id "{id}" to return URL of active tab of front window'

SITES = {
    "x.com": "X",
    "twitter.com": "X",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
}


@dataclass(frozen=True)
class Source:
    label: str
    app_name: str
    bundle_id: str
    pid: int
    url: str | None = None

    @property
    def is_browser(self) -> bool:
        return self.bundle_id in BROWSERS


def classify_url(url: str | None, browser: str) -> str:
    host = (urlparse(url).hostname or "").lower() if url else ""
    for domain, label in SITES.items():
        if host == domain or host.endswith("." + domain):
            return label
    return browser


def browser_url(bundle_id: str, timeout: float = 1.5) -> str | None:
    script = _URL_SCRIPT.get(bundle_id, _CHROMIUM_URL_SCRIPT).format(id=bundle_id)
    try:
        out = subprocess.run(
            ["osascript", "-e", script], capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip() or None


def _focused_app():
    # NSWorkspace's answer is refreshed by notifications and can lag behind a fast app switch;
    # the accessibility focus is queried live from the window server.
    from AppKit import NSRunningApplication, NSWorkspace
    from ApplicationServices import (
        AXUIElementCopyAttributeValue,
        AXUIElementCreateSystemWide,
        AXUIElementGetPid,
        kAXErrorSuccess,
        kAXFocusedApplicationAttribute,
    )

    err, focused = AXUIElementCopyAttributeValue(
        AXUIElementCreateSystemWide(), kAXFocusedApplicationAttribute, None
    )
    if err == kAXErrorSuccess and focused is not None:
        err, pid = AXUIElementGetPid(focused, None)
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if err == 0 else None
        if app is not None:
            return app
    return NSWorkspace.sharedWorkspace().frontmostApplication()


def frontmost() -> Source:
    app = _focused_app()
    name = str(app.localizedName() or "Unknown")
    bundle_id = str(app.bundleIdentifier() or "")
    pid = int(app.processIdentifier())
    if bundle_id in BROWSERS:
        url = browser_url(bundle_id)
        return Source(classify_url(url, BROWSERS[bundle_id]), name, bundle_id, pid, url)
    return Source(name, name, bundle_id, pid)


_HANDLE = re.compile(r"^@[A-Za-z0-9_]{1,15}$")
_RELATIVE_TIME = re.compile(
    r"^(now|just now|\d{1,2}\s?[smhd]|[A-Z][a-z]{2} \d{1,2}(, \d{4})?|\d{1,2} [A-Z][a-z]{2}( \d{4})?)$",
    re.IGNORECASE,
)


def _next_filled(lines: list[str], i: int) -> int:
    while i < len(lines) and not lines[i].strip():
        i += 1
    return i


def _header_at(lines: list[str], i: int) -> tuple[str, int] | None:
    """If an `@handle / · / <time>` header starts at line i, return the handle and the index after it."""
    handle = lines[i].strip()
    if not _HANDLE.match(handle):
        return None
    dot = _next_filled(lines, i + 1)
    if dot >= len(lines) or lines[dot].strip() != "·":
        return None
    when = _next_filled(lines, dot + 1)
    if when >= len(lines) or not _RELATIVE_TIME.match(lines[when].strip()):
        return None
    return handle, when + 1


def _page_author(tab_url: str | None) -> str | None:
    match = _STATUS_PATH.match(urlparse(tab_url).path) if tab_url else None
    return match.group(1).lower() if match else None


def _drop_leading_name(lines: list[str], tab_url: str | None) -> list[str]:
    """Drop the name from the `Name / @handle` header X copies for the main post on its own page.

    That header has no `· time` line, so it looks just like a sentence followed by an @mention
    on its own line; only a tab showing that handle's post tells the two apart.
    """
    first = _next_filled(lines, 0)
    second = _next_filled(lines, first + 1)
    if second >= len(lines) or _HANDLE.match(lines[first].strip()):
        return lines
    handle = lines[second].strip()
    if _HANDLE.match(handle) and handle[1:].lower() == _page_author(tab_url):
        return lines[second:]
    return lines


def clean_x_post(text: str, tab_url: str | None = None) -> str:
    """Collapse each `Name / @handle / · / time` header to `@handle`, so threads clean too."""
    lines = _drop_leading_name(text.replace("\r\n", "\n").split("\n"), tab_url)
    out: list[str] = []
    i = 0
    while i < len(lines):
        header = _header_at(lines, i)
        if header is None:
            out.append(lines[i])
            i += 1
            continue
        handle, i = header
        while out and not out[-1].strip():
            out.pop()
        if out:
            out.pop()  # display name
        while out and not out[-1].strip():
            out.pop()
        if out:
            out.append("")
        out.append(handle)
        i = _next_filled(lines, i)
    return "\n".join(out).strip()


def clean(text: str, label: str, tab_url: str | None = None) -> str:
    text = text.replace("\r\n", "\n").strip()
    return clean_x_post(text, tab_url) if label == "X" else text


_STATUS_PATH = re.compile(r"^/([A-Za-z0-9_]{1,15})/status/(\d+)")
_STATUS_HREF = re.compile(
    r'href="(?:https?://(?:www\.|mobile\.)?(?:x|twitter)\.com)?/([A-Za-z0-9_]{1,15})/status/(\d+)'
)


def _status_url(user: str, post_id: str) -> str:
    return f"https://x.com/{user}/status/{post_id}"


def source_link(label: str, tab_url: str | None, html: str | None, content: str) -> str | None:
    """Where a clip came from: the post itself for X, the page for other sites, nothing for apps."""
    if label != "X":
        return tab_url
    first = content.split("\n", 1)[0].strip()
    handle = first[1:].lower() if _HANDLE.match(first) else None
    # The copied HTML carries each post's timestamp link; matching the handle skips links
    # inside the post, like a quoted post, that belong to someone else.
    if handle:
        for user, post_id in _STATUS_HREF.findall(html or ""):
            if user.lower() == handle:
                return _status_url(user, post_id)
    match = _STATUS_PATH.match(urlparse(tab_url).path) if tab_url else None
    if match and handle in (None, match.group(1).lower()):
        return _status_url(*match.groups())
    return None

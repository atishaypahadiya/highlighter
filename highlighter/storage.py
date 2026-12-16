import os
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

MONTHS = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# Matching the exact heading shape (not any "## ") keeps a clip that contains Markdown
# headings from being mistaken for a day boundary.
_DAY_HEADING = re.compile(r"^## (Mon|Tue|Wed|Thu|Fri|Sat|Sun), [A-Z][a-z]{2} \d{2}$")

# Dashes, not backticks: a line of backticks opens a Markdown code block and swallows the clips after it.
SEPARATOR = "-" * 80


@dataclass(frozen=True)
class Entry:
    path: Path
    block: str
    app: str
    content: str
    at: datetime
    url: str | None = None


def safe_name(name: str) -> str:
    return re.sub(r'[/:\\\x00-\x1f]', "-", name).strip(" .") or "Unknown"


def day_heading(at: datetime) -> str:
    return f"## {at:%a, %b %d}"


def _insert(doc: str, heading: str, block: str) -> str:
    lines = doc.rstrip("\n").split("\n") if doc.strip() else []
    if heading not in lines:
        lines += ([""] if lines else []) + [heading, "", block]
        return "\n".join(lines) + "\n"
    start = lines.index(heading)
    end = next(
        (k for k in range(start + 1, len(lines)) if _DAY_HEADING.match(lines[k])),
        len(lines),
    )
    section = lines[:end]
    while section and not section[-1].strip():
        section.pop()
    rest = lines[end:]
    divider = ["", SEPARATOR] if len(section) > start + 1 else []
    return "\n".join(section + divider + ["", block] + ([""] + rest if rest else [])) + "\n"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".", suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


class Archive:
    def __init__(self, root: Path, timestamp_format: str):
        self.root = root
        self.timestamp_format = timestamp_format

    def week_file(self, app: str, at: datetime) -> Path:
        # %W (Monday-start weeks) keeps the week inside the calendar year of the folder above it.
        month = f"{at.month:02d}-{MONTHS[at.month]}"
        return self.root / safe_name(app) / f"{at:%Y}" / month / f"W{at:%W}.md"

    def render(self, content: str, app: str, at: datetime, url: str | None = None) -> str:
        meta = f'"{at.strftime(self.timestamp_format)}" "{app}"'
        return f"{content}\n\n{meta} <{url}>" if url else f"{content}\n\n{meta}"

    def add(self, content: str, app: str, at: datetime, url: str | None = None) -> Entry:
        path = self.week_file(app, at)
        block = self.render(content, app, at, url)
        doc = path.read_text() if path.exists() else ""
        _write_atomic(path, _insert(doc, day_heading(at), block))
        return Entry(path, block, app, content, at, url)

    def replace(self, entry: Entry, content: str, url: str | None = None) -> Entry:
        """Rewrite a previous entry in place, keeping its original timestamp."""
        url = url or entry.url
        doc = entry.path.read_text() if entry.path.exists() else ""
        idx = doc.rfind(entry.block)
        if idx < 0:
            return self.add(content, entry.app, entry.at, url)
        block = self.render(content, entry.app, entry.at, url)
        _write_atomic(entry.path, doc[:idx] + block + doc[idx + len(entry.block):])
        return Entry(entry.path, block, entry.app, content, entry.at, url)

    def save_image(self, png: bytes, app: str, at: datetime) -> str:
        assets = self.root / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        stem = f"{at:%Y%m%d-%H%M%S}-{safe_name(app)}"
        path, n = assets / f"{stem}.png", 2
        while path.exists():
            path, n = assets / f"{stem}-{n}.png", n + 1
        path.write_bytes(png)
        return f"![](../../../assets/{path.name})"


def _squash(text: str) -> str:
    return " ".join(text.split())


def is_refinement(previous: str, new: str, min_overlap: int = 12) -> bool:
    """True when `new` extends, trims or slides across `previous` rather than being a new clip."""
    a, b = _squash(previous), _squash(new)
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    need = min(min_overlap, len(a), len(b))
    for k in range(min(len(a), len(b)), need - 1, -1):
        if a.endswith(b[:k]) or b.endswith(a[:k]):
            return True
    return False

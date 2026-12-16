import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass(frozen=True)
class Config:
    archive_dir: Path
    refine_window_seconds: float = 6.0
    toast_seconds: float = 1.0
    timestamp_format: str = "%b %d, %-I:%M %p %Y"


def load(path: Path | None = None) -> Config:
    path = path or Path(os.environ.get("HIGHLIGHTER_CONFIG", DEFAULT_PATH))
    raw = tomllib.loads(path.read_text()) if path.exists() else {}
    return Config(
        archive_dir=Path(raw.get("archive_dir", "~/highlighter")).expanduser(),
        refine_window_seconds=float(raw.get("refine_window_seconds", 6)),
        toast_seconds=float(raw.get("toast_seconds", 1.0)),
        timestamp_format=raw.get("timestamp_format", Config.timestamp_format),
    )


def enclosing_repo(path: Path) -> Path | None:
    """The Git work tree containing `path`, if any."""
    path = path.expanduser().resolve()
    return next((p for p in (path, *path.parents) if (p / ".git").exists()), None)

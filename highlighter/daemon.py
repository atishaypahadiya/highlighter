import argparse
import hashlib
import os
import plistlib
import queue
import subprocess
import sysconfig
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import objc
from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
from ApplicationServices import AXIsProcessTrustedWithOptions, kAXTrustedCheckOptionPrompt
from PyObjCTools import AppHelper
from Quartz import (
    CFMachPortCreateRunLoopSource,
    CFRunLoopAddSource,
    CFRunLoopGetMain,
    CGEventGetFlags,
    CGEventGetIntegerValueField,
    CGEventMaskBit,
    CGEventTapCreate,
    CGEventTapEnable,
    kCFRunLoopCommonModes,
    kCGEventFlagMaskAlternate,
    kCGEventFlagMaskCommand,
    kCGEventFlagMaskControl,
    kCGEventFlagMaskShift,
    kCGEventKeyDown,
    kCGEventKeyUp,
    kCGEventSourceUserData,
    kCGEventTapDisabledByTimeout,
    kCGEventTapDisabledByUserInput,
    kCGEventTapOptionDefault,
    kCGHeadInsertEventTap,
    kCGKeyboardEventAutorepeat,
    kCGKeyboardEventKeycode,
    kCGSessionEventTap,
)

from . import capture, parsers
from .config import Config, enclosing_repo, load
from .storage import Archive, Entry, is_refinement
from .toast import Toast

KEY_A = 0
MODIFIERS = kCGEventFlagMaskAlternate | kCGEventFlagMaskCommand | kCGEventFlagMaskControl | kCGEventFlagMaskShift
LABEL = "local.highlighter"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
EX_CONFIG = 78


def accessibility_granted(prompt: bool) -> bool:
    return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: prompt}))


def print_setup_help(waiting: bool) -> None:
    if waiting:
        where = f"Add and turn on {_gui_python().parents[2]} (shown as \"Python\")."
        after = "highlighter starts by itself within a few seconds of the switch going on."
    else:
        terminals = {"Apple_Terminal": "Terminal", "iTerm.app": "iTerm", "vscode": "Visual Studio Code"}
        host = os.environ.get("TERM_PROGRAM", "")
        where = f"Turn on {terminals.get(host, host or 'your terminal app')} in the list."
        after = "Then run highlighter again."
    print(
        "highlighter needs Accessibility permission to see Option+A and read selected text.\n\n"
        "  1. Open System Settings → Privacy & Security → System & App Protection Override\n"
        "     (Accessibility on macOS before 27.3).\n"
        f"  2. {where}\n"
        f"  3. {after}\n",
        file=sys.stderr,
    )


class Highlighter:
    def __init__(self, config: Config):
        self.config = config
        self.archive = Archive(config.archive_dir, config.timestamp_format)
        self.toast = Toast(config.toast_seconds)
        self.jobs: queue.Queue[float] = queue.Queue()
        self.last: Entry | None = None
        self.last_at = 0.0
        self.last_image: str | None = None
        self.swallow_key_up = False
        self.tap = None

    def notify(self, text: str) -> None:
        AppHelper.callAfter(self.toast.show, text)

    def on_event(self, proxy, kind, event, refcon):
        if kind in (kCGEventTapDisabledByTimeout, kCGEventTapDisabledByUserInput):
            CGEventTapEnable(self.tap, True)
            return event
        if CGEventGetIntegerValueField(event, kCGEventSourceUserData) == capture.SYNTHETIC_MARK:
            return event
        if CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode) != KEY_A:
            return event
        if kind == kCGEventKeyUp and self.swallow_key_up:
            self.swallow_key_up = False
            return None
        if kind != kCGEventKeyDown or CGEventGetFlags(event) & MODIFIERS != kCGEventFlagMaskAlternate:
            return event
        # Swallowing the event stops the app from also typing "å".
        self.swallow_key_up = True
        if not CGEventGetIntegerValueField(event, kCGKeyboardEventAutorepeat):
            self.jobs.put(time.monotonic())
        return None

    def worker(self) -> None:
        while True:
            pressed = self.jobs.get()
            with objc.autorelease_pool():
                try:
                    self.handle(pressed)
                except Exception as exc:  # the daemon must outlive one bad capture
                    print(f"capture failed: {exc!r}", file=sys.stderr)
                    self.notify("Not saved")

    def handle(self, pressed: float) -> None:
        now = datetime.now()
        source = parsers.frontmost()
        # Web selections span many accessibility nodes, and AX often returns only the focused
        # node's slice without line breaks; the copied text keeps the layout the X parser needs.
        clip = capture.grab(source.pid, prefer_copy=source.is_browser)

        if clip.text:
            content = parsers.clean(clip.text, source.label, source.url)
            url = parsers.source_link(source.label, source.url, clip.html, content)
            self.save_text(content, source.label, url, now, pressed)
            return
        png, from_clipboard = clip.png, False
        if png is None:
            png, from_clipboard = capture.clipboard_png(), True
        if png is None:
            self.notify("Nothing selected")
            return
        digest = hashlib.sha256(png).hexdigest()
        if from_clipboard and digest == self.last_image:
            self.notify("Already saved")
            return
        markdown = self.archive.save_image(png, source.label, now)
        url = parsers.source_link(source.label, source.url, None, "")
        self.last, self.last_image = self.archive.add(markdown, source.label, now, url), digest
        self.last_at = pressed
        self.notify(f"Saved · {source.label}")

    def save_text(self, content: str, app: str, url: str | None, now: datetime, pressed: float) -> None:
        prev = self.last
        refine = (
            prev is not None
            and prev.app == app
            and not prev.content.startswith("![](")
            and pressed - self.last_at <= self.config.refine_window_seconds
            and is_refinement(prev.content, content)
        )
        if refine:
            self.last = self.archive.replace(prev, content, url)
        else:
            self.last = self.archive.add(content, app, now, url)
        self.last_at = pressed
        self.notify(f"Saved · {app}")

    def run(self) -> None:
        mask = CGEventMaskBit(kCGEventKeyDown) | CGEventMaskBit(kCGEventKeyUp)
        self.tap = CGEventTapCreate(
            kCGSessionEventTap, kCGHeadInsertEventTap, kCGEventTapOptionDefault, mask, self.on_event, None
        )
        if self.tap is None:
            print_setup_help(waiting=False)
            sys.exit(EX_CONFIG)
        source = CFMachPortCreateRunLoopSource(None, self.tap, 0)
        CFRunLoopAddSource(CFRunLoopGetMain(), source, kCFRunLoopCommonModes)
        CGEventTapEnable(self.tap, True)
        threading.Thread(target=self.worker, daemon=True).start()

        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        print(f"highlighter: Option+A saves to {self.config.archive_dir}", file=sys.stderr)
        AppHelper.runConsoleEventLoop(installInterrupt=True)


def _gui_python() -> Path:
    """The framework's Python.app executable, which is what the permission switch is granted to."""
    app = Path(sys.base_prefix) / "Resources/Python.app/Contents/MacOS/Python"
    return app if app.exists() else Path(sys.executable)


def install() -> None:
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    log = Path.home() / "Library/Logs/highlighter.log"
    project = Path(__file__).resolve().parent.parent
    python = _gui_python()
    plist = {
        "Label": LABEL,
        # launchd makes the program it spawns responsible for permissions. The venv's python is
        # a stub macOS checks separately from Python.app, so start Python.app directly and hand
        # it the venv's packages instead.
        "ProgramArguments": [str(python), "-m", "highlighter.daemon", "run"],
        "EnvironmentVariables": {"PYTHONPATH": f"{project}:{sysconfig.get_paths()['purelib']}"},
        "WorkingDirectory": str(project),
        "RunAtLoad": True,
        # Restart after a crash, but not after a clean quit.
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 30,
        "StandardErrorPath": str(log),
        "StandardOutPath": str(log),
    }
    PLIST.write_bytes(plistlib.dumps(plist))
    uid = os.getuid()
    subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(PLIST)], capture_output=True)
    subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(PLIST)], check=True)
    print(f"Installed {PLIST}\nLogs: {log}")
    print(f"If it isn't allowed yet, add {python.parents[2]} under System & App Protection Override.")


def uninstall() -> None:
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST)], capture_output=True)
    PLIST.unlink(missing_ok=True)
    print(f"Removed {PLIST}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="highlighter")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "install", "uninstall"])
    parser.add_argument("--config", type=Path, help="path to config.toml")
    args = parser.parse_args()

    if args.command == "install":
        return install()
    if args.command == "uninstall":
        return uninstall()

    config = load(args.config)
    # Clips are personal; inside a repo one `git add .` would publish them.
    if repo := enclosing_repo(config.archive_dir):
        print(f"Refusing to start: archive_dir {config.archive_dir} is inside the Git repo {repo}.", file=sys.stderr)
        sys.exit(EX_CONFIG)

    if not accessibility_granted(prompt=True):
        waiting = not sys.stdin.isatty()
        print_setup_help(waiting)
        if not waiting:
            sys.exit(EX_CONFIG)
        # As a login agent nobody is there to rerun it, so wait for the grant instead of exiting;
        # prompting once per start also puts Python in the Accessibility list to switch on.
        while not accessibility_granted(prompt=False):
            time.sleep(5)
        print("Accessibility granted.", file=sys.stderr)
    Highlighter(config).run()


if __name__ == "__main__":
    main()

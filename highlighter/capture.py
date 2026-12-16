import time
from dataclasses import dataclass

from AppKit import (
    NSBitmapImageFileTypePNG,
    NSBitmapImageRep,
    NSPasteboard,
    NSPasteboardItem,
    NSPasteboardTypeHTML,
    NSPasteboardTypePNG,
    NSPasteboardTypeString,
    NSPasteboardTypeTIFF,
)
from ApplicationServices import (
    AXUIElementCopyAttributeValue,
    AXUIElementCreateApplication,
    AXUIElementSetMessagingTimeout,
    kAXErrorSuccess,
    kAXFocusedUIElementAttribute,
    kAXSelectedTextAttribute,
)
from Quartz import (
    CGEventCreateKeyboardEvent,
    CGEventPost,
    CGEventSetFlags,
    CGEventSetIntegerValueField,
    CGEventSourceCreate,
    kCGEventFlagMaskCommand,
    kCGEventSourceStatePrivate,
    kCGEventSourceUserData,
    kCGHIDEventTap,
)

KEY_C = 8
# Tags our synthetic Cmd+C so the event tap can recognise and ignore it.
SYNTHETIC_MARK = 0x484C4954
IMAGE_TYPES = [NSPasteboardTypePNG, NSPasteboardTypeTIFF, "public.jpeg", "public.heic"]


@dataclass(frozen=True)
class Clip:
    text: str | None = None
    png: bytes | None = None
    html: str | None = None


def ax_selected_text(pid: int) -> str | None:
    app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 0.5)
    err, focused = AXUIElementCopyAttributeValue(app, kAXFocusedUIElementAttribute, None)
    if err != kAXErrorSuccess or focused is None:
        return None
    err, text = AXUIElementCopyAttributeValue(focused, kAXSelectedTextAttribute, None)
    if err != kAXErrorSuccess or not text or not str(text).strip():
        return None
    return str(text)


def _snapshot(pb) -> list[dict[str, bytes]]:
    items = []
    for item in pb.pasteboardItems() or []:
        data = {}
        for t in item.types():
            d = item.dataForType_(t)
            if d is not None:
                data[str(t)] = d
        items.append(data)
    return items


def _restore(pb, items: list[dict]) -> None:
    pb.clearContents()
    restored = []
    for data in items:
        item = NSPasteboardItem.alloc().init()
        for t, d in data.items():
            item.setData_forType_(d, t)
        restored.append(item)
    if restored:
        pb.writeObjects_(restored)


def _post_cmd_c() -> None:
    # A private source keeps the user's still-held Option key out of the synthetic event.
    source = CGEventSourceCreate(kCGEventSourceStatePrivate)
    for down in (True, False):
        event = CGEventCreateKeyboardEvent(source, KEY_C, down)
        CGEventSetFlags(event, kCGEventFlagMaskCommand)
        CGEventSetIntegerValueField(event, kCGEventSourceUserData, SYNTHETIC_MARK)
        CGEventPost(kCGHIDEventTap, event)


def png_from(pb) -> bytes | None:
    for t in IMAGE_TYPES:
        data = pb.dataForType_(t)
        if data is None:
            continue
        if t == NSPasteboardTypePNG:
            return bytes(data)
        rep = NSBitmapImageRep.imageRepWithData_(data)
        if rep is not None:
            png = rep.representationUsingType_properties_(NSBitmapImageFileTypePNG, {})
            if png is not None:
                return bytes(png)
    return None


def copy_selection(timeout: float = 0.5) -> Clip:
    """Send Cmd+C, read what the app copied, then put the user's clipboard back exactly."""
    pb = NSPasteboard.generalPasteboard()
    saved = _snapshot(pb)
    before = pb.changeCount()
    _post_cmd_c()
    deadline = time.monotonic() + timeout
    while pb.changeCount() == before and time.monotonic() < deadline:
        time.sleep(0.01)
    if pb.changeCount() == before:
        return Clip()
    try:
        text = pb.stringForType_(NSPasteboardTypeString)
        if text and str(text).strip():
            html = pb.stringForType_(NSPasteboardTypeHTML)
            return Clip(text=str(text), html=str(html) if html else None)
        return Clip(png=png_from(pb))
    finally:
        _restore(pb, saved)


def clipboard_png() -> bytes | None:
    return png_from(NSPasteboard.generalPasteboard())


def grab(pid: int, prefer_copy: bool) -> Clip:
    """Selected text (or a copied selection image), trying AX and Cmd+C in the given order."""
    if not prefer_copy and (text := ax_selected_text(pid)):
        return Clip(text=text)
    clip = copy_selection()
    if clip.text or clip.png:
        return clip
    if prefer_copy and (text := ax_selected_text(pid)):
        return Clip(text=text)
    return Clip()

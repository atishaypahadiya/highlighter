from AppKit import (
    NSBackingStoreBuffered,
    NSBox,
    NSBoxCustom,
    NSColor,
    NSFont,
    NSMakeRect,
    NSPanel,
    NSScreen,
    NSStatusWindowLevel,
    NSTextField,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindowStyleMaskBorderless,
    NSWindowStyleMaskNonactivatingPanel,
)
from PyObjCTools import AppHelper

MARGIN = 16
PAD_X, HEIGHT = 12, 26


class Toast:
    """A black hairline panel in the top-right corner. Main thread only."""

    def __init__(self, seconds: float):
        self.seconds = seconds
        self.panel = None
        self.label = None
        self.generation = 0

    def _build(self):
        panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 100, HEIGHT),
            NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel,
            NSBackingStoreBuffered,
            False,
        )
        panel.setLevel_(NSStatusWindowLevel)
        panel.setOpaque_(True)
        panel.setBackgroundColor_(NSColor.blackColor())
        panel.setHasShadow_(False)
        panel.setIgnoresMouseEvents_(True)
        panel.setHidesOnDeactivate_(False)
        panel.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        view = NSBox.alloc().initWithFrame_(NSMakeRect(0, 0, 100, HEIGHT))
        view.setBoxType_(NSBoxCustom)
        view.setTitlePosition_(0)
        view.setContentViewMargins_((0, 0))
        view.setFillColor_(NSColor.blackColor())
        view.setBorderColor_(NSColor.whiteColor())
        view.setBorderWidth_(0.5)
        view.setCornerRadius_(0)
        panel.setContentView_(view)

        label = NSTextField.labelWithString_("")
        label.setFont_(NSFont.systemFontOfSize_(12))
        label.setTextColor_(NSColor.whiteColor())
        view.contentView().addSubview_(label)
        self.panel, self.label = panel, label

    def show(self, text: str) -> None:
        if self.panel is None:
            self._build()
        self.label.setStringValue_(text)
        self.label.sizeToFit()
        lw, lh = self.label.frame().size.width, self.label.frame().size.height
        width = lw + 2 * PAD_X
        visible = (NSScreen.mainScreen() or NSScreen.screens()[0]).visibleFrame()
        x = visible.origin.x + visible.size.width - width - MARGIN
        y = visible.origin.y + visible.size.height - HEIGHT - MARGIN
        self.panel.setFrame_display_(NSMakeRect(x, y, width, HEIGHT), True)
        self.label.setFrameOrigin_((PAD_X, (HEIGHT - lh) / 2))
        self.panel.orderFrontRegardless()

        self.generation += 1
        mine = self.generation
        AppHelper.callLater(self.seconds, self._hide, mine)

    def _hide(self, generation: int) -> None:
        if generation == self.generation:
            self.panel.orderOut_(None)

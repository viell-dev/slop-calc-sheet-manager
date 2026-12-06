"""Calc and toolkit helpers shared by the panel's parts. Only the panel uses them.

Linux disabled buttons use VCL painting (#166): GTK3's native path with LibreOfficeTheme=1
paints a solid DisableColor over the label, also in a plain UNO dialog without the extension
(official 26.8.1.1 and Arch 26.8.1-2). The supported NativeWidgetLook peer property avoids it
without enabling a command. Restore native painting when enabled. UNO exposes no active VCL
backend name, so other Linux backends share this disabled-face fallback; do not guess from the
desktop or change application settings. Revisit after the native theme-enabled control passes
in a fixed host. Windows/macOS painting is unchanged.
"""

import _thread
import contextlib
import sys
import time
import traceback
from collections.abc import Callable
from typing import Any

import uno
import unohelper
from com.sun.star.awt import XCallback
from com.sun.star.beans import PropertyValue
from com.sun.star.frame import XStatusListener
from com.sun.star.util import URL

from sheet_manager.sheet_list import SheetRow, tab_color

ERRORBOX = uno.Enum("com.sun.star.awt.MessageBoxType", "ERRORBOX")
BUTTONS_OK = uno.getConstantByName("com.sun.star.awt.MessageBoxButtons.BUTTONS_OK")


def report(where: str) -> None:
    """Log an unexpected error; a callback must never raise into LibreOffice.

    Logging can fail too, for example on a closed stderr, and that must not escape either:
    the own-move markers call this inside Calc's Undo (#91).
    """
    with contextlib.suppress(Exception):
        print(f"Sheet Manager: {where} failed", file=sys.stderr)
        traceback.print_exc()


def is_document_shared(document: Any) -> bool:
    """Read Calc's sharing flag from the document settings."""
    settings = document.createInstance("com.sun.star.document.Settings")
    return bool(settings.getPropertyValue("IsDocumentShared"))


def prop(name, value):
    item = PropertyValue()
    item.Name, item.Value = name, value
    return item


def configuration_access(context: Any, path: str) -> Any:
    """Open a read-only configuration node. Its caller owns disposal."""
    provider = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.configuration.ConfigurationProvider", context
    )
    return provider.createInstanceWithArguments(
        "com.sun.star.configuration.ConfigurationAccess", (prop("nodepath", path),)
    )


def enable_button(button: Any, enabled: bool) -> None:
    """Apply the real state first, then choose the Linux disabled paint route."""
    button.getModel().Enabled = enabled
    if sys.platform.startswith("linux"):
        peer = button.getPeer()
        if peer.getProperty("NativeWidgetLook") != enabled:
            peer.setProperty("NativeWidgetLook", enabled)


class _Callback(unohelper.Base, XCallback):
    def __init__(self, function, where):
        self._function = function
        self._where = where

    def notify(self, data):
        try:
            self._function()
        except Exception:
            report(self._where)


def start_thread(function: Callable[[], None], where: str) -> None:
    """Run `function` on a new thread, without waiting for the thread to start.

    `threading.Thread.start` waits until the new thread runs. That thread's first Python steps
    can run the garbage collector, which can release UNO objects whose destructors wait for
    LibreOffice's main lock. Listeners and the main thread hold that lock, so a thread they
    started that way never started, and neither side went on: Calc hung (#55). A thread started
    here waits for the lock instead, until its holder is done. Never start one with `threading`.
    """

    def run() -> None:
        try:
            function()
        except Exception:
            report(where)

    _thread.start_new_thread(run, ())


class Later:
    """Work posted after a delay, unless cancelled first."""

    def __init__(self) -> None:
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True


class MainThread:
    """Run work later on LibreOffice's main thread, as a user event.

    Listener callbacks can arrive on other threads (the UNO bridge, a drag thread on Windows)
    and some run while LibreOffice is in the middle of a change, so they only post work here.
    Toolkit mouse listeners run on the main thread, but VCL releases the solar mutex around
    them; posted work runs there with it held (#269).
    """

    def __init__(self, context):
        self._async = context.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.AsyncCallback", context
        )
        self.closed = False

    def post(self, function: Callable[[], None], where: str = "a deferred update") -> None:
        if not self.closed:
            self._async.addCallback(_Callback(function, where), None)

    def later(self, seconds: float, function: Callable[[], None], where: str) -> Later:
        """Post `function` after `seconds`. The waiting thread only posts (`start_thread`)."""
        handle = Later()

        def wait_then_post() -> None:
            time.sleep(seconds)
            if not handle.cancelled:
                self.post(function, where)

        start_thread(wait_then_post, where)
        return handle


def read_rows(controller, observed) -> list[SheetRow]:
    """The list's rows for a snapshot, read through its retained sheet handles."""
    try:
        active = controller.getActiveSheet().getName()
    except Exception:
        active = None
    rows: list[SheetRow] = []
    for sheet, handle in zip(observed.sheets, observed.handles, strict=True):
        rows.append(
            SheetRow(
                name=sheet.name,
                visible=bool(handle.IsVisible),
                active=sheet.name == active,
                protected=bool(handle.isProtected()),
                scenario=sheet.scenario,
                color=tab_color(handle.TabColor),
            )
        )
    return rows


def selected_tabs_method(context):
    """The reflected selected-tabs getter, reusable for controllers in this context.

    Invoke it on the UI thread, in work posted through `MainThread`: the native getter reads
    this view's mark data and can finish lazy view initialization, without taking the solar
    mutex itself (`ScTabViewObj::getSelectedSheets` in 26.2.1.2 to 26.8.2.2), and toolkit
    mouse listeners run without it (#269). The target controller is supplied separately to
    each invoke.
    """
    reflection = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.reflection.CoreReflection", context
    )
    interface = reflection.forName("com.sun.star.sheet.XSelectedSheetsSupplier")
    return interface.getMethod("getSelectedSheets")


def selected_tabs(context, controller) -> list[int]:
    """Calc's selected sheet tabs. XSelectedSheetsSupplier is unpublished: use reflection."""
    result = selected_tabs_method(context).invoke(controller, ())
    return sorted(result[0])


def command_url(context, command: str):
    url = URL()
    url.Complete = command
    transformer = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.util.URLTransformer", context
    )
    return transformer.parseStrict(url)[1]


def dispatch(context, frame, command: str, arguments=()) -> bool:
    """Dispatch to this frame directly, as LibreOffice's shortcut handling does."""
    url = command_url(context, command)
    dispatcher = frame.queryDispatch(url, "", 0)
    if dispatcher is None:
        return False
    dispatcher.dispatch(url, tuple(arguments))
    return True


class _State(unohelper.Base, XStatusListener):
    def __init__(self):
        self.enabled = False

    def statusChanged(self, State):
        self.enabled = bool(State.IsEnabled)

    def disposing(self, Source):
        pass


def query_command(context, frame, command: str):
    """The frame's dispatcher for a command and its parsed URL; the dispatcher may be None.

    Querying can run code: the frame's dispatch interceptors answer it.
    """
    url = command_url(context, command)
    return url, frame.queryDispatch(url, "", 0)


def command_state(dispatcher, url) -> bool:
    """Whether Calc would run this command now, for its current view and selected tabs.

    Adding a status listener reports the current state at once: the dispatcher queries the
    command's state from the view shell then.
    """
    state = _State()
    dispatcher.addStatusListener(state, url)
    dispatcher.removeStatusListener(state, url)
    return state.enabled


def command_label(context, command: str, fallback: str) -> str:
    """Calc's own label for a command, in LibreOffice's interface language."""
    try:
        commands = context.getValueByName("/singletons/com.sun.star.frame.theUICommandDescription")
        found = {
            item.Name: item.Value
            for item in commands.getByName("com.sun.star.sheet.SpreadsheetDocument").getByName(
                command
            )
        }
    except Exception:
        return fallback
    for key in ("PopupLabel", "Label"):
        if isinstance(found.get(key), str) and found[key]:
            return found[key]
    return fallback


def select_tabs(context, frame, indices: list[int]) -> None:
    """Replace Calc's tab selection; the handler keeps or activates a selected visible sheet."""
    # The handler needs a typed sequence<long>; types-unopy does not declare uno.Any.
    typed = uno.Any("[]long", tuple(indices))  # pyright: ignore[reportAttributeAccessIssue]
    tables = prop("Tables", typed)
    dispatch(context, frame, ".uno:SelectTables", (tables, prop("SynchronMode", True)))


def show_error(peer, title: str, message: str) -> None:
    box = peer.getToolkit().createMessageBox(peer, ERRORBOX, BUTTONS_OK, title, message)
    box.execute()
    box.dispose()

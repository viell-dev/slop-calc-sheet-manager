"""Install into a fresh profile and assert the live sidebar through bundled PyUNO.

Run with LibreOffice's program/python[.exe], never the development venv interpreter.
Choose headless, gtk3, or both with --sessions (default headless, or both with --screenshot);
gtk3 saves a screenshot.
"""

# The runner installs into a new temporary profile, starts only its own office process with a
# unique pipe, and disposes of it afterwards. Rules for changing it:
#
# - Open documents visibly, even in headless runs: hidden documents do not reliably execute Calc
#   commands or undo.
# - Startup retries end before document creation; failed tests are never retried.
# - A new document's window can be maximized after the first geometry request (#9), so
#   `exercise()` repeats that setup until four consecutive measurements agree. Never retry the
#   resize assertions.
# - A terminate request has a time limit, so that a save dialog cannot leave the runner hanging
#   (#40). Keep shared lifecycle changes additive.
# - In painted sessions, close test documents only after they have settled, as `close_writer()`
#   does: LibreOffice crashed when a test closed Writer within milliseconds of opening it (#30),
#   the cause of the intermittent painted abort (#8). The generic fatal message alone is not proof
#   of #8, and it is never allowed in a passing run.
# - A crashed office exits with status 0 on Windows (#48), so the runner copies LibreOffice's own
#   crash dumps from the profile into the results as `crash-*.dmp` and fails a session whose
#   office left one. A retried startup attempt's dumps are kept but do not fail a clean retry.
#   docs/development/native-testing.md#failures-and-shutdown gives the CDB command.
# - `--backtrace` uses LibreOffice's gdb wrapper; validate its trace as well as the wrapper's
#   status. The wrapper bypasses the normal launcher's exit-81 bootstrap restart, so the runner
#   handles that restart once, only before connecting UNO, and keeps the initialization trace.
#   Never extend this startup handling into retrying test assertions or shutdown failures.
# - Before asking the office to terminate, wait until it has run the UNO releases this process
#   sent (`client_releases`): an office that exits while it still runs them crashed at exit
#   (#242). No round trip waits for them, so never replace the marker with a call or a sleep.
# - Failed input polls retain only existing fixture reads/posts, without extra UNO calls (#160).
# - Save completed suites as they finish: an external timeout can bypass Python finally (#162).
# - A session with no progress for `office_process.STALL_SECONDS`, from its launch, fails;
#   its watch tries to save the client and office stacks, then stops the launcher it started
#   (#45). A stall is never retried. Report progress at suite and check boundaries; never use
#   the limit as a test timeout. Hand the gdb wrapper's replacement office to the watch with
#   `StallWatch.follow`, and stop it before any UNO call when the watch refuses it after a
#   stall. A watch closes only before its deadline, so the session records
#   `checks_ended_before_deadline` then. Record what the session observed, not what it implies.
#   Close the watch before `end_office`: its stall is a stalled callback, so shutdown then sends
#   neither the release wait nor the terminate request to an office whose calls stopped.
# - Install only through `add_package`, which records each install's elapsed time and keeps a
#   timeout a failure (#235). Do not raise `INSTALL_SECONDS` without measured normal installs.

import argparse
import importlib.util
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any, cast
from xml.dom import minidom

import uno
import unohelper
from client_releases import settle_releases
from com.sun.star.awt import MouseEvent
from com.sun.star.beans import PropertyValue
from com.sun.star.lang import XEventListener
from input_trace import configure as configure_input_trace
from main_thread import close_after, close_document
from office_process import (
    StallWatch,
    assert_clean_shutdown,
    end_office,
    finish_process,
    normal_startup_restart,
    retain_crash_dumps,
    stop_process,
)
from sheet_list_view import move_buttons, tree_of
from teardown import (
    longest_progress_interval,
    note_progress,
    refuse_after_stall,
    stall_if_idle,
    stalled_callbacks,
    start_session,
)

FACTORY = "dev.viell.sheetmanager.PanelFactory"
DECK = "SheetManagerDeck"
IDENTIFIER = "dev.viell.sheetmanager"
# LibreOffice defect #30: on gtk3, a new Writer window reads the clipboard within milliseconds
# and releases LibreOffice's lock while it waits; closing the document from this process during
# that wait crashes the office (#8). Closing 100 ms or more after loading never crashed.
WRITER_SETTLE_SECONDS = 1.0
# Suites run in one office session, in file-name order, except these, which run after all others
# in this order because they leave session-wide native state behind. test_rename_sheets ends with
# a Find & Replace, after which Calc's sheet-name comparison ignores character width until the
# office restarts (#112).
LAST_SUITES = ("test_rename_sheets",)
# The limit for `unopkg add`. Normal installs took 2 to 6 seconds on GitHub's Linux, Windows and
# macOS runners and 5.5 seconds on a busy Windows laptop; two that exceeded the limit ran while
# that laptop's processors were saturated (#235).
INSTALL_SECONDS = 90


def property_value(name, value):
    item = PropertyValue()
    item.Name, item.Value = name, value
    return item


def suite_order(path: Path) -> tuple[int, str]:
    """File-name order, with `LAST_SUITES` after every other suite."""
    last = LAST_SUITES.index(path.stem) + 1 if path.stem in LAST_SUITES else 0
    return last, path.stem


def stall_record(watch: StallWatch, stall: dict[str, object]) -> dict[str, object]:
    """A session result's record of its stall.

    It holds the watch's evidence and, apart from it, whether the runner stopped waiting before
    the capture finished: that is a fact about the runner's wait, not about the capture.
    """
    record: dict[str, object] = {"office_progress_stall": stall}
    if watch.wait_timed_out:
        record["stall_wait_timed_out"] = True
    return record


def close_writer(writer):
    """Close a Writer document after its start-up toolbar update has had time to finish.

    As `close_document` does, it refuses to start once a callback or the session has stalled.
    """
    time.sleep(WRITER_SETTLE_SECONDS)
    refuse_after_stall("closing a Writer document")
    writer.close(True)


def wait_for(function, description, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = function()
        if result:
            return result
        time.sleep(0.1)
    raise AssertionError(f"Timed out waiting for {description}")


def _text(output):
    if isinstance(output, bytes):
        return output.decode("utf-8", "replace")
    return output or ""


def add_package(installer, profile, package, record, environment=None):
    """Run `unopkg add`, appending its elapsed seconds to `record["install_seconds"]`.

    `record` is a results entry, filled in place so that the time is kept when the install
    fails, and compared with normal installs when it times out (#235). A timeout stays a failure:
    the entry also gets `install_timed_out`, and the error carries unopkg's output so far.
    """
    seconds = cast(list[float], record.setdefault("install_seconds", []))
    started = time.monotonic()
    try:
        return subprocess.run(
            [str(installer), profile, "add", str(package)],
            env=environment,
            capture_output=True,
            text=True,
            timeout=INSTALL_SECONDS,
        )
    except subprocess.TimeoutExpired as expired:
        record["install_timed_out"] = True
        output = _text(expired.stdout) + _text(expired.stderr)
        raise AssertionError(
            f"unopkg add did not finish within {INSTALL_SECONDS} seconds\n{output}"
        ) from None
    finally:
        seconds.append(round(time.monotonic() - started, 3))


def disable_application_updater(profile: Path) -> None:
    """Set the Windows application preference before a painted office can start.

    LibreOffice 26.8.3.1 gates both checking for and applying MAR updates on
    `!rCmdLineArgs.IsHeadless()`. The runner passes `--headless` for headless sessions:
    https://github.com/LibreOffice/core/blob/libreoffice-26.8.3.1/desktop/source/app/app.cxx#L1442-L1517
    """
    registry = profile / "user" / "registrymodifications.xcu"
    namespace = "http://openoffice.org/2001/registry"
    if registry.exists():
        settings = minidom.parse(str(registry))
    else:
        settings = minidom.parseString(f'<oor:items xmlns:oor="{namespace}"/>')
    root = settings.documentElement
    if root is None or root.localName != "items" or root.namespaceURI != namespace:
        raise ValueError(f"Unexpected LibreOffice registry root in {registry}")
    path = "/org.openoffice.Office.Update/Update"
    # A reused profile can already have an explicit setting. Keep its other preferences and
    # their namespace declarations, including prefixes used in attribute values.
    for item in root.getElementsByTagName("item"):
        if item.getAttributeNS(namespace, "path") == path:
            for prop in item.getElementsByTagName("prop"):
                if prop.getAttributeNS(namespace, "name") == "Enabled":
                    item.removeChild(prop)
    override = minidom.parseString(
        f'<item xmlns:oor="{namespace}" oor:path="{path}">'
        '<prop oor:name="Enabled" oor:op="fuse"><value>false</value></prop></item>'
    )
    item = override.documentElement
    assert item is not None
    root.appendChild(settings.importNode(item, True))
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_bytes(settings.toxml(encoding="utf-8"))


@contextmanager
def office_session(
    program,
    package,
    output,
    result,
    *,
    headless,
    backtrace=False,
    startup_attempts=3,
    vcl="gtk3",
    profile_directory=None,
    settings=None,
):
    # `profile_directory` reuses an existing private profile, such as one prepared with unopkg;
    # by default each attempt gets a new one inside its temporary directory. `settings`, the text
    # of a registrymodifications.xcu, is written into each new profile before installation.
    # Retry only startup, before opening documents or making test assertions. Windows
    # occasionally loses soffice.bin just after a successful UNO connection. Such an attempt's
    # crash dumps are kept and listed, but do not fail a session whose retry starts cleanly.
    startup_dumps: list[str] = []
    result["office_startup_crash_dumps"] = startup_dumps  # Filled in place, kept on failure.
    for attempt in range(startup_attempts):
        temporary = tempfile.TemporaryDirectory(prefix="sheet-manager-integration-")
        directory = Path(temporary.name)
        profile_path = profile_directory or directory / "profile"
        profile = "-env:UserInstallation=" + profile_path.as_uri()
        if settings is not None and profile_directory is None:
            (profile_path / "user").mkdir(parents=True)
            (profile_path / "user" / "registrymodifications.xcu").write_text(
                settings, encoding="utf-8"
            )
        if os.name == "nt" and not headless:
            disable_application_updater(profile_path)
        pipe = "sheet_manager_" + uuid.uuid4().hex
        environment = os.environ.copy()
        environment.pop("WAYLAND_DISPLAY", None)
        runtime = directory / "runtime"
        runtime.mkdir(mode=0o700)
        environment["XDG_RUNTIME_DIR"] = str(runtime)
        environment["SAL_USE_VCLPLUGIN"] = "svp" if headless else vcl
        environment["GDK_BACKEND"] = "x11"
        if headless:
            environment.pop("DISPLAY", None)
        suffix = ".exe" if os.name == "nt" else ""
        installer = program / ("unopkg" + suffix)
        # Do not suppress the license here: installation must be noninteractive by metadata.
        install = None
        if package is not None:
            try:
                install = add_package(installer, profile, package, result, environment)
            except AssertionError:
                temporary.cleanup()
                result["failure_stage"] = "install"
                raise
        if install is not None:
            installed = install.stdout + install.stderr
        elif profile_directory is not None:
            installed = "Nothing installed by this session; the caller supplied the profile\n"
        else:
            installed = "Extension not installed\n"
        (output / f"install-{headless}-{attempt}.log").write_text(installed, encoding="utf-8")
        if install is not None and install.returncode:
            temporary.cleanup()
            result["failure_stage"] = "install"
            raise AssertionError(f"Installation failed: {install.stdout}\n{install.stderr}")
        command = [
            str(program / ("soffice" + suffix)),
            profile,
            "--invisible",
            "--norestore",
            "--nologo",
            "--nolockcheck",
            "--nodefault",
            f"--accept=pipe,name={pipe};urp;StarOffice.ComponentContext",
        ]
        if headless:
            command.append("--headless")
        if backtrace:
            command.append("--backtrace")
            # The bundled Python launcher exports paths incompatible with gdb's Python.
            environment.pop("PYTHONHOME", None)
            environment.pop("PYTHONPATH", None)
        trace_path = output / f"gdbtrace-{headless}-{attempt}.log" if backtrace else None
        log_path = output / f"soffice-{headless}-{attempt}.log"
        log = log_path.open("w", encoding="utf-8")
        process = subprocess.Popen(
            command,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=directory,
        )
        # Watch from the launch: a UNO call that never returns, startup's included, would
        # otherwise hold the run until an enclosing limit, without evidence (#45). The watch
        # records the stall, tries to save the stacks, then stops the launcher.
        start_session()
        watch = StallWatch(
            process,
            output,
            f"stall-{headless}-{attempt}",
            expire=stall_if_idle,
            debugger_parent=backtrace,
        ).start()
        try:
            # The stub calls this UNO "Any"; the actual value is a dynamic XComponentContext.
            local = cast(Any, uno.getComponentContext())
            resolver = local.ServiceManager.createInstanceWithContext(
                "com.sun.star.bridge.UnoUrlResolver", local
            )
            deadline = time.monotonic() + 30
            context = None
            restarted = False
            while time.monotonic() < deadline:
                try:
                    context = resolver.resolve(
                        f"uno:pipe,name={pipe};urp;StarOffice.ComponentContext"
                    )
                    break
                except Exception:
                    if process.poll() is not None:
                        generated_trace = directory / "gdbtrace.log"
                        if backtrace and not restarted and generated_trace.exists():
                            trace = generated_trace.read_text(encoding="utf-8", errors="replace")
                            if normal_startup_restart(trace):
                                # Match the normal launcher's profile bootstrap, only before UNO.
                                (output / f"startup-restart-{headless}-{attempt}.log").write_text(
                                    trace,
                                    encoding="utf-8",
                                )
                                result["office_startup_restart"] = 81
                                restarted = True
                                # gdbtrace enables logging before setting overwrite on;
                                # otherwise gdb appends the bootstrap exit to the final trace.
                                generated_trace.unlink()
                                process = subprocess.Popen(
                                    command,
                                    env=environment,
                                    stdin=subprocess.DEVNULL,
                                    stdout=log,
                                    stderr=subprocess.STDOUT,
                                    text=True,
                                    cwd=directory,
                                )
                                if not watch.follow(process):
                                    # The session stalled meanwhile: nothing watches this one,
                                    # so it is stopped before any UNO call reaches it (#45).
                                    stop_process(process)
                                    raise TimeoutError(
                                        "The stall watch had recorded a stall when the gdb "
                                        "wrapper's replacement office started"
                                    ) from None
                                continue
                        raise RuntimeError("Private soffice exited during startup") from None
                    time.sleep(0.1)
            if context is None:
                raise TimeoutError("Private soffice did not expose its unique UNO pipe")
            time.sleep(0.75)
            desktop = context.ServiceManager.createInstanceWithContext(
                "com.sun.star.frame.Desktop", context
            )
            desktop.getComponents().hasElements()  # Detect the post-connect startup crash.
            if watch.stalled:
                raise TimeoutError("The stall watch recorded a stall during startup")
        except Exception:
            # A stall is never retried: it ends the session as a failure.
            stall = watch.close()
            generated_trace = directory / "gdbtrace.log"
            startup = finish_process(
                process,
                log_path,
                timeout=0,
                backtrace_path=generated_trace if backtrace else None,
            )
            if trace_path is not None and generated_trace.exists():
                trace_path.write_bytes(generated_trace.read_bytes())
                startup["office_backtrace"] = trace_path.name
            dumps = retain_crash_dumps(
                profile_path / "crash", output, f"crash-{headless}-{attempt}"
            )
            startup["office_crash_dumps"] = dumps
            startup_dumps.extend(dumps)
            startup["longest_progress_interval_seconds"] = round(longest_progress_interval(), 1)
            if stall is not None:
                startup.update(stall_record(watch, stall))
                startup["office_stalled_callbacks"] = stalled_callbacks()
            if profile_directory is not None:
                # A reused profile outlives the attempt; its kept dumps must not count again.
                for dump in (profile_path / "crash").glob("*.dmp"):
                    dump.unlink()
            log.close()
            (output / f"startup-{headless}-{attempt}.json").write_text(
                json.dumps(startup, indent=2) + "\n", encoding="utf-8"
            )
            temporary.cleanup()
            if stall is not None or attempt == startup_attempts - 1:
                result.update(startup)
                result["failure_stage"] = "startup"
                raise
            continue
        try:
            yield context, desktop, directory
        finally:
            # After a stall, or at or after the deadline, this waits, bounded, for the capture and
            # the office's stop.
            stall = watch.close()
            if stall is not None:
                result.update(stall_record(watch, stall))
            elif watch.deadline is not None:
                # The watch closes only before the deadline: the checks ended in time (#45).
                result["checks_ended_before_deadline"] = True
            result["longest_progress_interval_seconds"] = round(longest_progress_interval(), 1)
            try:
                generated_trace = directory / "gdbtrace.log"
                # Ends the office before the debugger's final output is copied, once it has run
                # this process's releases (#242). After a stalled main-thread callback it stops
                # the office instead of asking it (#50).
                result.update(
                    end_office(
                        desktop,
                        process,
                        log_path,
                        stalled=stalled_callbacks(),
                        backtrace_path=generated_trace if backtrace else None,
                        settle=partial(settle_releases, context),
                    )
                )
                if trace_path is not None:
                    if generated_trace.exists():
                        trace_path.write_bytes(generated_trace.read_bytes())
                    result["office_backtrace"] = trace_path.name
                result["office_crash_dumps"] = retain_crash_dumps(
                    profile_path / "crash", output, f"crash-{headless}-{attempt}"
                )
            finally:
                log.close()
                temporary.cleanup()
            # #8 tracks the intermittent gtk3 abort previously hidden at termination.
            assert_clean_shutdown(result)
        return


class DisposalListener(unohelper.Base, XEventListener):
    def __init__(self):
        self.disposed = False

    def disposing(self, Source):
        self.disposed = True


def assert_panel(context, document):
    frame = document.getCurrentController().getFrame()
    frame.activate()
    dispatch = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.frame.DispatchHelper", context
    )
    dispatch.executeDispatch(frame, ".uno:SidebarDeck." + DECK, "", 0, ())

    sidebar = document.getCurrentController().getSidebar()
    deck = sidebar.getDecks().getByName(DECK)
    assert deck.getTitle() == "Sheet Manager"
    assert deck.isActive()
    panels = deck.getPanels()
    assert panels.getElementNames() == ("SheetManagerPanel",)
    window = wait_for(
        lambda: panels.getByName("SheetManagerPanel").getDialog(), "the public panel dialog"
    )
    peer_types = [item.typeName for item in window.getTypes()]

    # The panel holds the list's controls itself (#133). A page-less tab control anywhere in it,
    # at any depth, crashes LibreOffice on Shift, Ctrl, or Alt (#18, #31).
    def peers(peer):
        types = [item.typeName for item in peer.getTypes()]
        yield peer, types
        if "com.sun.star.awt.XVclContainer" in types:
            for child in peer.getWindows():
                yield from peers(child)

    for _peer, types in peers(window):
        assert "com.sun.star.awt.XSimpleTabController" not in types, types
    wait_for(lambda: window.getPosSize().Height > 100, "a full-height panel")
    assert window.getPosSize().Width >= 150
    listener = DisposalListener()
    window.addEventListener(listener)
    return window, listener, peer_types


def drag_from_margins(context, panel):
    """Press in the panel's empty margins and drag away: the sidebar must stay docked (#133).

    `XToolkitRobot` posts its events through VCL's own mouse handling, so a press nothing handles
    starts undocking as a real one does: with an enabled plain window behind the controls, this
    drag made the sidebar float (Windows 26.8.1.1, headless). gtk3's embedded sidebar does not
    undock either way; the real-input check covers gen and Windows.
    """
    toolkit = context.ServiceManager.createInstanceWithContext("com.sun.star.awt.Toolkit", context)
    tree = tree_of(panel)
    assert tree is not None, "No tree control in the panel"
    buttons = move_buttons(panel)
    top, up = buttons["Top"].getPosSize(), buttons["Up"].getPosSize()
    points = {
        "left of the list": (1, tree.getPosSize().Y + 60),
        "between buttons": ((top.X + top.Width + up.X) // 2, top.Y + top.Height // 2),
    }
    location = panel.getProperty("XAccessible").getAccessibleContext().getLocationOnScreen

    def event(x, y, buttons):
        item = MouseEvent()
        item.Source = panel
        item.Buttons, item.Modifiers, item.ClickCount, item.X, item.Y = buttons, 0, 1, x, y
        return item

    evidence = {}
    for name, (x, y) in points.items():
        before = location(), toolkit.getTopWindowCount()
        toolkit.mouseMove(event(x, y, 0))
        toolkit.mousePress(event(x, y, 1))
        for step in range(1, 31):
            toolkit.mouseMove(event(x - 10 * step, y + 3 * step, 1))
            time.sleep(0.02)
        toolkit.mouseRelease(event(x - 300, y + 90, 1))
        time.sleep(1.5)
        after = location(), toolkit.getTopWindowCount()
        evidence[name] = {
            "point": (x, y),
            "panel_on_screen": [(point.X, point.Y) for point, _ in (before, after)],
            "top_windows": [count for _, count in (before, after)],
        }
        assert (after[0].X, after[0].Y, after[1]) == (before[0].X, before[0].Y, before[1]), (
            f"A drag from the panel's margin ({name}) moved the sidebar: {evidence[name]}"
        )
    return evidence


def press_modifiers(document):
    """Press and release real Shift, Ctrl, and Alt keys in the document's window (painted only).

    Each modifier change makes VCL walk the window tree to show or hide access keys (#18).
    """
    title = document.getCurrentController().getFrame().getTitle()
    windows = subprocess.run(
        ["xdotool", "search", "--sync", "--onlyvisible", "--name", re.escape(title)],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    ).stdout.split()
    assert windows, f"No visible window titled {title!r}"
    subprocess.run(["xdotool", "windowactivate", "--sync", windows[-1]], check=True, timeout=30)
    for key in ("shift", "ctrl", "alt"):
        subprocess.run(["xdotool", "key", "--clearmodifiers", key], check=True, timeout=30)
        time.sleep(0.3)


def exercise(context, desktop, directory, output, *, screenshot):
    factory = context.ServiceManager.createInstanceWithContext(FACTORY, context)
    assert factory is not None, "Passive registration did not activate the Python factory"
    assert factory.getImplementationName() == FACTORY
    document = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, ())
    assert document is not None
    assert not document.getArgs() or not any(
        item.Name == "Hidden" and item.Value for item in document.getArgs()
    )
    panel, disposal, peer_types = assert_panel(context, document)
    window = document.getCurrentController().getFrame().getContainerWindow()
    # gtk3 can report a 475px frame height for a 500px native request (#9).
    # Establish the actual baseline, then require both frame and panel to grow by 150px.
    # The new window can also be maximized after that request has taken effect (#9), so the
    # baseline must hold for four consecutive samples, about a second, and a window found at
    # another size is asked again. Only this setup request repeats; the resize assertions never do.
    previous: tuple[int, ...] | None = None
    steady = 0
    measurements: list[object] = []
    requested_at = 0.0

    def request_initial_geometry():
        nonlocal requested_at, previous, steady
        window.IsMaximized = False
        window.setPosSize(0, 0, 1000, 500, 15)
        requested_at, previous, steady = time.monotonic(), None, 0
        measurements.append("requested 1000x500")

    def stable_geometry():
        nonlocal previous, steady
        frame, panel_size = window.getPosSize(), panel.getPosSize()
        measured = (
            frame.X,
            frame.Y,
            frame.Width,
            frame.Height,
            panel_size.Width,
            panel_size.Height,
        )
        measurements.append(measured)
        as_requested = frame.Width == 1000 and 100 < frame.Height <= 500
        steady = steady + 1 if as_requested and measured == previous else 0
        previous = measured
        if steady >= 3:
            return frame, panel_size
        if not as_requested and time.monotonic() - requested_at >= 2:
            request_initial_geometry()
        time.sleep(0.25)
        return None

    request_initial_geometry()
    try:
        frame_before, before = wait_for(
            stable_geometry, "four matching initial frame/panel measurements"
        )
    finally:
        (output / f"resize-initial-{not screenshot}.json").write_text(
            json.dumps(measurements, indent=2) + "\n",
            encoding="utf-8",
        )
    window.setPosSize(0, 0, 1000, 650, 15)
    wait_for(
        lambda: window.getPosSize().Height == frame_before.Height + 150, "frame resize by 150px"
    )
    frame_after = window.getPosSize()
    wait_for(lambda: panel.getPosSize().Height == before.Height + 150, "panel resize by 150px")
    resized = panel.getPosSize()
    assert resized.Height > 100 and resized.Width >= 150
    margins = drag_from_margins(context, panel)

    # Decode the packaged SVG using this minimum-version GraphicProvider, not a browser.
    provider = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.graphic.GraphicProvider", context
    )
    package_info = context.getValueByName(
        "/singletons/com.sun.star.deployment.PackageInformationProvider"
    )
    location = package_info.getPackageLocation("dev.viell.sheetmanager")
    graphic = provider.queryGraphic((property_value("URL", location + "/icons/deck.svg"),))
    assert graphic is not None
    assert graphic.SizePixel.Width > 0 and graphic.SizePixel.Height > 0

    if screenshot:
        time.sleep(1)
        subprocess.run(
            [
                "/usr/bin/python3",
                "-I",  # Ignore the bundled launcher's PYTHONHOME/PYTHONPATH.
                "-c",
                "from PIL import ImageGrab; import sys; ImageGrab.grab().save(sys.argv[1])",
                str(output / "deck.png"),
            ],
            check=True,
        )
        assert (output / "deck.png").stat().st_size > 1000
        press_modifiers(document)
        # Any remote call fails if the office crashed handling the keys.
        assert panel.getPosSize().Height == resized.Height, "The panel must survive modifier keys"

    # Read-only documents still have a panel, and closing a frame releases it.
    workbook = directory / "synthetic.ods"
    document.storeAsURL(workbook.as_uri(), ())
    close_document(context, document)
    wait_for(lambda: disposal.disposed, "panel dialog disposal after document close")
    document = desktop.loadComponentFromURL(
        workbook.as_uri(), "_blank", 0, (property_value("ReadOnly", True),)
    )
    assert document.isReadonly()
    _, readonly_disposal, _ = assert_panel(context, document)
    close_document(context, document)
    wait_for(lambda: readonly_disposal.disposed, "read-only panel dialog disposal")
    writer = desktop.loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
    assert writer is not None
    decks = writer.getCurrentController().getSidebar().getDecks()
    assert not decks.hasByName(DECK), "Sheet Manager must be Calc-only"
    close_writer(writer)
    return {
        "factory": FACTORY,
        "panel_types": peer_types,
        "resize": True,
        "requested_frame_heights": [500, 650],
        "initial_geometry_requests": measurements.count("requested 1000x500"),
        "frame_heights": [frame_before.Height, frame_after.Height],
        "panel_heights": [before.Height, resized.Height],
        "read_only": True,
        "writer_excluded": True,
        "svg_decoded": True,
        "python": sys.version,
        "screenshot": screenshot,
        "modifier_keys": screenshot,
        "margin_drags": margins,
    }


def exercise_without_extension(context, desktop, directory):
    """Match the document lifecycle, omitting only extension-specific operations."""
    assert context.ServiceManager.createInstanceWithContext(FACTORY, context) is None
    document = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, ())
    sidebar = document.getCurrentController().getSidebar()
    assert not sidebar.getDecks().hasByName(DECK)
    window = document.getCurrentController().getFrame().getContainerWindow()
    window.IsMaximized = False
    for height in (500, 650):
        window.setPosSize(0, 0, 1000, height, 15)
        time.sleep(0.5)
    workbook = directory / "synthetic.ods"
    document.storeAsURL(workbook.as_uri(), ())
    close_document(context, document)
    document = desktop.loadComponentFromURL(
        workbook.as_uri(), "_blank", 0, (property_value("ReadOnly", True),)
    )
    assert document.isReadonly()
    close_document(context, document)
    writer = desktop.loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
    assert writer is not None
    close_writer(writer)
    return {"extension_absent": True, "document_lifecycle": True, "python": sys.version}


def check_refusal(program, package, output, record: dict[str, object]) -> None:
    """Check that an unsupported office refuses the package; `record` is filled in place."""
    installer = program / ("unopkg.exe" if os.name == "nt" else "unopkg")
    with tempfile.TemporaryDirectory(prefix="sheet-manager-refusal-") as directory:
        profile = "-env:UserInstallation=" + Path(directory).as_uri()
        result = add_package(installer, profile, package, record)
        combined = result.stdout + result.stderr
        (output / "refusal.log").write_text(combined, encoding="utf-8")
        assert result.returncode != 0, "Unsupported LibreOffice accepted the package"
        assert "dependenc" in combined.lower(), combined
        listing = subprocess.run(
            [str(installer), profile, "list"],
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        assert "dev.viell.sheetmanager" not in listing.stdout
        record.update({"refused": True, "dependency_error": True, "not_installed": True})


def assert_deck(context, desktop, *, installed):
    """Open a Calc document and check whether Sheet Manager's deck and factory are present."""
    document = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, ())
    try:
        decks = document.getCurrentController().getSidebar().getDecks()
        assert decks.hasByName(DECK) is installed, f"Deck present: {decks.hasByName(DECK)}"
        factory = context.ServiceManager.createInstanceWithContext(FACTORY, context)
        assert (factory is not None) is installed, f"Factory present: {factory is not None}"
    except BaseException as failure:
        close_after(context, document, failure)
        raise
    close_after(context, document)


def installed_copies(profile_path, package):
    """Copies of the extension in a profile, outside LibreOffice's staging area for added packages.

    A copy is the package file itself, or an unpacked description naming the extension's
    identifier, so it is found whatever file name the package was installed under.
    """
    copies = []
    for path in profile_path.rglob("*"):
        relative = path.relative_to(profile_path).as_posix()
        if relative.startswith("user/extensions/tmp/") or not path.is_file():
            continue
        if path.name == package.name or (
            path.name == "description.xml"
            and IDENTIFIER in path.read_text(encoding="utf-8", errors="replace")
        ):
            copies.append(relative)
    return copies


def check_lifecycle(program, package, output, result) -> None:
    """Install, convert a file headlessly, and remove the extension in one private profile.

    The conversion runs with the extension installed, where a sidebar crash was reported for
    LibreOffice 26.8.0 (tdf#173676). After removal, a new office must have neither the deck nor
    the panel factory, and the profile must hold no copy of the package. `result` is filled in
    place, so that it is recorded even when a check fails.
    """
    output.mkdir(parents=True, exist_ok=True)
    installer = program / ("unopkg.exe" if os.name == "nt" else "unopkg")
    office = program / ("soffice.exe" if os.name == "nt" else "soffice")
    log: list[str] = []
    with tempfile.TemporaryDirectory(prefix="sheet-manager-lifecycle-") as name:
        base = Path(name)
        profile_path = base / "profile"
        profile = "-env:UserInstallation=" + profile_path.as_uri()
        runtime = base / "runtime"
        runtime.mkdir(mode=0o700)
        environment = os.environ.copy()
        for variable in ("WAYLAND_DISPLAY", "DISPLAY"):
            environment.pop(variable, None)
        environment["XDG_RUNTIME_DIR"] = str(runtime)
        environment["SAL_USE_VCLPLUGIN"] = "svp"

        def run(*command: str, timeout: float = 90) -> subprocess.CompletedProcess[str]:
            completed = subprocess.run(
                list(command), env=environment, capture_output=True, text=True, timeout=timeout
            )
            log.append(f"$ {' '.join(command)}\n{completed.stdout}{completed.stderr}")
            log.append(f"exit {completed.returncode}\n")
            return completed

        try:
            added = add_package(installer, profile, package, result, environment)
            log.append(f"$ {installer} {profile} add {package}\n{added.stdout}{added.stderr}")
            log.append(f"exit {added.returncode} after {result['install_seconds'][-1]} seconds\n")
            assert added.returncode == 0, "Installation failed"
            assert IDENTIFIER in run(str(installer), profile, "list").stdout
            # The search below must find the installed copy before it can show the copy is gone.
            installed = installed_copies(profile_path, package)
            assert installed, "No installed copy found in the profile"
            result["installed_copies"] = installed
            source = base / "synthetic.csv"
            source.write_text("Sheet,Value\nAlfa,1\nBravo,2\n", encoding="utf-8")
            converted = base / "converted"
            conversion = run(
                str(office),
                profile,
                "--headless",
                "--norestore",
                "--nologo",
                "--nolockcheck",
                "--convert-to",
                "ods",
                "--outdir",
                str(converted),
                str(source),
                timeout=180,
            )
            assert conversion.returncode == 0, "Headless conversion failed"
            target = converted / "synthetic.ods"
            assert target.exists() and zipfile.is_zipfile(target), "No converted workbook"
            with zipfile.ZipFile(target) as workbook:
                assert "Bravo" in workbook.read("content.xml").decode("utf-8")
            dumps = retain_crash_dumps(profile_path / "crash", output, "crash-conversion")
            assert not dumps, f"The office crashed during conversion: {dumps}"
            result["converted_with_extension"] = True

            before: dict[str, object] = {}
            result["before_removal"] = before
            (output / "before").mkdir(exist_ok=True)
            with office_session(
                program,
                None,
                output / "before",
                before,
                headless=True,
                profile_directory=profile_path,
            ) as (context, desktop, _):
                assert_deck(context, desktop, installed=True)

            removed = run(str(installer), profile, "remove", IDENTIFIER)
            assert removed.returncode == 0, "Removal failed"
            assert IDENTIFIER not in run(str(installer), profile, "list").stdout
            # LibreOffice keeps a staging copy of each package it added under extensions/tmp;
            # the installed copy must be gone from every other location.
            leftovers = installed_copies(profile_path, package)
            assert not leftovers, f"Package files left after removal: {leftovers}"
            staging = profile_path / "user" / "extensions" / "tmp"
            result["staging_entries_after_removal"] = sum(1 for _ in staging.rglob("*"))

            after: dict[str, object] = {}
            result["after_removal"] = after
            (output / "after").mkdir(exist_ok=True)
            with office_session(
                program,
                None,
                output / "after",
                after,
                headless=True,
                profile_directory=profile_path,
            ) as (context, desktop, _):
                assert_deck(context, desktop, installed=False)
            result["removed"] = True
        finally:
            (output / "lifecycle.log").write_text("\n".join(log), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", type=Path, required=True)
    parser.add_argument("--oxt", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("test-results/integration"))
    parser.add_argument("--expect-refusal", action="store_true")
    parser.add_argument("--screenshot", action="store_true")
    parser.add_argument("--sessions", choices=["headless", "gtk3", "both"])
    parser.add_argument("--without-extension", action="store_true")
    parser.add_argument("--suites", choices=["all", "none"], default="all")
    parser.add_argument("--startup-attempts", type=int, choices=[1, 3], default=3)
    parser.add_argument(
        "--backtrace", action="store_true", help="Linux only: use LibreOffice's gdb wrapper"
    )
    arguments = parser.parse_args()
    if arguments.backtrace and os.name == "nt":
        parser.error("--backtrace requires the Linux test image with gdb")
    output = arguments.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    configure_input_trace(output / "input-observations.json")
    for pattern in (
        "results.json",
        "input-observations.json",
        "document-theme-initial-pick.json",
        "deck.png",
        "refusal.log",
        "resize-initial*.json",
        "install-*.log",
        "soffice-*.log",
        "gdbtrace-*.log",
        "startup-*.json",
        "startup-restart-*.log",
        "crash-*.dmp",
        "crash-*-dump.ini",
        "stall-*",
        "reorder-performance*.json",
        "rename-performance*.json",
    ):
        for artifact in output.glob(pattern):
            artifact.unlink()
    shutil.rmtree(output / "lifecycle", ignore_errors=True)
    package = arguments.oxt.resolve()
    program = arguments.program.resolve()
    # Add once for all sessions; feature suites exercise packaged modules, not src/.
    sys.path.insert(0, str(package) + "/pythonpath")
    results: list[dict[str, object]] = []
    complete = False

    def checkpoint() -> None:
        for result in results:
            result["run_complete"] = complete
        (output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    try:
        if arguments.expect_refusal:
            refusal: dict[str, object] = {}
            results.append(refusal)
            check_refusal(program, package, output, refusal)
        else:
            sessions = arguments.sessions or ("both" if arguments.screenshot else "headless")
            for headless in {"headless": [True], "gtk3": [False], "both": [True, False]}[sessions]:
                result: dict[str, object] = {
                    "headless": headless,
                    "extension_installed": not arguments.without_extension,
                }
                results.append(result)
                durations: dict[str, float] = {}
                result["suite_seconds"] = durations
                with office_session(
                    program,
                    None if arguments.without_extension else package,
                    output,
                    result,
                    headless=headless,
                    backtrace=arguments.backtrace,
                    startup_attempts=arguments.startup_attempts,
                ) as session:
                    context, desktop, directory = session
                    if arguments.without_extension:
                        result.update(exercise_without_extension(context, desktop, directory))
                    else:
                        started = time.monotonic()
                        result.update(
                            exercise(context, desktop, directory, output, screenshot=not headless)
                        )
                        durations["panel"] = round(time.monotonic() - started, 3)
                        checkpoint()
                        if arguments.suites == "all":
                            for suite_path in sorted(
                                Path(__file__).parent.glob("test_*.py"), key=suite_order
                            ):
                                if stalled_callbacks():  # No suite runs on a stuck office (#50).
                                    raise TimeoutError(stalled_callbacks()[0])
                                spec = importlib.util.spec_from_file_location(
                                    suite_path.stem, suite_path
                                )
                                assert spec is not None and spec.loader is not None
                                suite = importlib.util.module_from_spec(spec)
                                spec.loader.exec_module(suite)
                                # A suite may take the session kind, for steps that need it.
                                options = (
                                    {"headless": headless}
                                    if "headless" in inspect.signature(suite.exercise).parameters
                                    else {}
                                )
                                started = time.monotonic()
                                note_progress()
                                print(f"integration phase: {suite_path.stem} started", flush=True)
                                suite_result = suite.exercise(
                                    context, desktop, directory, output, **options
                                )
                                result[suite_path.stem] = suite_result
                                durations[suite_path.stem] = round(time.monotonic() - started, 3)
                                checkpoint()
                                print(
                                    f"integration phase: {suite_path.stem} passed in "
                                    f"{durations[suite_path.stem]} seconds",
                                    flush=True,
                                )
                                if "performance" in suite_result:
                                    mode = "headless" if headless else "gtk3"
                                    (output / f"reorder-performance-{mode}.json").write_text(
                                        json.dumps(suite_result["performance"], indent=2) + "\n",
                                        encoding="utf-8",
                                    )
                    result["assertions_passed"] = True
            if not arguments.without_extension and arguments.suites == "all" and sessions != "gtk3":
                # Once per run, in a profile of its own; headless, so painted jobs skip it.
                lifecycle: dict[str, object] = {}
                results.append({"lifecycle": lifecycle})
                check_lifecycle(program, package, output / "lifecycle", lifecycle)
        complete = True
    finally:
        checkpoint()
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

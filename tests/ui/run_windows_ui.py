"""Real-input tests of the sheet list on a visible Windows desktop, through SendInput (#114).

Run with LibreOffice's bundled Python on a disposable GitHub-hosted Windows runner, normally
through `.github/workflows/windows-desktop.yml`, which sets SHEET_MANAGER_REAL_DESKTOP=1. The
runner's job is in the active console session, so a visible LibreOffice receives real keyboard
and mouse input there; an agent shell in session 0 cannot run this suite. The input goes to the
real desktop: never run it on a person's computer.

The checks are the shared modules' own (`*_checks.py` and `rename_dialog.py`, with `workbook.py`'s
fixture and `check_loop.py`'s loop), as `run_ui.py` runs them, driven through `winput.WinInput`
instead of XTEST, so each behaviour has one statement on both platforms. They observe only public
UNO: the panel's `XPanel.getDialog()` window, its tree control, the document, and its undo
manager; Windows calls only find the office's popups and dialogs and take screenshots.

Rules for changing it:

- One private office with the `win` interface and the built OXT installed with `unopkg`. The
  fresh profile disables the first-run dialogs and LibreOffice's application updater (#385).
  Startup alone is retried, by `office_session`; never a check.
- The workbook window is maximised to the live work area and every position is read from the
  window, the tree and the pointer calibration; the runner's screen is 1024×768 at 96 DPI today,
  which nothing here assumes.
- Calc documents are closed on LibreOffice's main thread (`main_thread.close_document`, #47), and
  the session fails on a failed check, an extension error in the office log, a nonzero exit, a
  forced shutdown, a fatal message or a crash dump, exactly as `run.py`'s sessions do.
- A check that is not reliable here is fixed or removed from `CHECKS` with its reason in the pull
  request, never retried until it passes.
"""

import argparse
import json
import platform
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "tests" / "integration"), str(ROOT / "src")]

from check_loop import run_named  # noqa: E402
from drag_checks import (  # noqa: E402
    check_autoscroll,
    check_clicks_after_a_drag,
    check_drag_after_the_wheel_while_held,
    check_drag_two_sheets,
    check_drags_carry_the_pressed_sheet,
    check_drop_in_place_and_escape,
    check_drops_with_modifiers_held,
    check_wheel,
)
from focus_checks import check_keys_stay_in_list, check_shortcuts  # noqa: E402
from lab import Lab  # noqa: E402
from main_thread import close_document  # noqa: E402
from menu_checks import (  # noqa: E402
    check_context_delete_targets,
    check_context_insert_targets_row,
    check_context_preserves_view_and_picks,
    check_context_rename_targets_row,
    check_context_tab_color,
    check_menu_keyboard,
    check_menu_right_click,
)
from move_checks import check_move_controls  # noqa: E402
from rename_dialog import check_keyboard as check_rename_keyboard  # noqa: E402
from rename_dialog import check_mouse as check_rename_mouse  # noqa: E402
from rename_dialog import check_other_row as check_rename_other_row  # noqa: E402
from rename_dialog import check_replace_conflict as check_rename_replace_conflict  # noqa: E402
from rename_dialog import check_stale as check_rename_stale  # noqa: E402
from run import office_session, property_value  # noqa: E402
from selection_checks import (  # noqa: E402
    check_assistive_selection_then_ctrl_input,
    check_click_activates,
    check_clicks_after_scrolls,
    check_ctrl_clicks_after_a_ctrl_shift_range,
    check_ctrl_clicks_in_the_gutter,
    check_ctrl_shift_click_after_ctrl_keys,
    check_ctrl_shift_selection,
    check_margin_drag_keeps_sidebar_docked,
    check_ranges_after_moves,
    check_ranges_after_renames,
    check_shift_clicks_adjust_a_range,
    check_viewed_sheet_name,
)
from winput import RIGHT, WinInput  # noqa: E402
from workbook import NAMES, Workbook, wait_until  # noqa: E402

from sheet_manager.uno_menu import HIDE  # noqa: E402

# The probe's first-run settings: no Tip of the Day, no first-start dialog.
SETTINGS = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" \
xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Common/Misc">\
<prop oor:name="ShowTipOfTheDay" oor:op="fuse"><value>false</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Misc">\
<prop oor:name="FirstRun" oor:op="fuse"><value>false</value></prop></item>
</oor:items>
"""


class WindowsLab(Lab):
    """`lab.Lab` on the real desktop: SendInput, GDI screenshots, the live work area."""

    def __init__(self, context, desktop, directory, output, real_input):
        self.context = context
        self.desktop = desktop
        self.directory = directory
        self.output = output
        self.input = real_input
        self.calibrations = []
        self.check = None

    def place(self, window):
        """Maximise the window to the work area and wait until its size stops changing."""
        window.IsMaximized = True
        sizes = []

        def settled():
            size = window.getPosSize()
            sizes.append((size.X, size.Y, size.Width, size.Height))
            return window.IsMaximized and len(sizes) > 3 and len(set(sizes[-4:])) == 1

        wait_until(settled, "the maximised window to settle")

    def screenshot(self, name):
        self.input.screenshot(self.output / f"{name}.png")

    def failure_evidence(self):
        return {
            "foreground": self.input.foreground(),
            "cursor": self.input.cursor(),
            "office_windows": self.input.inventory(),
        }


def check_hide_undo_after_other_document(lab, book):
    """Hide Sheet from the menu, then Ctrl+Z, Ctrl+Y and Ctrl+Z from the list (#108).

    Headless Windows lost this undo step when another document had been opened and closed and
    the workbook's frame was then activated through the API alone, which left no current Calc
    view. Here, as a user does, the first case comes back to the workbook with a real click.
    """
    sheets = book.document.getSheets()
    picked = [NAMES[2], NAMES[4]]
    undo = book.document.getUndoManager()
    other_path = lab.directory / "other-read-only.ods"
    evidence = {}

    def shown():
        return [bool(sheets.getByName(name).IsVisible) for name in picked]

    for label in ("after_other_document", "same_window"):
        if label == "after_other_document":
            if not other_path.exists():
                created = lab.desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, ())
                created.storeAsURL(other_path.as_uri(), ())
                close_document(lab.context, created)
            other = lab.desktop.loadComponentFromURL(
                other_path.as_uri(), "_blank", 0, (property_value("ReadOnly", True),)
            )
            time.sleep(1.0)  # Let the window settle before closing it (#30).
            close_document(lab.context, other)
            time.sleep(0.5)
        book.click(2)  # A real click brings the workbook's window back.
        book.click(4, modifiers=("Control_L",))
        wait_until(lambda: book.selection() == picked, "two rows picked")
        before = book.undo_titles()
        entries = book.entries(picked)
        book.pointer.click(*book.point(4), button=RIGHT, pause=0.5)
        book.choose(HIDE, entries)
        wait_until(lambda: shown() == [False, False], "Hide Sheet to hide the picked sheets")
        added = book.undo_titles()[: len(book.undo_titles()) - len(before)]
        assert len(added) == 1, book.undo_titles()
        steps = {"hidden": shown(), "undo_added": added}
        book.focus_list()
        lab.input.tap("z", ("Control_L",), pause=0.6)
        wait_until(lambda: shown() == [True, True], "Ctrl+Z to show the sheets again")
        steps["after_undo"] = {"shown": shown(), "redo": list(undo.getAllRedoActionTitles())}
        lab.input.tap("y", ("Control_L",), pause=0.6)
        wait_until(lambda: shown() == [False, False], "Ctrl+Y to hide them again")
        lab.input.tap("z", ("Control_L",), pause=0.6)
        wait_until(lambda: shown() == [True, True], "Ctrl+Z to show them once more")
        steps["undo_titles_after"] = book.undo_titles()
        steps["list_has_focus"] = bool(book.tree.hasFocus())
        assert steps["undo_titles_after"] == before, steps
        evidence[label] = steps
        undo.clear()
    return evidence


def checks_for(lab, book):
    """The Windows checks, in order: #114's gaps first, so that a crash loses the least."""
    return [
        ("click_activates", lambda: check_click_activates(book)),
        (
            "margin_drag_keeps_sidebar_docked",
            lambda: check_margin_drag_keeps_sidebar_docked(book),
        ),
        ("ctrl_shift_selection", lambda: check_ctrl_shift_selection(book)),
        ("shift_clicks_adjust_a_range", lambda: check_shift_clicks_adjust_a_range(book)),
        ("ranges_after_renames", lambda: check_ranges_after_renames(book)),
        ("ranges_after_moves", lambda: check_ranges_after_moves(book)),
        ("ctrl_clicks_in_the_gutter", lambda: check_ctrl_clicks_in_the_gutter(book)),
        (
            "ctrl_clicks_after_a_ctrl_shift_range",
            lambda: check_ctrl_clicks_after_a_ctrl_shift_range(book),
        ),
        (
            "assistive_selection_then_ctrl_input",
            lambda: check_assistive_selection_then_ctrl_input(book),
        ),
        (
            "ctrl_shift_click_after_ctrl_keys",
            lambda: check_ctrl_shift_click_after_ctrl_keys(book),
        ),
        ("viewed_sheet_name", lambda: check_viewed_sheet_name(book)),
        ("keys_stay_in_list", lambda: check_keys_stay_in_list(book)),
        ("shortcuts_reach_calc", lambda: check_shortcuts(book)),
        ("move_shortcuts", lambda: check_move_controls(book, True)),
        ("menu_right_click", lambda: check_menu_right_click(book)),
        ("menu_keyboard", lambda: check_menu_keyboard(book)),
        ("context_rename_targets_row", lambda: check_context_rename_targets_row(book)),
        ("context_tab_color", lambda: check_context_tab_color(book)),
        ("context_insert_targets_row", lambda: check_context_insert_targets_row(book)),
        (
            "hide_undo_after_other_document",
            lambda: check_hide_undo_after_other_document(lab, book),
        ),
        ("rename_sheets_keyboard", lambda: check_rename_keyboard(book)),
        ("drag_two_sheets_above_midpoint", lambda: check_drag_two_sheets(book, 0.25, 12)),
        ("drag_two_sheets_below_midpoint", lambda: check_drag_two_sheets(book, 0.75, 13)),
        ("drags_carry_the_pressed_sheet", lambda: check_drags_carry_the_pressed_sheet(book)),
        ("drops_with_modifiers_held", lambda: check_drops_with_modifiers_held(book)),
        ("drag_after_the_wheel_while_held", lambda: check_drag_after_the_wheel_while_held(book)),
        ("clicks_after_a_drag", lambda: check_clicks_after_a_drag(book)),
        ("drop_in_place_and_escape", lambda: check_drop_in_place_and_escape(book)),
        (
            "context_preserves_view_and_picks",
            lambda: check_context_preserves_view_and_picks(book),
        ),
        ("context_delete_targets", lambda: check_context_delete_targets(book)),
        ("rename_sheets_mouse", lambda: check_rename_mouse(book)),
        ("rename_sheets_other_row", lambda: check_rename_other_row(book)),
        ("rename_sheets_replace_conflict", lambda: check_rename_replace_conflict(book)),
        ("rename_sheets_stale", lambda: check_rename_stale(book)),
        ("wheel", lambda: check_wheel(book)),
        ("clicks_after_scrolls", lambda: check_clicks_after_scrolls(book)),
        ("autoscroll", lambda: check_autoscroll(book)),
    ]


def run_checks(lab, output, only=()):
    book = Workbook(lab, "synthetic", NAMES)
    lab.screenshot("panel")
    results = run_named(lab, book, output, checks_for(lab, book), only)
    book.close()
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", type=Path, required=True)
    parser.add_argument("--oxt", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("test-results/windows-desktop"))
    parser.add_argument("--check", action="append", help="Run only this check (repeatable)")
    arguments = parser.parse_args()
    output = (arguments.output / "ui-win").resolve()
    output.mkdir(parents=True, exist_ok=True)
    for stale in output.glob("stall-*"):  # An earlier run's stall evidence (#45).
        stale.unlink()
    result: dict[str, object] = {"vcl": "win", "os": platform.platform()}
    failed = False
    try:
        real_input = WinInput()
        desktop = real_input.desktop()
        result["desktop"] = desktop
        if desktop["session"] == 0 or not desktop["input_desktop"]:
            raise RuntimeError(f"No interactive desktop for real input: {desktop}")
        with office_session(
            arguments.program.resolve(),
            arguments.oxt.resolve(),
            output,
            result,
            headless=False,
            vcl="win",
            settings=SETTINGS,
        ) as (context, desktop_service, directory):
            provider = context.ServiceManager.createInstanceWithContext(
                "com.sun.star.configuration.ConfigurationProvider", context
            )
            updater = provider.createInstanceWithArguments(
                "com.sun.star.configuration.ConfigurationAccess",
                (property_value("nodepath", "/org.openoffice.Office.Update/Update"),),
            )
            try:
                result["application_updater_enabled"] = updater.getPropertyValue("Enabled")
                assert result["application_updater_enabled"] is False
            finally:
                updater.dispose()
            lab = WindowsLab(context, desktop_service, directory, output, real_input)
            result["list_calibrations"] = lab.calibrations  # Filled in place (#301).
            checks = run_checks(lab, output, arguments.check or ())
            result["checks"] = {name: check["pass"] for name, check in checks.items()}
            result["pointer_corrections"] = lab.input.pointer_corrections
            failed = not all(result["checks"].values())
    except Exception:
        result["error"] = traceback.format_exc()
        failed = True
    logs = "".join(p.read_text("utf-8", "replace") for p in output.glob("soffice-*.log"))
    result["extension_errors"] = logs.count("Sheet Manager: ")
    failed = failed or bool(result["extension_errors"])
    text = json.dumps({"win": result}, indent=2) + "\n"
    (arguments.output / "ui-results.json").write_text(text, encoding="utf-8")
    print(text)
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()

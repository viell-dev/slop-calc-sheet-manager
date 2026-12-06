"""Calc's commands in the list's menu, against a real office and the packaged modules.

The real popup model's enablement and reasons, Calc's own labels and command state, and the
command path itself: identity and permission checks when the command runs, exact native targets,
one native undo step, refusal without touching Calc's view, and restoration after a refusal that
follows grouping, including changes made by Calc's activation listeners while it selects the
targets. Commands whose dialogs need real input (Insert, Rename, Delete with data) are checked in
the real-input UI tests. Tab Color forwards an explicit colour to Calc in integration and uses
its native dialog in the real-input suite.
"""

from typing import Any
from unittest.mock import patch

import unohelper
from com.sun.star.beans import PropertyValue
from com.sun.star.sheet import XActivationEventListener
from main_thread import close_after
from sheet_list_view import on_main_thread

from sheet_manager import uno_menu
from sheet_manager.rename import plan_renames
from sheet_manager.uno_calc import command_state, prop, query_command, select_tabs, selected_tabs
from sheet_manager.uno_menu import (
    COMMANDS,
    DELETE,
    HIDE,
    INSERT,
    RENAME,
    RENAME_SHEETS,
    SHOW,
    TAB_COLOR,
    SheetMenu,
)
from sheet_manager.uno_rename import apply_renames, preflight
from sheet_manager.uno_reorder import snapshot
from sheet_manager.uno_structure import monitor_for

SIX = ["Alfa", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]
EMPTY = {"Delta", "Echo"}  # Calc deletes empty sheets without asking.


def make_book(desktop):
    document = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, ())
    sheets = document.Sheets
    sheets.getByIndex(0).Name = SIX[0]
    for index, name in enumerate(SIX[1:], 1):
        sheets.insertNewByName(name, index)
    for name in SIX:
        if name not in EMPTY:
            sheets.getByName(name).getCellRangeByName("B1").String = f"identity {name}"
    document.CurrentController.Frame.activate()
    document.UndoManager.clear()
    return document


def states(context, document, picked):
    """The real popup the list shows: {entry: (enabled, reason, label)}."""
    controller = document.CurrentController
    menu = SheetMenu(context, controller.Frame, document, controller)
    popup, _ = menu.build(snapshot(document), picked)
    ids = [popup.getItemId(position) for position in range(popup.getItemCount())]
    return {
        item: (popup.isItemEnabled(item), popup.getTipHelpText(item), popup.getItemText(item))
        for item in ids
        if item
    }


def calc_label(context, command):
    """LibreOffice's own popup label for a Calc command, read independently of the menu."""
    commands = context.getValueByName("/singletons/com.sun.star.frame.theUICommandDescription")
    found = commands.getByName("com.sun.star.sheet.SpreadsheetDocument").getByName(command)
    labels = {item.Name: item.Value for item in found}
    return labels.get("PopupLabel") or labels["Label"]


def view_of(context, document):
    controller = document.CurrentController
    names = list(document.Sheets.ElementNames)
    tabs = [names[index] for index in selected_tabs(context, controller)]
    return controller.ActiveSheet.Name, tabs


def identities(document):
    sheets = document.Sheets
    return {
        sheets.getByIndex(i).Name: sheets.getByIndex(i).getCellRangeByName("B1").String
        for i in range(sheets.Count)
    }


def check_states(context, document, directory, desktop):
    sheets = document.Sheets
    one = states(context, document, ["Charlie"])
    assert all(one[item][0] for item in COMMANDS), one
    assert SHOW not in one, "Show replaces Hide only for hidden targets"
    for item, command in COMMANDS.items():
        # Calc's own labels, in LibreOffice's interface language, with its mnemonics.
        assert one[item][2] == calc_label(context, command), (item, one[item][2])
        assert "~" in one[item][2], "Not Calc's label: the English fallback has no mnemonic"
    two = states(context, document, ["Charlie", "Delta"])
    assert not two[INSERT][0] and "one sheet" in two[INSERT][1], two
    # The list's own Rename Sheets takes Calc's one-sheet Rename's place (#102).
    assert RENAME not in two and two[RENAME_SHEETS][0], two
    assert all(two[item][0] for item in (DELETE, HIDE, TAB_COLOR)), two
    everything = states(context, document, SIX)
    assert not everything[DELETE][0] and "visible" in everything[DELETE][1], everything
    assert not everything[HIDE][0] and "visible" in everything[HIDE][1], everything

    sheets.getByName("Charlie").protect("")
    protected = states(context, document, ["Charlie"])
    assert not protected[RENAME][0] and "protected" in protected[RENAME][1], protected
    assert not protected[DELETE][0] and "Protected" in protected[DELETE][1], protected
    assert protected[INSERT][0] and protected[HIDE][0], protected
    assert not protected[TAB_COLOR][0] and "protected" in protected[TAB_COLOR][1], protected
    protected_group = states(context, document, ["Bravo", "Charlie"])
    assert not protected_group[TAB_COLOR][0] and "protected" in protected_group[TAB_COLOR][1]
    sheets.getByName("Charlie").unprotect("")

    sheets.getByName("Foxtrot").IsVisible = False
    mixed = states(context, document, ["Charlie", "Foxtrot"])
    assert HIDE not in mixed and mixed[SHOW][0], mixed
    assert not any(mixed[item][0] for item in (INSERT, DELETE)), mixed
    assert RENAME not in mixed and mixed[RENAME_SHEETS][0], mixed
    assert all(not mixed[item][0] for item in (DELETE, TAB_COLOR)), mixed
    assert all("hidden" in mixed[item][1] for item in (DELETE, TAB_COLOR)), mixed
    hidden = states(context, document, ["Foxtrot"])
    assert HIDE not in hidden and hidden[SHOW][0], hidden
    assert all("hidden" in hidden[item][1] for item in (INSERT, DELETE, RENAME, TAB_COLOR)), hidden
    sheets.getByName("Foxtrot").IsVisible = True

    document.protect("synthetic")
    structure = states(context, document, ["Charlie"])
    assert all(not structure[i][0] and "protected" in structure[i][1] for i in COMMANDS)
    document.unprotect("synthetic")
    document.RecordChanges = True
    recorded = states(context, document, ["Charlie"])
    assert not recorded[DELETE][0] and "recorded" in recorded[DELETE][1], recorded
    assert all(recorded[item][0] for item in (RENAME, INSERT, HIDE, TAB_COLOR)), recorded
    document.RecordChanges = False

    path = directory / "sheet-commands-readonly.ods"
    document.storeToURL(path.as_uri(), ())
    argument = PropertyValue()
    argument.Name, argument.Value = "ReadOnly", True
    readonly = desktop.loadComponentFromURL(path.as_uri(), "_blank", 0, (argument,))
    try:
        found = states(context, readonly, ["Charlie"])
        assert all(not found[i][0] and "read-only" in found[i][1] for i in COMMANDS), found
    except BaseException as failure:
        close_after(context, readonly, failure)
        raise
    close_after(context, readonly)
    # Come back to this window as a user does. The frame still counts as active, so activate()
    # alone changes nothing, and on Windows Calc is then left without a current view: undoing
    # Hide Sheet does nothing at all, though its undo step is used up (#108).
    frame = document.CurrentController.Frame
    frame.deactivate()
    frame.activate()
    document.UndoManager.clear()
    return {"enablement_and_reasons": True, "calc_labels": True}


def check_native_state(context, document):
    """Calc's own state follows the grouped tabs synchronously: Rename needs one tab."""
    frame = document.CurrentController.Frame
    select_tabs(context, frame, [2, 3])

    def enabled(command):
        url, dispatcher = query_command(context, frame, command)
        return dispatcher is not None and command_state(dispatcher, url)

    grouped = {command: enabled(command) for command in COMMANDS.values()}
    select_tabs(context, frame, [2])
    single = enabled(COMMANDS[RENAME])
    select_tabs(context, frame, [0])
    assert not grouped[COMMANDS[RENAME]] and grouped[COMMANDS[DELETE]], grouped
    assert single, "Calc's Rename state did not follow a single selected tab"
    return {"grouped": grouped, "single_rename": single}


def run(context, document, item, picked, observed=None, unchanged=None):
    controller = document.CurrentController
    monitor = monitor_for(document)
    structure = monitor.generation
    observed = observed or snapshot(document)
    menu = SheetMenu(context, controller.Frame, document, controller)
    return menu.run(item, observed, picked, unchanged or (lambda: monitor.check() == structure))


def check_commands(context, document):
    controller, frame = document.CurrentController, document.CurrentController.Frame
    sheets, undo = document.Sheets, document.UndoManager
    evidence: dict[str, Any] = {}

    def grouped_elsewhere():
        # The viewed sheet, Calc's tab group and the targets all differ.
        controller.setActiveSheet(sheets.getByName("Alfa"))
        select_tabs(context, frame, [0, 5])
        return view_of(context, document)

    before_view = grouped_elsewhere()
    assert run(context, document, HIDE, ["Bravo", "Delta"]) == ""
    hidden = [name for name in SIX if not sheets.getByName(name).IsVisible]
    evidence["hide"] = {"hidden": hidden, "undo": list(undo.AllUndoActionTitles)}
    assert hidden == ["Bravo", "Delta"] and len(undo.AllUndoActionTitles) == 1, evidence
    assert view_of(context, document) == before_view, "Hide changed an unaffected view"
    undo.undo()
    assert all(sheets.getByName(name).IsVisible for name in SIX)
    undo.clear()

    grouped_elsewhere()
    before = identities(document)
    assert run(context, document, DELETE, ["Delta", "Echo"]) == ""
    after = identities(document)
    evidence["delete"] = {"names": list(after), "undo": list(undo.AllUndoActionTitles)}
    expected = {name: text for name, text in before.items() if name not in EMPTY}
    assert after == expected and len(undo.AllUndoActionTitles) == 1, evidence
    undo.undo()
    assert identities(document) == before, "One undo did not bring back the deleted sheets"
    undo.clear()
    return evidence


def check_tab_color(context, document):
    """Test the menu route with the real dispatcher and Calc's argument-based colour command."""
    controller, sheets, undo = document.CurrentController, document.Sheets, document.UndoManager
    targets = ["Bravo", "Delta"]
    new_color = 0x3465A4

    def colors():
        return {name: sheets.getByIndex(index).TabColor for index, name in enumerate(SIX)}

    class ColorDispatch:
        def __init__(self, native):
            self.native = native

        def addStatusListener(self, listener, url):
            self.native.addStatusListener(listener, url)

        def removeStatusListener(self, listener, url):
            self.native.removeStatusListener(listener, url)

        def dispatch(self, url, arguments):
            assert not arguments, "The menu should open Calc's dialog"
            self.native.dispatch(url, (prop("TabBgColor", new_color), prop("SynchronMode", True)))

    def with_color(context, frame, command):
        assert command == ".uno:SetTabBgColor", command
        url, native = query_command(context, frame, command)
        assert native is not None
        return url, ColorDispatch(native)

    def verify():
        sheets.getByIndex(1).TabColor = 0xFF0000
        sheets.getByIndex(3).TabColor = 0x00FF00
        before = colors()
        before_cells = identities(document)
        with patch.object(uno_menu, "query_command", with_color):
            for picked, record_changes in ((targets[:1], False), (targets, True)):
                controller.setActiveSheet(sheets.getByIndex(0))
                select_tabs(context, controller.Frame, [0, 5])
                document.RecordChanges = record_changes
                undo.clear()
                assert run(context, document, TAB_COLOR, picked) == ""
                assert view_of(context, document) == (picked[0], picked)
                expected = before | dict.fromkeys(picked, new_color)
                assert colors() == expected, colors()
                assert len(undo.AllUndoActionTitles) == 1, undo.AllUndoActionTitles
                undo.undo()
                assert colors() == before and not undo.AllUndoActionTitles
                assert identities(document) == before_cells

            document.RecordChanges = False
            controller.setActiveSheet(sheets.getByIndex(0))
            select_tabs(context, controller.Frame, [0, 5])
            original_view = view_of(context, document)
            # Calc enables the command for active Bravo even if selected Delta is protected.
            # Protection first arrives during grouping, after the initial permission check.
            listener = Meddler(lambda: sheets.getByIndex(3).protect(""), target="Bravo")
            controller.addActivationEventListener(listener)
            try:
                reason = run(context, document, TAB_COLOR, targets)
                assert listener.applied and "protected" in reason, (listener.seen, reason)
                assert colors() == before and view_of(context, document) == original_view
            finally:
                controller.removeActivationEventListener(listener)
                sheets.getByIndex(3).unprotect("")

            monitor = monitor_for(document)
            generation = monitor.generation
            observed = snapshot(document)
            sheets.removeByName("Delta")
            sheets.insertNewByName("Delta", 3)
            reason = run(
                context,
                document,
                TAB_COLOR,
                targets,
                observed,
                lambda: monitor.check() == generation,
            )
            assert "changed while the menu was open" in reason, reason
            assert colors() == before | {"Delta": -1}
            assert view_of(context, document) == original_view

        for index in (1, 3):
            sheets.getByIndex(index).TabColor = -1
        undo.clear()

    on_main_thread(context, verify)
    return {
        "single_and_grouped": targets,
        "recorded_changes": True,
        "native_undo": True,
        "refused": ["protected during grouping", "replaced after opening"],
    }


def check_hide_views(context, document):
    """Hide keeps an unaffected view and only the still-visible members of its old group."""
    controller, sheets, undo = document.CurrentController, document.Sheets, document.UndoManager
    evidence = []
    for active, tabs, picked in (
        ("Alfa", ["Alfa"], ["Charlie"]),
        ("Alfa", ["Alfa", "Bravo", "Foxtrot"], ["Bravo"]),
        ("Charlie", ["Charlie"], ["Charlie"]),
    ):
        controller.setActiveSheet(sheets.getByName(active))
        select_tabs(context, controller.Frame, [SIX.index(name) for name in tabs])
        undo.clear()
        cells = identities(document)
        before = view_of(context, document)
        assert run(context, document, HIDE, picked) == ""
        after = view_of(context, document)
        assert all(not sheets.getByName(name).IsVisible for name in picked)
        if active in picked:
            assert after[0] not in picked and sheets.getByName(after[0]).IsVisible
        else:
            assert after == (active, [name for name in tabs if name not in picked]), (before, after)
        assert all(sheets.getByName(name).IsVisible for name in after[1])
        assert len(undo.AllUndoActionTitles) == 1
        undo.undo()
        assert all(sheets.getByName(name).IsVisible for name in SIX)
        assert identities(document) == cells
        evidence.append({"before": before, "targets": picked, "after": after, "undo": True})
    undo.clear()
    return evidence


def check_refusals(context, document):
    controller, frame = document.CurrentController, document.CurrentController.Frame
    sheets, undo = document.Sheets, document.UndoManager
    evidence: dict[str, Any] = {}

    def setup():
        controller.setActiveSheet(sheets.getByName("Alfa"))
        select_tabs(context, frame, [0, 5])
        undo.clear()
        return view_of(context, document), identities(document)

    # A replaced target: the structure generation moved.
    before = setup()
    monitor = monitor_for(document)
    structure = monitor.generation
    observed = snapshot(document)
    sheets.removeByName("Charlie")
    sheets.insertNewByName("Charlie", 2)
    titles = list(undo.AllUndoActionTitles)
    reason = run(
        context, document, HIDE, ["Charlie"], observed, lambda: monitor.check() == structure
    )
    assert reason and sheets.getByName("Charlie").IsVisible, reason
    assert list(undo.AllUndoActionTitles) == titles and view_of(context, document) == before[0]
    evidence["replaced"] = reason
    while undo.isUndoPossible():
        undo.undo()
    sheets.getByName("Charlie").getCellRangeByName("B1").String = "identity Charlie"

    # A renamed target: nothing inserted or deleted, but its handle has another name now.
    before = setup()
    observed = snapshot(document)
    sheets.getByName("Charlie").Name = "Spare"
    reason = run(context, document, RENAME, ["Charlie"], observed, lambda: True)
    assert reason and view_of(context, document) == before[0], reason
    evidence["renamed"] = reason
    sheets.getByName("Spare").Name = "Charlie"

    # Protected or hidden after the menu opened.
    for change in ("protected", "hidden"):
        before = setup()
        observed = snapshot(document)
        if change == "protected":
            sheets.getByName("Charlie").protect("")
        else:
            sheets.getByName("Charlie").IsVisible = False
        reason = run(context, document, DELETE, ["Charlie"], observed, lambda: True)
        assert reason and "Charlie" in sheets.ElementNames, (change, reason)
        assert view_of(context, document) == before[0], change
        evidence[change] = reason
        sheets.getByName("Charlie").unprotect("")
        sheets.getByName("Charlie").IsVisible = True

    # Calc refusing after grouping: forced through a test-only adapter; no document makes Calc
    # refuse a command that these checks allow.
    before = setup()
    with patch.object(uno_menu, "command_state", lambda *args: False):
        reason = run(context, document, HIDE, ["Bravo"])
    assert "does not allow" in reason and sheets.getByName("Bravo").IsVisible, reason
    assert view_of(context, document) == before[0], (before[0], view_of(context, document))
    assert not undo.AllUndoActionTitles and identities(document) == before[1]
    evidence["native_refusal_restores_view"] = True
    return evidence


class Meddler(unohelper.Base, XActivationEventListener):
    """Another program's activation listener: when Calc views a sheet, it changes one, once."""

    def __init__(self, change, target=None):
        self.change = change
        self.target = target
        self.applied = False
        self.seen = []

    def activeSpreadsheetChanged(self, aEvent):
        sheet: Any = aEvent.ActiveSheet
        self.seen.append(sheet.getName())
        if not self.applied and (self.target is None or sheet.getName() == self.target):
            self.applied = True
            self.change()

    def disposing(self, Source):
        pass


def check_hide_restoration_callbacks(context, desktop):
    """Activation can move, replace or hide an old grouped sheet during restoration."""
    return {
        change: hide_restoration_callback(context, desktop, change)
        for change in ("move", "replace", "hide")
    }


def hide_restoration_callback(context, desktop, change):
    document = make_book(desktop)
    controller, sheets = document.CurrentController, document.Sheets
    controller.setActiveSheet(sheets.getByName("Alfa"))
    select_tabs(context, controller.Frame, [0, 5])

    def meddle():
        if change == "move":
            sheets.moveByName("Foxtrot", 0)
        elif change == "replace":
            sheets.removeByName("Foxtrot")
            sheets.insertNewByName("Foxtrot", sheets.Count)
            sheets.getByName("Foxtrot").getCellRangeByName("B1").String = "replacement"
        else:
            sheets.getByName("Foxtrot").IsVisible = False

    listener = Meddler(meddle, target="Alfa")
    controller.addActivationEventListener(listener)
    try:
        try:
            result = {}
            on_main_thread(
                context,
                lambda: result.update(reason=run(context, document, HIDE, ["Bravo", "Delta"])),
            )
            assert listener.applied, listener.seen
            view = view_of(context, document)
            if change == "move":
                assert result["reason"] == "" and view == ("Alfa", ["Foxtrot", "Alfa"])
            else:
                assert "could not be restored safely" in result["reason"], result
                assert view == ("Alfa", ["Alfa"]), (change, view)
            assert all(not sheets.getByName(name).IsVisible for name in ("Bravo", "Delta"))
            evidence = {"reason": result["reason"], "view": view, "events": listener.seen}
        finally:
            controller.removeActivationEventListener(listener)
    except BaseException as failure:
        close_after(context, document, failure)
        raise
    close_after(context, document)
    return evidence


def check_listener_changes(context, document):
    """Calc runs activation listeners while it selects a command's targets (reviewer finding).

    Delete targets the empty Delta and Echo while Alfa is viewed with Alfa and Foxtrot grouped.
    A listener then protects, hides or renames Echo, so the command must be refused with the
    view restored; Calc's Delete would skip a protected Echo. Or it moves Foxtrot first, which
    shifts every position: with exactly the targets grouped, Delete removes exactly them; when
    the listener also views another sheet, the view comes back by sheet identity. `run` runs on
    the UI thread, as the list's completion does.
    """
    controller, frame = document.CurrentController, document.CurrentController.Frame
    sheets, undo = document.Sheets, document.UndoManager
    evidence: dict[str, Any] = {}

    def protect():
        sheets.getByName("Echo").protect("")

    def hide():
        sheets.getByName("Echo").IsVisible = False

    def rename():
        sheets.getByName("Echo").Name = "Spare"

    def move():
        sheets.moveByName("Foxtrot", 0)

    def move_and_view():
        sheets.moveByName("Foxtrot", 0)
        controller.setActiveSheet(sheets.getByName("Bravo"))

    for name, change in (
        ("protect", protect),
        ("hide", hide),
        ("rename", rename),
        ("move", move),
        ("move_and_view", move_and_view),
    ):
        controller.setActiveSheet(sheets.getByName("Alfa"))
        select_tabs(context, frame, [0, 5])
        undo.clear()
        before = identities(document)
        monitor = monitor_for(document)
        structure = monitor.generation
        observed = snapshot(document)
        menu = SheetMenu(context, frame, document, controller)
        meddler = Meddler(change)
        out = {}

        def do_run(menu=menu, observed=observed, monitor=monitor, structure=structure, out=out):
            out["reason"] = menu.run(
                DELETE, observed, ["Delta", "Echo"], lambda: monitor.check() == structure
            )

        controller.addActivationEventListener(meddler)
        try:
            on_main_thread(context, do_run)
        finally:
            controller.removeActivationEventListener(meddler)
        active, tabs = view_of(context, document)
        state = {
            "reason": out["reason"],
            "listener_saw": meddler.seen,
            "names": list(sheets.ElementNames),
            "view": [active, sorted(tabs)],
        }
        evidence[name] = state
        if name == "move":
            assert state["reason"] == "", state
            assert sorted(state["names"]) == ["Alfa", "Bravo", "Charlie", "Foxtrot"], state
            assert {n: t for n, t in before.items() if n not in EMPTY} == identities(document)
        else:
            assert state["reason"] and "Delta" in state["names"], state
            assert "Echo" in state["names"] or "Spare" in state["names"], state
            assert state["view"] == ["Alfa", ["Alfa", "Foxtrot"]], state
        # Put the workbook back for the next case.
        while undo.isUndoPossible():
            undo.undo()
        for sheet in ("Echo", "Spare"):
            if sheets.hasByName(sheet):
                sheets.getByName(sheet).unprotect("")
                sheets.getByName(sheet).IsVisible = True
        if sheets.hasByName("Spare"):
            sheets.getByName("Spare").Name = "Echo"
        if list(sheets.ElementNames) != SIX:
            sheets.moveByName("Foxtrot", 5)
        assert list(sheets.ElementNames) == SIX, list(sheets.ElementNames)
        assert identities(document) == before
    undo.clear()
    return evidence


def check_shared_commands(context, desktop, directory):
    """Reopen a synthetic ODS so Calc enters shared mode, then check its command route."""
    provider = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.configuration.ConfigurationProvider", context
    )
    warnings = provider.createInstanceWithArguments(
        "com.sun.star.configuration.ConfigurationUpdateAccess",
        (prop("nodepath", "/org.openoffice.Office.Calc/Misc/SharedDocument"),),
    )
    path = (directory / "sheet-commands-shared.ods").as_uri()
    prior_warning = warnings.getPropertyValue("ShowWarning")
    warnings.setPropertyValue("ShowWarning", False)
    warnings.commitChanges()
    try:
        seed_editable = make_book(desktop)
        try:
            seed_editable.RecordChanges = True
            settings = seed_editable.createInstance("com.sun.star.document.Settings")
            settings.setPropertyValue("IsDocumentShared", True)
            seed_editable.storeAsURL(path, ())
        except BaseException as failure:
            close_after(context, seed_editable, failure)
            raise
        close_after(context, seed_editable)

        document = desktop.loadComponentFromURL(path, "_blank", 0, ())
        try:
            return_state = shared_command_states(context, document)
        except BaseException as failure:
            close_after(context, document, failure)
            raise
        close_after(context, document)
        return return_state
    finally:
        warnings.setPropertyValue("ShowWarning", prior_warning)
        warnings.commitChanges()
        warnings.dispose()


def shared_command_states(context, document):
    frame = document.CurrentController.Frame
    assert not document.isReadonly() and document.RecordChanges
    native = {}
    for item, command in COMMANDS.items():
        url, dispatcher = query_command(context, frame, command)
        assert dispatcher is not None, command
        native[item] = command_state(dispatcher, url)
    assert native == {INSERT: True, DELETE: False, RENAME: False, HIDE: True, TAB_COLOR: False}

    popup = states(context, document, ["Charlie"])
    assert {item: popup[item][0] for item in COMMANDS} == native, popup
    assert "recorded" in popup[DELETE][1], popup
    select_tabs(context, frame, [0, 5])

    def state():
        return (
            view_of(context, document),
            identities(document),
            document.Sheets.getByName("Charlie").TabColor,
            list(document.UndoManager.AllUndoActionTitles),
        )

    before = state()
    refusals = {}
    for item, reason in ((RENAME, "renamed"), (TAB_COLOR, "tab color")):
        message = popup[item][1]
        assert reason in message and "shared" in message, popup

        def invoke(item=item):
            refusals[COMMANDS[item]] = run(context, document, item, ["Charlie"])

        on_main_thread(context, invoke)
        assert refusals[COMMANDS[item]] == message, refusals
        assert state() == before, (before, state())
    return {
        "native_states": {COMMANDS[i]: enabled for i, enabled in native.items()},
        "refusals": refusals,
        "batch_rename": check_shared_batch_rename(context, document),
    }


def check_shared_batch_rename(context, document):
    picked = ["Bravo", "Charlie"]
    popup = states(context, document, picked)
    before_view = view_of(context, document)
    before_names = identities(document)
    before_history = list(document.UndoManager.AllUndoActionTitles)
    observed = snapshot(document)
    plan = plan_renames(tuple(before_names), [("Bravo", "New Bravo"), ("Charlie", "New Charlie")])
    checked = {}
    applied = []

    def invoke():
        checked["preflight"] = preflight(context, document, observed, plan)
        applied.append(apply_renames(context, document, observed, plan))

    on_main_thread(context, invoke)
    enabled, reason, _ = popup[RENAME_SHEETS]
    assert not enabled and "shared spreadsheet" in reason, (popup, applied)
    assert checked["preflight"] == reason, checked
    assert applied[0].status == "refused" and applied[0].message == reason, applied
    assert identities(document) == before_names
    assert view_of(context, document) == before_view
    assert list(document.UndoManager.AllUndoActionTitles) == before_history
    return reason


def exercise(context, desktop, directory, output):
    document = make_book(desktop)
    try:
        result = {
            "states": check_states(context, document, directory, desktop),
            "native_state": check_native_state(context, document),
            "commands": check_commands(context, document),
            "hide_views": check_hide_views(context, document),
            "refusals": check_refusals(context, document),
            "listener_changes": check_listener_changes(context, document),
            "tab_color": check_tab_color(context, document),
        }
    except BaseException as failure:
        close_after(context, document, failure)
        raise
    close_after(context, document)
    result["hide_restoration_callbacks"] = check_hide_restoration_callbacks(context, desktop)
    result["shared_commands"] = check_shared_commands(context, desktop, directory)
    return result

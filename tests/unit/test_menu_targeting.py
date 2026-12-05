"""The menu groups Calc's tabs only when a built-in command runs, after every check."""

from collections.abc import Callable
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from sheet_manager.rename import Plan, plan_renames, quoted
from sheet_manager.selection import Ref
from tests.unit.source_methods import function, method

INSERT, DELETE, RENAME, HIDE, SHOW, TAB_COLOR = 2, 3, 4, 5, 1, 7
COMMANDS = {
    INSERT: ".uno:Insert",
    DELETE: ".uno:Remove",
    RENAME: ".uno:RenameTable",
    HIDE: ".uno:Hide",
    TAB_COLOR: ".uno:SetTabBgColor",
}
STALE = "stale"
MENU = "src/sheet_manager/uno_menu.py"


def _stale() -> str:
    return STALE


def menu_function(name: str) -> Any:
    """A module-level function of uno_menu, without importing LibreOffice's modules."""
    namespace = {
        "Snapshot": object,
        "tr": str,
        "quoted": quoted,
        "_stale": _stale,
        "INSERT": INSERT,
        "DELETE": DELETE,
        "RENAME": RENAME,
        "HIDE": HIDE,
        "TAB_COLOR": TAB_COLOR,
        "is_document_shared": function(
            "src/sheet_manager/uno_calc.py", "is_document_shared", {"Any": Any}
        ),
    }
    return function(MENU, name, namespace)


class Sheet:
    """A retained sheet handle: its name can change under it, as Calc's handles do."""

    def __init__(self, name: str, visible: bool = True, protected: bool = False) -> None:
        self.name = name
        self.IsVisible = visible
        self.protected = protected

    def getName(self) -> str:
        return self.name

    def isProtected(self) -> bool:
        return self.protected


class Calc:
    """Calc's view as far as the menu sees it, with its tab-selection rules.

    Selected tabs always include the viewed sheet. Selecting tabs keeps the viewed sheet when it
    is among them and views the first otherwise; viewing a sheet outside the group ends it.
    """

    def __init__(self, names: list[str], active: str, tabs: list[str]) -> None:
        self.sheets = [Sheet(name) for name in names]
        self.active = active
        self.tabs = list(tabs)
        self.refuse_selection = False
        self.readonly = self.protected = self.recording = self.shared = False
        self.dispatched: list[str] = []
        self.enabled = True
        self.lookup_aliases: dict[str, str] = {}
        # Other code that Calc runs inside a step: activation listeners during selection, or
        # dispatch interceptors and status queries while the command is looked up.
        self.on_select: Callable[[], None] | None = None
        self.on_state: Callable[[], None] | None = None
        # Where a UNO call fails: "query", "state", or "dispatch" (after Calc began the command).
        self.fail: str | None = None
        self.on_dispatch: Callable[[], None] | None = None
        self.on_activate: Callable[[], None] | None = None
        self.hide_completed = True
        self.arguments: tuple[Any, ...] = ()

    def by_name(self, name: str) -> Sheet:
        return next(sheet for sheet in self.sheets if sheet.name == name)

    def lookup(self, name: str) -> Sheet:
        return self.by_name(self.lookup_aliases.get(name, name))

    def order(self) -> list[str]:
        return [sheet.name for sheet in self.sheets]

    def set_active(self, sheet: Sheet) -> None:
        self.active = sheet.name
        if sheet.name not in self.tabs:
            self.tabs = [sheet.name]
        if self.on_activate is not None:
            hook, self.on_activate = self.on_activate, None
            hook()

    def select(self, context: object, frame: object, indices: list[int]) -> None:
        if self.refuse_selection:
            self.refuse_selection = False
            self.tabs = [self.order()[indices[0]]]  # Calc took only part of the group, once.
        else:
            self.tabs = [self.order()[index] for index in indices]
        if self.active not in self.tabs:
            self.active = self.tabs[0]
        if self.on_select is not None:
            hook, self.on_select = self.on_select, None
            hook()

    def selected(self, context: object, controller: object) -> list[int]:
        order = self.order()
        return sorted(order.index(name) for name in self.tabs)

    def view(self) -> tuple[str, list[str]]:
        return self.active, sorted(self.tabs, key=self.order().index)

    def document(self) -> SimpleNamespace:
        return SimpleNamespace(
            getSheets=lambda: SimpleNamespace(
                getElementNames=self.order,
                getByName=self.lookup,
            ),
            isReadonly=lambda: self.readonly,
            isProtected=lambda: self.protected,
            getPropertyValue=self.property,
            createInstance=self.create_instance,
        )

    def create_instance(self, service: str) -> SimpleNamespace:
        assert service == "com.sun.star.document.Settings"
        return SimpleNamespace(getPropertyValue=self.property)

    def property(self, name: str) -> object:
        return {"RecordChanges": self.recording, "IsDocumentShared": self.shared}.get(name)

    def snapshot(self) -> SimpleNamespace:
        return SimpleNamespace(
            sheets=[SimpleNamespace(name=sheet.name) for sheet in self.sheets],
            handles=list(self.sheets),
        )


class Disposed(Exception):
    """Stands in for UNO's DisposedException."""


@dataclass(frozen=True)
class View:
    active: Ref
    tabs: tuple[Ref, ...]
    visible: frozenset[str]


def bound_menu(
    calc: Calc, report: Callable[[str], None] | None = None, *, dispatches: bool = True
) -> SimpleNamespace:
    """SheetMenu's targeting methods from the source, bound to a fake Calc."""
    refusal = menu_function("command_refusal")

    def record(url: str, arguments: tuple[Any, ...]) -> None:
        calc.dispatched.append(url)
        calc.arguments = arguments
        if calc.fail == "dispatch":
            raise RuntimeError("injected failure inside the command")
        if url == COMMANDS[HIDE] and calc.hide_completed:
            index = calc.order().index(calc.active)
            for name in calc.tabs:
                calc.by_name(name).IsVisible = False
            # Native Hide prefers the next visible sheet, then one before it.
            order = calc.sheets[index:] + list(reversed(calc.sheets[:index]))
            calc.active = next(sheet.name for sheet in order if sheet.IsVisible)
            calc.tabs = [calc.active]
        if calc.on_dispatch is not None:
            calc.on_dispatch()

    def query(context: object, frame: object, command: str) -> tuple[str, object]:
        if calc.fail == "query":
            raise RuntimeError("injected failure looking up the command")
        dispatcher = SimpleNamespace(dispatch=record)
        # None: the frame had no dispatcher for the command.
        return command, dispatcher if dispatches else None

    def state(dispatcher: object, url: str) -> bool:
        if calc.fail == "state":
            raise RuntimeError("injected failure reading the command's state")
        if calc.on_state is not None:
            hook, calc.on_state = calc.on_state, None
            hook()
        return calc.enabled

    def property_value(name: str, value: object) -> SimpleNamespace:
        return SimpleNamespace(Name=name, Value=value)

    namespace: dict[str, Any] = {
        "Snapshot": object,
        "Callable": Callable,
        "MenuView": View,
        "Ref": Ref,
        "tr": str,
        "_stale": _stale,
        "COMMANDS": COMMANDS,
        "HIDE": HIDE,
        "prop": property_value,
        "command_refusal": refusal,
        "query_command": query,
        "command_state": state,
        "report": report or Mock(),
        "DisposedException": Disposed,
        "select_tabs": calc.select,
        "selected_tabs": calc.selected,
    }
    owner = SimpleNamespace(
        _context=object(),
        _frame=object(),
        _document=calc.document(),
        _controller=SimpleNamespace(
            getActiveSheet=lambda: calc.by_name(calc.active), setActiveSheet=calc.set_active
        ),
    )
    for name in (
        "capture_view",
        "_view_indices",
        "restore_view",
        "_after_hide",
        "group_calc_tabs",
        "_dispatch_refusal",
        "run",
    ):
        function = method(MENU, "SheetMenu", name, dict(namespace))

        def bind(*args: Any, function: Any = function) -> Any:
            return function(owner, *args)

        setattr(owner, name, bind)
    return owner


NAMES = ["Alfa", "Bravo", "Charlie", "Delta", "Echo"]


@pytest.mark.parametrize("pair", [("ﬁ", "fi"), ("I", "ı")])
@pytest.mark.parametrize("indices", [(0,), (1,), (0, 1)])
def test_delete_refuses_either_side_of_a_lookup_collision(
    pair: tuple[str, str], indices: tuple[int, ...]
) -> None:
    first, second = pair
    calc = Calc([first, second, "Last"], "Last", ["Last"])
    calc.lookup_aliases[second] = first
    menu = bound_menu(calc)
    before = calc.view()
    reason = menu.run(DELETE, calc.snapshot(), [pair[i] for i in indices], lambda: True)
    assert quoted(first) in reason and quoted(second) in reason
    assert "undo" in reason and "Rename" in reason
    assert calc.view() == before and not calc.dispatched
    # An unrelated sheet is still deletable in the same workbook.
    assert menu.run(DELETE, calc.snapshot(), ["Last"], lambda: True) == ""
    assert calc.dispatched == [COMMANDS[DELETE]]


@pytest.mark.parametrize("when", ["grouping", "state"])
def test_delete_rechecks_lookup_after_native_callbacks(when: str) -> None:
    calc = Calc(["ﬁ", "fi", "Last"], "Last", ["Last"])
    menu = bound_menu(calc)

    def change_lookup() -> None:
        calc.lookup_aliases["fi"] = "ﬁ"

    if when == "grouping":
        calc.on_select = change_lookup
    else:
        calc.on_state = change_lookup
    before = calc.view()
    reason = menu.run(DELETE, calc.snapshot(), ["ﬁ"], lambda: True)
    assert "undo" in reason and not calc.dispatched
    assert calc.view() == before


def fresh() -> Calc:
    # The viewed sheet, the grouped tabs and the targets below all differ.
    return Calc(NAMES, "Alfa", ["Alfa", "Bravo"])


@pytest.mark.parametrize(
    ("item", "picked", "view"),
    [
        (RENAME, ["Delta"], ("Delta", ["Delta"])),
        (INSERT, ["Delta"], ("Delta", ["Delta"])),
        (DELETE, ["Charlie", "Echo"], ("Charlie", ["Charlie", "Echo"])),
        (TAB_COLOR, ["Charlie", "Echo"], ("Charlie", ["Charlie", "Echo"])),
    ],
)
def test_command_runs_on_exactly_its_targets_and_keeps_calc_there(
    item: int, picked: list[str], view: tuple[str, list[str]]
) -> None:
    """Calc stays on the targets after dispatch: its dialogs can still be open (#100)."""
    calc = fresh()
    menu = bound_menu(calc)
    assert menu.run(item, calc.snapshot(), picked, lambda: True) == ""
    assert calc.dispatched == [COMMANDS[item]]
    assert calc.view() == view
    assert calc.arguments == ()


@pytest.mark.parametrize(
    ("active", "tabs", "picked", "expected"),
    [
        ("Alfa", ["Alfa", "Bravo"], ["Charlie", "Echo"], ("Alfa", ["Alfa", "Bravo"])),
        ("Alfa", ["Alfa", "Bravo"], ["Bravo"], ("Alfa", ["Alfa"])),
        ("Charlie", ["Charlie"], ["Charlie"], ("Delta", ["Delta"])),
    ],
)
def test_hide_restores_only_the_unaffected_visible_view(
    active: str, tabs: list[str], picked: list[str], expected: tuple[str, list[str]]
) -> None:
    calc = Calc(NAMES, active, tabs)
    menu = bound_menu(calc)
    assert menu.run(HIDE, calc.snapshot(), picked, lambda: True) == ""
    assert calc.view() == expected
    assert [sheet.name for sheet in calc.sheets if not sheet.IsVisible] == picked
    assert [(p.Name, p.Value) for p in calc.arguments] == [("SynchronMode", True)]


@pytest.mark.parametrize("change", ["proof", "rename", "hide", "incomplete", "error"])
def test_hide_does_not_restore_an_unproved_view(change: str) -> None:
    calc = fresh()
    observed = calc.snapshot()
    menu = bound_menu(calc)
    valid = True

    def changed() -> None:
        nonlocal valid
        if change == "proof":
            # A delete/reinsert with the same names can leave convincing handles.
            valid = False
        elif change == "rename":
            calc.by_name("Alfa").name = "Other"
        elif change == "hide":
            calc.by_name("Bravo").IsVisible = False
        elif change == "error":
            menu._controller.setActiveSheet = Mock(side_effect=RuntimeError("restore failed"))

    calc.hide_completed = change != "incomplete"
    calc.on_dispatch = changed
    reason = menu.run(HIDE, observed, ["Charlie"], lambda: valid)
    assert "could not be restored safely" in reason
    assert calc.active != "Alfa"
    assert calc.dispatched == [COMMANDS[HIDE]]


@pytest.mark.parametrize("change", ["move", "proof", "rename", "hide", "activate"])
def test_hide_rechecks_restoration_after_activation(change: str) -> None:
    calc = fresh()
    observed = calc.snapshot()
    menu = bound_menu(calc)
    valid = True

    def changed() -> None:
        nonlocal valid
        if change == "move":
            echo = calc.by_name("Echo")
            calc.sheets.remove(echo)
            calc.sheets.insert(0, echo)
        elif change == "proof":
            valid = False
        elif change == "rename":
            calc.by_name("Bravo").name = "Other"
        elif change == "hide":
            calc.by_name("Bravo").IsVisible = False
        else:
            calc.active, calc.tabs = "Delta", ["Delta"]

    calc.on_activate = changed
    reason = menu.run(HIDE, observed, ["Charlie"], lambda: valid)
    if change == "move":
        assert reason == "" and calc.view() == ("Alfa", ["Alfa", "Bravo"])
    else:
        assert "could not be restored safely" in reason
        assert calc.tabs != ["Alfa", "Bravo"]


def test_hide_rechecks_proof_after_restoring_the_tab_group() -> None:
    calc = fresh()
    menu = bound_menu(calc)
    valid = True

    def invalidate() -> None:
        nonlocal valid
        valid = False

    def after_activation() -> None:
        calc.on_select = invalidate

    calc.on_activate = after_activation
    reason = menu.run(HIDE, calc.snapshot(), ["Charlie"], lambda: valid)
    assert "could not be restored safely" in reason
    assert not valid


@pytest.mark.parametrize(
    "change",
    [
        "unchanged-false",
        "renamed",
        "hidden",
        "protected",
        "readonly",
        "structure",
        "recording",
    ],
)
def test_changed_targets_are_refused_before_calc_is_touched(change: str) -> None:
    calc = fresh()
    observed = calc.snapshot()
    menu = bound_menu(calc)
    target = calc.by_name("Delta")
    unchanged = True
    if change == "unchanged-false":
        unchanged = False
    elif change == "renamed":
        target.name = "Other"
    elif change == "hidden":
        target.IsVisible = False
    elif change == "protected":
        target.protected = True
    elif change == "readonly":
        calc.readonly = True
    elif change == "structure":
        calc.protected = True
    else:
        calc.recording = True
    before = calc.view()
    # Delete is refused for all of them; protection and recording also block Rename or not.
    reason = menu.run(DELETE, observed, ["Delta"], lambda: unchanged)
    assert reason, change
    assert calc.view() == before and not calc.dispatched, "A refused command touched Calc"
    if change in ("renamed", "unchanged-false"):
        assert reason == STALE


@pytest.mark.parametrize("failure", ["native-disabled", "changed-after-grouping", "no-dispatch"])
def test_refusal_after_grouping_restores_the_view(failure: str) -> None:
    calc = fresh()
    calc.enabled = failure != "native-disabled"
    menu = bound_menu(calc, dispatches=failure != "no-dispatch")
    calls = 0

    def unchanged() -> bool:
        nonlocal calls
        calls += 1
        # A structural change reported after grouping stays reported.
        return failure != "changed-after-grouping" or calls == 1

    before = calc.view()
    reason = menu.run(RENAME, calc.snapshot(), ["Delta"], unchanged)
    assert reason and not calc.dispatched
    if failure == "changed-after-grouping":
        # The targets cannot be proved any more, so neither can the earlier view's sheets.
        assert reason == STALE
        assert calc.view() == ("Delta", ["Delta"])
    else:
        assert "does not allow" in reason
        assert calc.view() == before, "The view from before the refused command was not restored"


@pytest.mark.parametrize("when", ["grouping", "state"])
@pytest.mark.parametrize("change", ["protect", "hide", "rename", "regroup", "view"])
def test_changes_made_by_code_calc_runs_before_dispatch_are_refused(when: str, change: str) -> None:
    """An activation listener, interceptor or status query can change a target before dispatch.

    Calc runs activation listeners while it selects the targets, and the frame's interceptors
    while the command is looked up. A change there must be refused: Calc's Delete would skip a
    sheet protected meanwhile, and Rename would act on whatever sheet is viewed.
    """
    calc = fresh()
    menu = bound_menu(calc)
    picked = ["Charlie"] if change == "view" else ["Charlie", "Echo"]
    item = RENAME if change == "view" else DELETE

    def meddle() -> None:
        echo = calc.by_name("Echo")
        if change == "protect":
            echo.protected = True
        elif change == "hide":
            echo.IsVisible = False
        elif change == "rename":
            echo.name = "Other"
            calc.tabs = ["Other" if name == "Echo" else name for name in calc.tabs]
        elif change == "regroup":
            calc.tabs = ["Charlie"]
        else:
            calc.active, calc.tabs = "Bravo", ["Bravo", "Charlie"]

    if when == "grouping":
        calc.on_select = meddle
    else:
        calc.on_state = meddle
    before = calc.view()
    reason = menu.run(item, calc.snapshot(), picked, lambda: True)
    assert reason and not calc.dispatched, (when, change, reason)
    if change in ("protect", "hide"):
        assert calc.view() == before, "The view from before the refused command was not restored"


@pytest.mark.parametrize("item, picked", [(RENAME, ["Charlie"]), (TAB_COLOR, ["Charlie", "Echo"])])
def test_sharing_started_during_command_state_check(item: int, picked: list[str]) -> None:
    calc = fresh()
    menu = bound_menu(calc)

    def start_sharing() -> None:
        calc.shared = calc.recording = True

    calc.on_state = start_sharing
    before = calc.view()
    reason = menu.run(item, calc.snapshot(), picked, lambda: True)
    assert "shared spreadsheet" in reason
    assert not calc.dispatched
    assert calc.view() == before


@pytest.mark.parametrize("taken", ["partly", "exactly"])
def test_sheet_moved_while_grouping(taken: str) -> None:
    """An activation listener moves a sheet while Calc selects the targets.

    Calc's selected tabs follow their sheets, so the earlier selection's indices name other
    sheets afterwards. If Calc took the targets only partly, the view comes back by sheet
    identity, not by those indices; if it took exactly them, the command acts on exactly them.
    """
    calc = fresh()  # Alfa viewed; Alfa and Bravo grouped.
    menu = bound_menu(calc)

    def move_echo_first() -> None:
        echo = calc.by_name("Echo")
        calc.sheets.remove(echo)
        calc.sheets.insert(0, echo)
        if taken == "partly":
            calc.tabs = ["Charlie"]
            calc.active = "Charlie"

    calc.on_select = move_echo_first
    reason = menu.run(DELETE, calc.snapshot(), ["Charlie", "Echo"], lambda: True)
    if taken == "partly":
        assert "could not select" in reason and not calc.dispatched, reason
        assert calc.view() == ("Alfa", ["Alfa", "Bravo"]), calc.view()
    else:
        assert reason == "" and calc.dispatched == [COMMANDS[DELETE]], reason
        assert sorted(calc.tabs) == ["Charlie", "Echo"]


@pytest.mark.parametrize("where", ["query", "state"])
def test_failure_before_dispatch_restores_the_view(where: str) -> None:
    """A UNO error after grouping but before the command was dispatched: nothing ran."""
    calc = fresh()
    calc.fail = where
    logged = Mock()
    menu = bound_menu(calc, logged)
    before = calc.view()
    reason = menu.run(RENAME, calc.snapshot(), ["Delta"], lambda: True)
    assert reason and not calc.dispatched, reason
    assert calc.view() == before, "The view from before the failed command was not restored"
    logged.assert_called_once()


@pytest.mark.parametrize("item", [RENAME, INSERT, DELETE, HIDE])
def test_failure_inside_dispatch_keeps_calc_on_its_targets(item: int) -> None:
    """A UNO error once Calc began the command: it may have opened a dialog or acted already.

    Restoring the earlier view could send an open Rename or Insert dialog to the wrong sheet
    (#100), so Calc stays on the targets and the outcome is reported as uncertain.
    """
    calc = fresh()
    calc.fail = "dispatch"
    logged = Mock()
    menu = bound_menu(calc, logged)
    picked = ["Charlie", "Echo"] if item in (DELETE, HIDE) else ["Delta"]
    reason = menu.run(item, calc.snapshot(), picked, lambda: True)
    assert calc.dispatched == [COMMANDS[item]]
    assert "may have" in reason, reason
    assert calc.view() == (picked[0], picked), "The view moved away from a started command"
    logged.assert_called_once()


def test_failed_restoration_after_a_failure_before_dispatch_is_reported() -> None:
    calc = fresh()
    calc.fail = "state"
    logged = Mock()
    menu = bound_menu(calc, logged)

    def broken(sheet: Sheet) -> None:
        raise RuntimeError("injected UNO error while restoring")

    menu._controller.setActiveSheet = broken
    reason = menu.run(RENAME, calc.snapshot(), ["Delta"], lambda: True)
    assert "could not verify" in reason and "could not be restored" in reason, reason
    assert logged.call_count == 2 and not calc.dispatched


def test_closed_view_during_a_command_is_not_reported_as_a_refusal() -> None:
    calc = fresh()
    menu = bound_menu(calc)

    def closed() -> None:
        raise Disposed("the window closed")

    calc.on_state = closed
    with pytest.raises(Disposed):
        menu.run(RENAME, calc.snapshot(), ["Delta"], lambda: True)
    assert not calc.dispatched


def test_partial_grouping_restores_the_users_tabs() -> None:
    calc = fresh()
    calc.refuse_selection = True
    menu = bound_menu(calc)
    before = calc.view()
    reason = menu.run(DELETE, calc.snapshot(), ["Charlie", "Echo"], lambda: True)
    assert "could not select" in reason and not calc.dispatched
    assert calc.view() == before


def test_failed_restoration_is_reported_with_the_refusal() -> None:
    calc = fresh()
    calc.enabled = False
    logged = Mock()
    original = calc.select

    def stuck(context: object, frame: object, indices: list[int]) -> None:
        if not calc.dispatched and calc.tabs != ["Alfa", "Bravo"]:
            return  # After grouping, Calc takes no further selection.
        original(context, frame, indices)

    calc.select = stuck  # type: ignore[method-assign]
    menu = bound_menu(calc, logged)
    reason = menu.run(RENAME, calc.snapshot(), ["Delta"], lambda: True)
    assert "does not allow" in reason and "could not be restored" in reason, reason
    logged.assert_called_once()
    assert not calc.dispatched


@pytest.mark.parametrize(
    ("item", "picked", "setup", "expected"),
    [
        (INSERT, ["Bravo", "Delta"], None, "Choose one sheet to insert"),
        (RENAME, ["Bravo", "Delta"], None, "Choose one sheet to rename"),
        (DELETE, ["Bravo", "Delta"], None, ""),
        (HIDE, ["Bravo", "Delta"], None, ""),
        (RENAME, ["Delta"], "hidden", "Show the hidden sheets first."),
        (INSERT, ["Delta"], "hidden", "Show the hidden sheets first."),
        (HIDE, ["Bravo", "Delta"], "hidden", "Show the hidden sheets first."),
        (RENAME, ["Delta"], "protected", "This sheet is protected."),
        (INSERT, ["Delta"], "protected", ""),
        (HIDE, ["Delta"], "protected", ""),
        (DELETE, ["Bravo", "Delta"], "protected", "Protected sheets cannot be deleted."),
        (DELETE, ["Delta"], "recording", "while changes are being recorded"),
        (RENAME, ["Delta"], "recording", ""),
        (RENAME, ["Delta"], "shared", "renamed in a shared spreadsheet"),
        (TAB_COLOR, ["Bravo", "Delta"], "shared", "changed in a shared spreadsheet"),
        (INSERT, ["Delta"], "shared", ""),
        (HIDE, ["Delta"], "shared", ""),
        (DELETE, ["Delta"], "shared", "while changes are being recorded"),
        (TAB_COLOR, ["Bravo", "Delta"], None, ""),
        (TAB_COLOR, ["Bravo", "Delta"], "protected", "cannot be changed for protected sheets"),
        (TAB_COLOR, ["Delta", "Bravo"], "protected", "cannot be changed for protected sheets"),
        (TAB_COLOR, ["Bravo", "Delta"], "hidden", "Show the hidden sheets first."),
        (TAB_COLOR, ["Delta"], "recording", ""),
        (TAB_COLOR, ["Delta"], "readonly", "read-only"),
        (TAB_COLOR, ["Bravo", "Delta"], "structure", "structure is protected"),
        (INSERT, ["Delta"], "readonly", "read-only"),
        (HIDE, ["Delta"], "structure", "structure is protected"),
        (DELETE, NAMES, None, "At least one other sheet must stay visible."),
        (HIDE, ["Alfa", "Bravo", "Charlie", "Delta"], "last-visible", "must stay visible"),
        (DELETE, ["Alfa"], "renamed", STALE),
        (DELETE, ["Zulu"], None, STALE),
        (DELETE, [], None, STALE),
    ],
)
def test_command_refusal(item: int, picked: list[str], setup: str | None, expected: str) -> None:
    calc = fresh()
    if setup == "hidden":
        calc.by_name("Delta").IsVisible = False
    elif setup == "protected":
        calc.by_name("Delta").protected = True
    elif setup == "recording":
        calc.recording = True
    elif setup == "shared":
        calc.shared = calc.recording = True
    elif setup == "readonly":
        calc.readonly = True
    elif setup == "structure":
        calc.protected = True
    elif setup == "last-visible":
        calc.by_name("Echo").IsVisible = False
    observed = calc.snapshot()
    if setup == "renamed":
        calc.by_name("Alfa").name = "Spare"
    reason = menu_function("command_refusal")(calc.document(), observed, item, picked)
    assert (reason == "") if not expected else (expected in reason), reason


def test_unverifiable_state_is_refused() -> None:
    calc = fresh()
    document = calc.document()

    def broken() -> bool:
        raise RuntimeError("disposed")

    document.isReadonly = broken
    reason = menu_function("command_refusal")(document, calc.snapshot(), RENAME, ["Delta"])
    assert reason == "Sheet Manager could not verify that this is safe."


@pytest.mark.parametrize("recording, shared", [(False, False), (True, False), (True, True)])
def test_batch_rename_popup_and_apply_recheck_sharing(recording: bool, shared: bool) -> None:
    calc = fresh()
    calc.recording, calc.shared = recording, shared
    document = calc.document()
    undo = Mock()
    undo.isLocked.return_value = False
    undo.getAllUndoActionTitles.return_value = ()
    document.getUndoManager = Mock(return_value=undo)

    def read_property(name: str) -> object:
        return True if name == "IsUndoEnabled" else calc.property(name)

    document.getPropertyValue = read_property
    observed = calc.snapshot()
    picked = ["Charlie", "Delta"]
    reason = "Sheets cannot be renamed in a shared spreadsheet."
    namespace: dict[str, Any] = {
        "Any": Any,
        "Snapshot": object,
        "Plan": Plan,
        "tr": str,
        "_stale": _stale,
        "is_document_shared": function(
            "src/sheet_manager/uno_calc.py", "is_document_shared", {"Any": Any}
        ),
        "is_current": Mock(return_value=True),
        "undo_steps": Mock(return_value=100),
        "plan_renames": plan_renames,
        "Result": Mock(),
    }
    adapter = "src/sheet_manager/uno_rename.py"
    for name in ("_handles", "_refusal", "rename_refusal", "preflight", "apply_renames"):
        namespace[name] = function(adapter, name, namespace)
    popup = Mock()
    rename_sheets = 6
    add_commands = method(
        MENU,
        "SheetMenu",
        "_add_commands",
        {
            **namespace,
            "COMMANDS": COMMANDS,
            "INSERT": INSERT,
            "DELETE": DELETE,
            "RENAME": RENAME,
            "HIDE": HIDE,
            "SHOW": SHOW,
            "TAB_COLOR": TAB_COLOR,
            "RENAME_SHEETS": rename_sheets,
            "hidden_targets": Mock(return_value=[]),
            "_labels": Mock(return_value=dict.fromkeys(COMMANDS, "Calc command")),
            "command_label": Mock(return_value="Calc command"),
            "command_refusal": Mock(return_value=""),
        },
    )
    owner = SimpleNamespace(_context=object(), _document=document)
    enabled = add_commands(owner, popup, observed, picked)
    assert (rename_sheets in enabled) == (not shared)
    popup.enableItem.assert_any_call(rename_sheets, not shared)
    popup.setTipHelpText.assert_any_call(rename_sheets, reason if shared else "")

    # Sharing can start after the popup accepted the command. Neither the dialog's
    # preflight nor the apply path may reach the undo context or the sheet writes.
    calc.shared = True
    document.getUndoManager.reset_mock()
    plan = plan_renames(calc.order(), [("Charlie", "One"), ("Delta", "Two")])
    assert namespace["preflight"](owner._context, document, observed, plan) == reason
    namespace["apply_renames"](owner._context, document, observed, plan)
    namespace["Result"].assert_called_once_with("refused", reason)
    document.getUndoManager.assert_not_called()


def with_build(owner: SimpleNamespace) -> SimpleNamespace:
    build = method(MENU, "SheetMenu", "build", {"Snapshot": object, "HELP": 20006, "tr": str})

    def bound_build(observed: object, picked: list[str]) -> object:
        return build(owner, observed, picked)

    owner.build = bound_build
    return owner


def show_owner(popup: Mock, enabled: set[int]) -> SimpleNamespace:
    return with_build(
        SimpleNamespace(
            is_open=False,
            _closed_at=0,
            _popup=lambda: popup,
            _add_commands=Mock(return_value=set(enabled)),
            _add_actions=Mock(return_value=set()),
            group_calc_tabs=Mock(),
            capture_view=Mock(),
            run=Mock(),
        )
    )


def show_function() -> Any:
    return method(
        MENU,
        "SheetMenu",
        "show",
        {
            "time": SimpleNamespace(monotonic=lambda: 100),
            "REPEAT_GUARD_SECONDS": 0.3,
            "Snapshot": object,
            "HELP": 20006,
            "Rectangle": Mock(),
            "tr": str,
        },
    )


@pytest.mark.parametrize("choice", [RENAME, DELETE, 20002, 20006, 0])
def test_opening_or_choosing_from_the_menu_never_targets_calc(choice: int) -> None:
    popup = Mock()
    popup.execute.return_value = choice
    popup.getItemCount.return_value = 0
    owner = show_owner(popup, {DELETE})
    owner._add_actions.return_value = {20002}
    chosen = show_function()(owner, object(), 4, 8, object(), ["Bravo", "Delta"])
    # Rename is disabled for two targets: even if a stale popup returned it, it is not chosen.
    assert chosen == (None if choice in (RENAME, 0) else choice)
    owner.group_calc_tabs.assert_not_called()
    owner.capture_view.assert_not_called()
    owner.run.assert_not_called()
    assert not owner.is_open and owner._closed_at == 100


def test_refused_repeat_and_open_menu_build_no_popup() -> None:
    popup = Mock()
    owner = show_owner(popup, {DELETE})
    owner._closed_at = 99.9  # gtk3's duplicate request
    assert show_function()(owner, object(), 0, 0, object(), ["Delta"]) is None
    owner.is_open, owner._closed_at = True, 0
    assert show_function()(owner, object(), 0, 0, object(), ["Delta"]) is None
    assert owner.is_open, "A refused reopen must not end the menu that is still open"
    popup.execute.assert_not_called()


@pytest.mark.parametrize("stopped", [False, True])
def test_menu_completion_touches_no_calc_view(stopped: bool) -> None:
    controller = Mock()
    caller = SimpleNamespace(
        _disposed=False,
        _tabs=SimpleNamespace(stopped=stopped, acknowledge=Mock()),
        _activating=True,
        _menu_context=True,
        _context_target=object(),
        _menu=SimpleNamespace(_controller=controller),
        refresh=Mock(),
        _selection=SimpleNamespace(revalidate=Mock()),
        _show_selection=Mock(),
    )
    finish = method("src/sheet_manager/uno_list.py", "SheetList", "_finish_menu", {})
    finish(caller)
    assert not controller.mock_calls, "Completing the menu changed Calc's view"
    assert not caller._activating and not caller._menu_context and caller._context_target is None
    caller._tabs.acknowledge.assert_called_once()
    if stopped:
        caller.refresh.assert_not_called()
    else:
        caller.refresh.assert_called_once()
        caller._selection.revalidate.assert_called_once()

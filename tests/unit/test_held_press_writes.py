"""The write of a held press on a picked row waits for its release or its drag (#359).

A plain press on a picked row keeps the picks, and VCL's selection engine leaves the tree as it
was until the release. The list wrote the picks and its cursor at once, a selection call for each
pick, which with hundreds of picks kept LibreOffice's main thread busy for about 0.1 s. On gtk3, a
quick drag from the press was lost meanwhile: GDK delivers one motion event per motion hint, and
LibreOffice asks for the next only once its main thread is free, so a pointer that passed the drag
threshold and stopped or came back within it made no gesture, and the release picked the pressed
row alone. The real-input check is `tests/ui/drag_checks.py`'s quick short drag of many picks.

While the button is held, the write now waits, as long as the tree shows exactly the picks: the
release's write, the drag's end or any other write shows the cursor. The real list runs over the
simulated peer of `list_peer`, whose `press` models the engine's wait for the release.
"""

from typing import Any

import pytest

from tests.unit.list_peer import (
    DOWN,
    MOD1,
    SHIFT,
    A,
    Book,
    bind_drag,
    changed,
    click,
    cursor,
    drag_gesture,
    key,
    native_press,
    picks,
    press,
    release,
    sheet_list,
)

NAMES = ["Alfa", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel"]
WRITES = {"select", "addSelection", "clearSelection"}


def row(name: str) -> int:
    return NAMES.index(name)


def every_sheet_picked() -> tuple[Any, list[list[str]]]:
    owner = sheet_list(Book(list(NAMES)))
    dragged = bind_drag(owner)
    click(owner, row("Alfa"))
    key(owner, A, MOD1)
    assert picks(owner) == NAMES == owner.tree.shown()
    assert owner.tree.cursor.label == "Alfa"
    return owner, dragged


def held_on_echo(owner: Any) -> list[str]:
    """Echo pressed, the button held, and the posted work run; the native selection calls made."""
    start = len(owner.faults.calls)
    press(owner, row("Echo"))
    owner.run_queue()
    return [call for call in owner.faults.calls[start:] if call in WRITES]


def test_a_press_on_a_pick_writes_nothing_until_its_release() -> None:
    owner, _ = every_sheet_picked()
    assert held_on_echo(owner) == []
    assert picks(owner) == NAMES == owner.tree.shown() and cursor(owner) == "Echo"
    assert owner.tree.cursor.label == "Alfa", "the tree's cursor moves at the release"
    assert owner._range_start == row("Alfa"), "a range would start where the tree's cursor is"
    release(owner, row("Echo"))
    owner.run_queue()
    assert picks(owner) == ["Echo"] == owner.tree.shown()
    assert owner.tree.cursor.label == "Echo" and owner.notices == []
    assert owner._range_start == row("Echo"), "the release's write moved the tree's cursor"


def test_a_drag_from_a_pick_carries_every_pick_and_its_end_shows_the_cursor() -> None:
    """Dropped in place: on gtk3 the drag takes the release, so the drag's end writes."""
    owner, dragged = every_sheet_picked()
    held_on_echo(owner)
    owner.start_drag(drag_gesture(owner))
    assert dragged == [NAMES]
    owner.post(owner.end_drag, "ending a drag")
    owner.run_queue()
    assert picks(owner) == NAMES == owner.tree.shown() and cursor(owner) == "Echo"
    assert owner.tree.cursor.label == "Echo" and owner.notices == []
    assert owner._range_start == row("Echo"), "the drag's end moved the tree's cursor"
    key(owner, DOWN)
    assert picks(owner) == ["Foxtrot"] == owner.tree.shown()


def test_a_key_during_the_hold_writes_at_once() -> None:
    """Down while Echo is held picks Foxtrot alone, and its write shows it before the release."""
    owner, _ = every_sheet_picked()
    held_on_echo(owner)
    key(owner, DOWN)
    assert picks(owner) == ["Foxtrot"] == owner.tree.shown()
    assert owner.tree.cursor.label == "Foxtrot"


def test_a_refresh_during_the_hold_writes_at_once() -> None:
    """Another window moves a sheet while Echo is held: the refresh shows the moved rows, the
    picks and the cursor. The release then has no effect, as after any refresh during a press
    (#28)."""
    owner, _ = every_sheet_picked()
    held_on_echo(owner)
    owner.book.move("Hotel", 0)
    changed(owner)
    owner.retry()
    assert owner.tree.shown() == owner.book.names() and sorted(picks(owner)) == sorted(NAMES)
    assert owner.tree.cursor.label == "Echo"
    release(owner, owner.book.names().index("Echo"))
    owner.run_queue()
    assert owner.tree.shown() == owner.book.names() and sorted(picks(owner)) == sorted(NAMES)
    assert owner.tree.cursor.label == "Echo" and owner.notices == []


@pytest.mark.parametrize("ended", ["before-the-write", "after-the-write", "inside-the-listener"])
def test_a_drag_before_its_press_listener_leaves_no_write_waiting(ended: str) -> None:
    """Delta clicked and Bravo Ctrl+clicked: both picked, both cursors on Bravo. A press on Delta,
    dragged before its listener runs, as while LibreOffice is busy: the gesture takes the press,
    and the drag carries both picks. The listener runs late, during the drag, and moves the list's
    cursor and anchor to Delta. Its write waited for a release that the drag took, and it waited
    again when the drop in place ended the drag, before or after that write, or inside the
    listener, whose native calls can run queued work: the tree's cursor stayed on Bravo. A
    Ctrl+Shift press on Foxtrot then ranged from Bravo in the tree and from Delta in the list, and
    the press was refused and dropped the picks. Since a drag has taken the press, its write is
    made at once, as on `main`."""
    owner = sheet_list(Book(list(NAMES)))
    dragged = bind_drag(owner)
    click(owner, row("Delta"))
    press(owner, row("Bravo"), modifiers=MOD1)
    owner.run_queue()
    release(owner, row("Bravo"))
    owner.run_queue()
    assert sorted(picks(owner)) == ["Bravo", "Delta"] == owner.tree.shown()
    assert cursor(owner) == "Bravo" == owner.tree.cursor.label
    native_press(owner, row("Delta"))
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Bravo", "Delta"]]
    if ended == "after-the-write":
        owner.run_queue()
    owner.post(
        owner.end_drag, "ending a drag"
    )  # The drop's; before the listener ran, unless after.
    if ended == "inside-the-listener":
        claim = owner.claim_window

        def end_inside() -> None:  # The listener's first native call runs the drag's end.
            owner.claim_window = claim
            work, where = owner.queue.pop(0)
            assert where == "ending a drag"
            work()

        owner.claim_window = end_inside
    owner.run_queue()
    assert not owner._write_waits, "a write waits for a release that the drag took"
    assert sorted(picks(owner)) == ["Bravo", "Delta"] == owner.tree.shown()
    assert cursor(owner) == "Delta" == owner.tree.cursor.label
    assert owner._range_start == row("Delta"), "a range would start from Bravo in the tree"
    press(owner, row("Foxtrot"), modifiers=MOD1 | SHIFT)
    owner.run_queue()
    assert sorted(picks(owner)) == ["Bravo", "Delta", "Echo", "Foxtrot"] == owner.tree.shown()
    release(owner, row("Foxtrot"))
    owner.run_queue()
    assert sorted(picks(owner)) == ["Bravo", "Delta", "Echo", "Foxtrot"] == owner.tree.shown()
    assert owner.notices == []

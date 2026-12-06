"""Drag gestures that come before their press's listener, behind other input (#304, #318, #335).

VCL recognizes a drag gesture within its handling of the pointer's motion (#264), so the gesture
can come before its press's queued listener (#269). The gesture then carries the list's record of
the picks, or the tree's selection when the intake can take it. The record held other picks than
the sheet the user pressed when a selection key or type-ahead had picked before the press and its
write showed that pick after it, when an earlier click's listener ran between the press and the
gesture, and when the press's listener failed before it decided the press: the drag carried those
picks, and a drop moved them. No drag starts then.

- A plain cursor key, a Ctrl key that moves the cursor and type-ahead's jump hold range presses
  until work posted once a write has shown the cursor has run (#313, #326), and a key's picks
  that the tree does not show yet hold toggles until that write (#288). While such a hold waits
  for its write, or for its posted end, no drag starts, as while presses are held (#295).
- A plain press handled while toggles are held picks its row alone rather than keep the other
  picks for a drag: the tree may not have shown them when it handled the press. One whose listener
  finds a change of the tree unaccounted keeps them, but its gesture starts no drag, as after a
  selection made through accessibility replaced the picks (#334).
- While a write of the picks is pending, the intake takes nothing, so the gesture would carry the
  record: none starts unless every change of the tree counted so far is accounted for (#294), as
  after the listener of this press when it ran first.
- A press whose listener failed, wherever the failure fell, is left undecided by the mouse
  listener's guard, so that neither the gesture nor the release acts on it (#318). Neither does
  the gesture of a press during which the list dropped every pick.
- A press that changes nothing in the tree, as in the gutter, leaves the picks shown, so an
  earlier input's write that lands after it shows that input's picks with no row the user pressed.
  A drag carries the picks only if the sheet the user pressed is one of them (#335): the sheet
  under the gesture's origin, the press's position, and, when a press whose listener has run and
  whose release's listener has not was made at that point, the sheet that listener decided. After
  the rows moved under a held press, the gesture may be that press's or a later one's at the same
  pixel, so both must be picks (#386's second review). A drag from any pick carries every pick; one
  from a pick that a Ctrl+press deselected, or from below the rows, carries nothing, except a
  Ctrl+press in a pick's gutter whose gesture comes before its listener (#391).

The real list runs over the simulated peer of `list_peer`, with `start_drag` bound and the
document's checks stubbed (`bind_drag`).
"""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from tests.unit.list_peer import (
    DOWN,
    END,
    HIT_X,
    HOME,
    LABEL_X,
    LEFT,
    MOD1,
    SHIFT,
    SPACE,
    UP,
    A,
    Book,
    NativeFailure,
    bind_drag,
    click,
    drag_gesture,
    key,
    listen,
    move_to_top,
    native_press,
    paint,
    picks,
    press,
    queued_click,
    release,
    resize,
    sheet_list,
    wheel,
)

NAMES = ["Alfa", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel"]


def row(name: str) -> int:
    return NAMES.index(name)


def clicked(name: str) -> tuple[Any, list[list[str]]]:
    owner = sheet_list(Book(list(NAMES)))
    dragged = bind_drag(owner)
    click(owner, row(name))
    assert picks(owner) == [name] == owner.tree.shown()
    return owner, dragged


def run_until(owner: Any, where: str) -> None:
    """Run the posted work up to and including the next item posted as `where`."""
    while owner.queue:
        work, posted = owner.queue.pop(0)
        work()
        if posted == where:
            return
    raise AssertionError(f"nothing posted as {where!r}")


def typed(owner: Any, char: str) -> None:
    """A character typed in the list: its key handler queues the type-ahead (`queue_input`),
    which runs when the queue next does."""
    code = A + ord(char) - ord("a")
    owner.key_handler.keyPressed(SimpleNamespace(KeyCode=code, Modifiers=0, KeyChar=char))


# A selection key's or type-ahead's pick (#304).


@pytest.mark.parametrize("written", [False, True], ids=["before-the-write", "after-the-write"])
@pytest.mark.parametrize(
    "keys,carried,after",
    [
        pytest.param([(DOWN, 0)], ["Charlie"], [["Delta"]], id="down"),
        pytest.param([(DOWN, SHIFT)], ["Bravo", "Charlie"], [["Delta"]], id="shift-down"),
        pytest.param([(DOWN, MOD1)], ["Bravo"], [["Delta"]], id="ctrl-down"),
        pytest.param(
            [(DOWN, MOD1 | SHIFT)], ["Bravo", "Charlie"], [["Delta"]], id="ctrl-shift-down"
        ),
        # The tree shows a toggle only at its write: the write that leaves it undone leaves the
        # record unknown, and no intake takes the tree (#307's `_unread`).
        pytest.param([(DOWN, MOD1), (SPACE, MOD1)], ["Bravo", "Charlie"], [], id="ctrl-space"),
        pytest.param([(A, MOD1)], NAMES, [["Delta"]], id="ctrl-a"),
    ],
)
def test_a_drag_across_a_selection_keys_write_drags_nothing(
    keys: list[tuple[int, int]], carried: list[str], after: list[list[str]], written: bool
) -> None:
    """Bravo picked; a selection key, after any keys shown before it, then a press on Delta's row
    and a drag before the press's listener, before or after the key's write. The gesture carried
    the key's picks, which the user did not press: before the write the intake takes nothing, and
    the write replaced the tree's Delta with them. Before the write no drag starts now. The write
    leaves the tree's Delta alone, since the press changed it after the key (#307), so after it
    the intake takes Delta and the drag carries the pressed sheet, or, after Ctrl+Space, nothing.
    The press's listener then decides the press."""
    owner, dragged = clicked("Bravo")
    *shown, (code, modifiers) = keys
    for earlier in shown:
        key(owner, *earlier)
    owner.tree_key(code, modifiers)
    native_press(owner, row("Delta"))
    if written:
        run_until(owner, "showing the selection")
    owner.start_drag(drag_gesture(owner))
    assert dragged == (after if written else []), f"dragged the key's picks, {carried}"
    owner.run_queue()
    assert "Delta" in picks(owner)


@pytest.mark.parametrize(
    "modifiers,shown",
    [pytest.param(0, ["Echo"], id="down"), pytest.param(SHIFT, ["Delta", "Echo"], id="shift-down")],
)
def test_a_drag_from_a_row_the_tree_showed_selected_across_a_keys_write_drags_nothing(
    modifiers: int, shown: list[str]
) -> None:
    """Bravo and Delta picked; Down or Shift+Down from Delta, then a press on Bravo's row, which
    the tree shows selected, so that it changes nothing until a drag or the release, and the
    key's write. That write is not left undone, since nothing changed after the key, and shows
    the key's picks over the selection the user pressed: a drag recognized before the press's
    listener carried them. It starts nothing while the hold waits for the write's posted end."""
    owner, dragged = clicked("Bravo")
    queued_click(owner, row("Delta"))
    owner.run_queue()
    owner.tree_key(DOWN, modifiers)
    native_press(owner, row("Bravo"))
    run_until(owner, "showing the selection")
    assert owner.tree.shown() == shown
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged the key's picks, which the user did not press"


@pytest.mark.parametrize("written", [False, True], ids=["before-the-write", "after-the-write"])
def test_a_drag_across_a_ctrl_keys_write_that_moves_nothing_drags_the_pressed_sheet_or_nothing(
    written: bool,
) -> None:
    """Alfa picked; Ctrl+Home, which leaves the cursor and the anchor on Alfa and holds nothing,
    then a press on Delta and a drag before the press's listener. Before the key's write, the
    record still holds Alfa, which the intake cannot replace while the write is pending, and the
    press's own change is not accounted for yet: no drag starts. The write leaves the tree's
    Delta alone (#307), and the drag after it carries Delta."""
    owner, dragged = clicked("Alfa")
    owner.tree_key(HOME, MOD1)
    assert owner._ranges_held is None and owner._toggles_held is None
    native_press(owner, row("Delta"))
    if written:
        run_until(owner, "showing the selection")
    owner.start_drag(drag_gesture(owner))
    assert dragged == ([["Delta"]] if written else []), "dragged Alfa, not Delta"


@pytest.mark.parametrize("jumped", [False, True], ids=["before-the-jump", "after-the-jump"])
def test_a_drag_across_a_type_aheads_jump_drags_the_pressed_sheet_or_nothing(
    jumped: bool,
) -> None:
    """Bravo picked; "c" typed, then a press on Delta's row and a drag before the press's
    listener. Type-ahead jumps to Charlie in queued work and shows it at once, over the tree's
    Delta: a gesture after it dragged Charlie. It now starts nothing. One before the jump takes
    the tree's selection, which is the pressed sheet."""
    owner, dragged = clicked("Bravo")
    typed(owner, "c")
    native_press(owner, row("Delta"))
    if jumped:
        run_until(owner, "type-ahead")
    owner.start_drag(drag_gesture(owner))
    assert dragged == ([] if jumped else [["Delta"]])


def test_a_press_before_keys_write_does_not_keep_their_picks_for_a_drag() -> None:
    """Echo picked; Home and Shift+Down pick Alfa and Bravo, and the user presses Bravo, which the
    tree, still showing Echo, selects alone, before the keys' write. The press's listener ran
    after that write, found Bravo picked and kept Alfa for a drag, so a drag recognized once all
    of it had run carried Alfa, which the tree did not show selected when the user pressed. While
    toggles are held, the press picks its row alone."""
    owner, dragged = clicked("Echo")
    owner.tree_key(HOME, 0)
    owner.tree_key(DOWN, SHIFT)
    native_press(owner, row("Bravo"))
    owner.run_queue()
    assert picks(owner) == ["Bravo"] == owner.tree.shown()
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Bravo"]], "dragged Alfa, which the tree did not show selected"


def test_a_press_on_a_picked_row_after_the_keys_write_keeps_the_picks_for_a_drag() -> None:
    """Control: once the keys' write and its hold have ended, a press on a picked row keeps the
    other picks, and the drag carries them all."""
    owner, dragged = clicked("Echo")
    key(owner, HOME)
    key(owner, DOWN, SHIFT)
    assert picks(owner) == ["Alfa", "Bravo"] == owner.tree.shown()
    native_press(owner, row("Bravo"))
    owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Alfa", "Bravo"]]


@pytest.mark.parametrize(
    "picked,keys,pressed",
    [
        pytest.param(["Hotel"], [(END, SHIFT)], "Delta", id="shift-end-on-the-last-row"),
        pytest.param(["Hotel"], [(DOWN, MOD1 | SHIFT)], "Delta", id="ctrl-shift-down-at-the-end"),
        pytest.param(
            ["Charlie", "Delta"], [(UP, SHIFT)], "Foxtrot", id="shift-up-inside-the-picks"
        ),
    ],
)
def test_a_drag_across_the_write_of_a_key_that_holds_nothing_drags_the_pressed_sheet(
    picked: list[str], keys: list[tuple[int, int]], pressed: str
) -> None:
    """A key that leaves the picks as the tree shows them and holds no range presses, then a press
    on another row, the key's write and the gesture before the press's listener. The write showed
    the earlier picks over the press, and the drag carried them, on `main` and on #330 before
    #324. The press changed the tree after the key, so the write is left undone (#307), and the
    drag carries the pressed sheet (#330's review)."""
    owner, dragged = clicked(picked[0])
    for name in picked[1:]:
        queued_click(owner, row(name))
        owner.run_queue()
    for code, modifiers in keys:
        owner.tree_key(code, modifiers)
    assert picks(owner) == picked and owner._toggles_held is None and owner._ranges_held is None
    native_press(owner, row(pressed))
    run_until(owner, "showing the selection")
    owner.start_drag(drag_gesture(owner))
    assert dragged == [[pressed]], "dragged the earlier picks"


# An earlier click's listener between the press and the gesture (#304).


@pytest.mark.parametrize(
    "picked,earlier,modifiers,pressed",
    [
        pytest.param("Delta", "Charlie", 0, "Bravo", id="a-click-on-another-row"),
        pytest.param("Delta", "Charlie", MOD1, "Bravo", id="a-ctrl-click"),
    ],
)
def test_a_drag_across_an_earlier_clicks_write_drags_the_pressed_sheet(
    picked: str, earlier: str, modifiers: int, pressed: str
) -> None:
    """A click whose listeners ran before the user pressed another row, then that click's write and
    the gesture before the press's listener. The write showed the click's picks over the press,
    and the drag carried them, on `main` and on #330 before #324. The press changed the tree after
    the click's listeners read the count, so the write is left undone (#307), and the drag
    carries the pressed sheet (#330's review)."""
    owner, dragged = clicked(picked)
    queued_click(owner, row(earlier), modifiers)
    run_until(owner, "a mouse release")
    native_press(owner, row(pressed))
    run_until(owner, "showing the selection")
    owner.start_drag(drag_gesture(owner))
    assert dragged == [[pressed]], "dragged the earlier click's picks"


def test_a_drag_across_the_write_of_a_click_on_the_pick_drags_nothing() -> None:
    """As above, but the click was on Hotel, the pick: the tree's own release selected Hotel anew,
    so the write finds changes that the click's listeners saw and did not claim. It is left
    undone, and the record, which the tree does not show, is unknown: the drag's check drops the
    picks, with the notice, and the user drags again."""
    owner, dragged = clicked("Hotel")
    queued_click(owner, row("Hotel"), 0)
    run_until(owner, "a mouse release")
    native_press(owner, row("Golf"))
    run_until(owner, "showing the selection")
    owner.start_drag(drag_gesture(owner))
    assert dragged == []
    owner.run_queue()
    assert len(owner.notices) == 1 and picks(owner) == ["Golf"] == owner.tree.shown()


@pytest.mark.parametrize(
    "listeners", ["a mouse press", "a mouse release"], ids=["its-press", "its-release"]
)
def test_a_drag_behind_an_earlier_clicks_listener_drags_nothing(listeners: str) -> None:
    """Bravo picked. The user clicks Alfa, then presses Delta and drags, all before the
    listeners run; Alfa's press listener, or that and its release's, runs before the gesture.
    It recorded Alfa and queued the write, so the intake took nothing, and the drag carried Alfa.
    The record cannot hold Delta's press while its change is unaccounted for: no drag starts."""
    owner, dragged = clicked("Bravo")
    queued_click(owner, row("Alfa"), 0)
    native_press(owner, row("Delta"))
    run_until(owner, listeners)
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged Alfa, not Delta"


# A failed press listener (#318).


@pytest.mark.parametrize("written", [False, True], ids=["before-the-write", "after-the-write"])
def test_a_drag_after_a_failed_press_listener_drags_nothing(written: bool) -> None:
    """Bravo picked; a press on Delta's row, whose listener fails at its first native call, its
    read of where the rows show. The listener's guard queues the write of the picks. A drag before
    that write carried Bravo, the record, and one after it Bravo too, which the write had put back
    over the tree's Delta. The listener had decided nothing, so no drag starts; the release does
    nothing either, in the tree too, and Bravo stays picked, as the tree shows it."""
    owner, dragged = clicked("Bravo")
    native_press(owner, row("Delta"))
    owner.faults.fail("getNodeRect")
    run_until(owner, "a mouse press")
    assert owner.failures == ["a mouse press"]
    if written:
        run_until(owner, "showing the selection")
        assert owner.tree.shown() == ["Bravo"]
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged Bravo, not Delta"
    owner.run_queue()
    release(owner, row("Delta"))
    owner.run_queue()
    assert picks(owner) == ["Bravo"] == owner.tree.shown()


def test_a_drag_after_a_press_listener_that_failed_after_deciding_drags_nothing() -> None:
    """Bravo and Delta picked and Hotel selected through accessibility; a Ctrl+press on Delta,
    which the tree deselects, and whose listener refuses it over Hotel's change. The refusal's
    post of the notice fails before the picks are dropped, so the listener had decided the press
    and kept Bravo and Delta, which the guard's write shows over the tree. Once that work and
    the toggle hold had ended, a drag carried them, Delta included, which the user had just
    deselected. The guard leaves the failed press undecided wherever the failure fell, and no
    drag starts (#330's review)."""
    owner, dragged = clicked("Bravo")
    queued_click(owner, row("Delta"))
    owner.run_queue()
    owner.tree.assistive_select("Hotel")
    post = owner.post

    def failing(work: Any, where: str) -> None:
        if where == "telling that the selection was cleared":
            raise NativeFailure("the notice's post")
        post(work, where)

    owner.post = failing
    owner.tree.press(owner.tree.line(row("Delta")), MOD1)
    event = SimpleNamespace(
        Buttons=LEFT, X=LABEL_X, Y=owner.tree.line(row("Delta")), Modifiers=MOD1, ClickCount=1
    )
    listen(owner, owner.mouse_pressed, event)
    owner.post = post
    assert owner.failures == ["a mouse press"]
    assert picks(owner) == ["Bravo", "Delta"], "the failure came before the picks were dropped"
    owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged Delta, which the user had deselected"


def test_a_drag_from_a_press_during_which_every_pick_was_dropped_drags_nothing() -> None:
    """Bravo picked; a press on Delta, whose listener picks it, and then another window inserts a
    sheet, so the refresh cannot prove the sheets and drops every pick while the press is held,
    which voids it. Down, typed while the button is held, picks a row again, and once its write
    and holds have ended the gesture comes: it carried the key's pick, which the tree did not show
    when the user pressed. No drag starts for a voided press."""
    owner, dragged = clicked("Bravo")
    native_press(owner, row("Delta"))
    run_until(owner, "a mouse press")
    assert picks(owner) == ["Delta"]
    owner.book.insert("India", 0)
    owner.post(owner.refresh, "refreshing the sheet list")
    owner.run_queue()
    assert picks(owner) == [] and owner._press is not None and owner._press.voided
    owner.tree_key(DOWN, 0)
    owner.run_queue()
    assert picks(owner) and owner._ranges_held is None and owner._toggles_held is None
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged the key's pick"


def test_a_click_after_a_failed_press_listener_acts() -> None:
    """Control: after the failed press's release, the next click picks its row, and a drag from
    it carries it."""
    owner, dragged = clicked("Bravo")
    native_press(owner, row("Delta"))
    owner.faults.fail("getNodeRect")
    owner.run_queue()
    release(owner, row("Delta"))
    owner.run_queue()
    click(owner, row("Echo"))
    assert picks(owner) == ["Echo"]
    native_press(owner, row("Echo"))
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Echo"]]


@pytest.mark.parametrize("announced", [True, False], ids=["announced", "not announced"])
@pytest.mark.parametrize("modifiers", [0, MOD1], ids=["plain", "ctrl"])
@pytest.mark.parametrize("released", [False, True], ids=["held", "released"])
def test_a_failed_press_listener_on_a_replaced_sheet_picks_no_replacement(
    announced: bool, modifiers: int, released: bool
) -> None:
    """Another window replaces Hotel under its name, and a press on its row selects it in the tree,
    which still shows the old row, before its listener fails (#319). The guard's write finds the
    structure changed and refreshes, and the intake took the replacement, which Move to Top then
    moved. The press's announced cursor move makes that refresh clear the tree; without one, the
    undecided press (#318) makes it mark the record unknown."""
    owner = sheet_list(Book(list(NAMES)))
    if not announced:
        owner.tree.cursor_listener = None
    owner.book.replace("Hotel")
    owner.faults.fail("getNodeRect")
    press(owner, row("Hotel"), modifiers=modifiers)
    assert owner.failures == ["a mouse press"] and owner.tree.shown() == ["Hotel"]
    owner.run_queue()
    if released:
        release(owner, row("Hotel"))
        owner.run_queue()
        owner._take_tree_selection(defer=True, tick=True)
        owner.run_queue()
    assert move_to_top(owner) is None
    owner.retry()
    assert move_to_top(owner) is None and owner.book.moved == []


# A press on a pick after a selection made through accessibility replaced the picks (#334).


def assistive_hotel_then_press(owner: Any, pressed: str) -> None:
    """Hotel selected alone through accessibility, which no intake has taken yet, then a press on
    `pressed`, which the tree, showing Hotel, selects alone; its listener is queued."""
    owner.tree.assistive_only("Hotel")
    native_press(owner, row(pressed))
    assert owner.tree.shown() == [pressed]


@pytest.mark.parametrize(
    "ran,after",
    [
        pytest.param(None, [["Alfa"]], id="before-the-listener"),
        pytest.param("a mouse press", [], id="after-the-listener"),
        pytest.param("showing the selection", [], id="after-the-write"),
    ],
)
def test_a_drag_from_a_pick_the_tree_stopped_showing_selected_carries_no_other_pick(
    ran: str | None, after: list[list[str]]
) -> None:
    """Alfa and Bravo picked; Hotel selected alone through accessibility; a press on Alfa and a
    drag. The press's listener found Alfa picked and kept Bravo for a drag, and its write showed
    both: the drag after it carried Bravo, which the tree did not show selected when the user
    pressed. The listener found the changes of the tree unaccounted, so the press's gesture now
    starts no drag. Before the listener, the intake takes the tree's Alfa, and between the
    listener and its write no drag starts, as on `main`."""
    owner, dragged = clicked("Alfa")
    queued_click(owner, row("Bravo"))
    owner.run_queue()
    assert picks(owner) == ["Alfa", "Bravo"] == owner.tree.shown()
    assistive_hotel_then_press(owner, "Alfa")
    if ran is not None:
        run_until(owner, ran)
    owner.start_drag(drag_gesture(owner))
    assert dragged == after, "dragged Bravo, which the tree did not show selected"


def test_a_click_on_a_pick_the_tree_stopped_showing_selected_picks_it() -> None:
    """Control: the same press released in its row picks Alfa alone, as on `main`."""
    owner, _ = clicked("Alfa")
    queued_click(owner, row("Bravo"))
    owner.run_queue()
    assistive_hotel_then_press(owner, "Alfa")
    owner.run_queue()
    release(owner, row("Alfa"))
    owner.run_queue()
    assert picks(owner) == ["Alfa"] == owner.tree.shown()


def test_a_drag_from_the_only_pick_after_an_assistive_selection_drags_it() -> None:
    """Control: with Alfa the only pick, the press keeps no other pick, and the drag after its
    write carries Alfa, which the tree selected at the press."""
    owner, dragged = clicked("Alfa")
    assistive_hotel_then_press(owner, "Alfa")
    owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Alfa"]]


def gesture_inside_the_listener(owner: Any, seam: str) -> None:
    """Make the drag gesture run once inside the press listener's UNO calls, at `seam`: its claim
    of the window, or the read of the first pick's retained handle while the selection chooses the
    pressed row (`Selection.choose`), as `_Mouse._handle` allows."""
    if seam == "claim":
        claim = owner.claim_window

        def claim_then_gesture() -> None:
            claim()
            owner.start_drag(drag_gesture(owner))

        owner.claim_window = claim_then_gesture
        return
    token = owner._selection.picked[0].token
    name = token.getName
    fired: list[bool] = []

    def gesture_then_name() -> str:
        if owner._pointer_depth and not fired:
            fired.append(True)
            owner.start_drag(drag_gesture(owner))
        return name()

    token.getName = gesture_then_name


@pytest.mark.parametrize("seam", ["claim", "choose"])
def test_a_drag_inside_the_press_listener_carries_no_other_pick(seam: str) -> None:
    """Alfa and Bravo picked; Hotel selected alone through accessibility; a press on Alfa, which
    the tree selects alone, and its gesture inside the press's listener, before the listener
    marks the press. The intake takes nothing inside a mouse listener, so the drag carried the
    record, Alfa and Bravo. The change of the tree is unaccounted there: no drag starts."""
    owner, dragged = clicked("Alfa")
    queued_click(owner, row("Bravo"))
    owner.run_queue()
    owner.tree.assistive_only("Hotel")
    native_press(owner, row("Alfa"))
    gesture_inside_the_listener(owner, seam)
    owner.run_queue()
    assert dragged == [], "dragged Bravo, which the tree did not show selected"


@pytest.mark.parametrize("seam", ["claim", "choose"])
def test_a_drag_inside_the_press_listener_on_shown_picks_carries_them(seam: str) -> None:
    """Control: Alfa and Bravo picked and shown, a press on Alfa, which changes nothing in the
    tree, and its gesture inside the listener: nothing is unaccounted, and the drag carries both,
    as one after the listener does."""
    owner, dragged = clicked("Alfa")
    queued_click(owner, row("Bravo"))
    owner.run_queue()
    native_press(owner, row("Alfa"))
    gesture_inside_the_listener(owner, seam)
    owner.run_queue()
    assert dragged == [["Alfa", "Bravo"]]


@pytest.mark.parametrize(
    "ran,after",
    [
        pytest.param(None, [["Alfa"]], id="before-the-listener"),
        pytest.param("a mouse press", [], id="after-the-listener"),
        pytest.param("showing the selection", [], id="after-the-write"),
    ],
)
def test_a_press_that_kept_unshown_picks_leaves_no_write_waiting(
    ran: str | None, after: list[list[str]]
) -> None:
    """Alfa and Bravo picked; Hotel selected alone through accessibility; a press on Alfa and its
    gesture, as above. A held plain press on a pick leaves its write for its release or its drag's
    end (#359), but only while every change of the tree is accounted for, and this press's
    listener finds Hotel's unaccounted: its write is made at once. A gesture before the listener
    starts a drag of Alfa, which the intake takes, and the listener then runs during the drag
    (`in_drag`). One after the listener starts none and consumes the press, and its release
    writes. Either way no write waits, the tree shows the picks, and a click picks its row alone.
    """
    owner, dragged = clicked("Alfa")
    queued_click(owner, row("Bravo"))
    owner.run_queue()
    assistive_hotel_then_press(owner, "Alfa")
    if ran is not None:
        run_until(owner, ran)
        assert not owner._write_waits
    owner.start_drag(drag_gesture(owner))
    assert dragged == after
    if after:
        owner.post(owner.end_drag, "ending a drag")  # The drop's, which takes the release.
        owner.run_queue()
        assert owner._press is not None and owner._press.in_drag
    else:
        owner.run_queue()
        assert owner._press is None
        release(owner, row("Alfa"))
        owner.run_queue()
    assert not owner._write_waits
    assert picks(owner) == (after[0] if after else ["Alfa", "Bravo"]) == owner.tree.shown()
    assert owner.tree.cursor.label == "Alfa" and owner._range_start == row("Alfa")
    click(owner, row("Charlie"))
    assert picks(owner) == ["Charlie"] == owner.tree.shown() and owner.notices == []


def test_a_refused_drag_from_a_press_whose_write_waits_writes_at_its_release() -> None:
    """Alfa and Bravo picked and shown, the tree's cursor on Bravo; a press on Alfa, held, whose
    write waits for its release or its drag's end (#359). Its gesture is refused, as for a
    read-only document, and consumes the press: no drag ends, and the release, which the refused
    gesture leaves to the tree, makes the write, which moves the tree's cursor to Alfa."""
    owner, dragged = clicked("Alfa")
    queued_click(owner, row("Bravo"))
    owner.run_queue()
    native_press(owner, row("Alfa"))
    owner.run_queue()
    assert owner._write_waits and owner.tree.cursor.label == "Bravo"
    owner.book.isReadonly = lambda: True
    owner.start_drag(drag_gesture(owner))
    owner.run_queue()
    assert dragged == [] and owner._press is None and owner._write_waits
    release(owner, row("Alfa"))
    owner.run_queue()
    assert not owner._write_waits
    assert picks(owner) == ["Alfa", "Bravo"] == owner.tree.shown()
    assert owner.tree.cursor.label == "Alfa" and owner._range_start == row("Alfa")
    assert owner.notices == []


# A drag carries the picks only if the sheet under its press is one of them (#335).


def test_a_drag_from_a_row_a_write_had_shown_selected_drags_no_earlier_clicks_pick() -> None:
    """Alfa picked; "a" typed and a click on Bravo, all before their work runs. Type-ahead's write
    shows Alfa over the tree's Bravo, and Bravo's press listener runs. The user presses Alfa, which
    the tree shows selected, so the press changes nothing; then Bravo's release listener and its
    write, which shows Bravo, and the gesture before Alfa's press listener. It dragged Bravo, a
    sheet the user did not press. Alfa, under the press, is not picked: no drag starts, and the
    press's listener and release then pick Alfa."""
    owner, dragged = clicked("Alfa")
    typed(owner, "a")
    queued_click(owner, row("Bravo"), 0)
    run_until(owner, "type-ahead")
    run_until(owner, "a mouse press")
    native_press(owner, row("Alfa"))
    assert owner.tree.shown() == ["Alfa"]
    run_until(owner, "a mouse release")
    run_until(owner, "showing the selection")
    assert owner.tree.shown() == ["Bravo"]
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged Bravo, which the user did not press"
    owner.run_queue()
    release(owner, row("Alfa"))
    owner.run_queue()
    assert picks(owner) == ["Alfa"] == owner.tree.shown()


@pytest.mark.parametrize("ran", ["a mouse press", "a mouse release"])
def test_a_drag_across_a_refresh_that_writes_an_earlier_clicks_pick_drags_nothing(ran: str) -> None:
    """Bravo picked; a click on Alfa and a press on Delta, all before their listeners. Alfa's press
    listener, or that and its release's, runs, then a refresh that keeps the rows writes the
    picks, Alfa, over the tree's Delta, and the gesture comes before Delta's press listener: it
    dragged Alfa (#323). Delta, under the press, is not picked: no drag starts."""
    owner, dragged = clicked("Bravo")
    queued_click(owner, row("Alfa"), 0)
    native_press(owner, row("Delta"))
    owner.book.sheet("Foxtrot").color = 1  # Another window recolours a sheet.
    run_until(owner, ran)
    owner.queue.insert(0, (owner.refresh, "refreshing the sheet list"))
    run_until(owner, "refreshing the sheet list")
    assert owner.tree.shown() == ["Alfa"]
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged Alfa, which the user did not press"


def bravo_and_delta() -> tuple[Any, list[list[str]]]:
    owner, dragged = clicked("Bravo")
    queued_click(owner, row("Delta"))
    owner.run_queue()
    assert picks(owner) == ["Bravo", "Delta"] == owner.tree.shown()
    return owner, dragged


@pytest.mark.parametrize(
    "listener,after",
    [
        pytest.param(False, [], id="before-the-listener"),
        pytest.param(True, [["Charlie"]], id="after-the-listener"),
    ],
)
def test_a_drag_from_the_gutter_drags_the_pressed_sheet_or_nothing(
    listener: bool, after: list[list[str]]
) -> None:
    """Bravo and Delta picked; a press in the gutter of Charlie's row, which the tree's hit test
    misses, so it changes nothing natively (#342). A gesture before the press's listener dragged
    Bravo and Delta from Charlie's row, which the user did not pick. Charlie is not picked then,
    so no drag starts; after the listener, which picks Charlie, the drag carries it."""
    owner, dragged = bravo_and_delta()
    native_press(owner, row("Charlie"), x=HIT_X - 10)
    assert owner.tree.shown() == ["Bravo", "Delta"]
    if listener:
        owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == after, "dragged Bravo and Delta from Charlie's row"


def test_a_drag_from_the_gutter_of_a_pick_drags_the_picks() -> None:
    """Control: the same press in the gutter of Delta's row, a pick, drags both picks."""
    owner, dragged = bravo_and_delta()
    native_press(owner, row("Delta"), x=HIT_X - 10)
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Bravo", "Delta"]]


@pytest.mark.parametrize(
    "listener,kept",
    [
        # As on `main`: the gesture's intake took the Ctrl press's change before its listener ran,
        # which then refuses the toggle, and the picks go with the notice.
        pytest.param(False, [], id="before-the-listener"),
        pytest.param(True, ["Delta"], id="after-it"),
    ],
)
def test_a_drag_from_a_pick_that_a_ctrl_press_deselected_drags_nothing(
    listener: bool, kept: list[str]
) -> None:
    """Bravo and Delta picked; a Ctrl+press on Bravo deselects it, natively and in the list. The
    drag carried Delta from Bravo's row, which the user had just deselected. It starts nothing."""
    owner, dragged = bravo_and_delta()
    native_press(owner, row("Bravo"), MOD1)
    if listener:
        owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged Delta from Bravo's row"
    owner.run_queue()
    release(owner, row("Bravo"))
    owner.run_queue()
    assert picks(owner) == kept == owner.tree.shown()
    assert len(owner.notices) == (0 if kept else 1)


@pytest.mark.parametrize(
    "listener,carried",
    [
        # A limit, as on `main`: the press changed nothing in the tree, and the list has not yet
        # toggled Bravo off, so Bravo is still a pick, and the drag carries it too.
        pytest.param(False, [["Bravo", "Delta"]], id="before-the-listener"),
        pytest.param(True, [], id="after-it"),
    ],
)
def test_a_ctrl_press_in_a_picks_gutter_drags_the_picks_only_before_its_listener(
    listener: bool, carried: list[list[str]]
) -> None:
    """Bravo and Delta picked; a Ctrl+press in the gutter of Bravo's row, which the tree's hit
    test misses: it changes nothing natively (#342), and its listener toggles Bravo off. After the
    listener, Bravo is no pick, and no drag starts, where `main` dragged Delta. Before it, the drag
    carries both picks, Bravo included, which the user meant to toggle off. The gesture's event
    has the modifiers of the motion, not of the press, so it cannot tell a Ctrl press (#391)."""
    owner, dragged = bravo_and_delta()
    native_press(owner, row("Bravo"), MOD1, x=HIT_X - 10)
    assert owner.tree.shown() == ["Bravo", "Delta"]
    if listener:
        owner.run_queue()
        assert picks(owner) == ["Delta"]
    owner.start_drag(drag_gesture(owner))
    assert dragged == carried


@pytest.mark.parametrize("listener", [False, True], ids=["before-the-listener", "after-it"])
def test_a_drag_from_below_the_rows_drags_nothing(listener: bool) -> None:
    """Bravo and Delta picked; a press below the last row. Once its listener had run, the drag
    carried both picks from empty space. No sheet is under the press: no drag starts."""
    owner, dragged = bravo_and_delta()
    native_press(owner, len(NAMES) + 1)
    if listener:
        owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == []


@pytest.mark.parametrize("pressed", ["Bravo", "Delta", "Foxtrot"], ids=["first", "middle", "last"])
@pytest.mark.parametrize("listener", [False, True], ids=["before-the-listener", "after-it"])
def test_a_drag_from_any_pick_carries_every_pick(pressed: str, listener: bool) -> None:
    """Control: Bravo, Delta and Foxtrot picked; a drag from each of them carries all three."""
    owner, dragged = bravo_and_delta()
    queued_click(owner, row("Foxtrot"))
    owner.run_queue()
    native_press(owner, row(pressed))
    if listener:
        owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Bravo", "Delta", "Foxtrot"]]


@pytest.mark.parametrize("listener", [False, True], ids=["before-the-listener", "after-it"])
def test_a_drag_in_a_scrolled_list_carries_the_sheet_under_the_press(listener: bool) -> None:
    """Control: twenty sheets of which five show, scrolled by the wheel to start at the eleventh;
    a press on the line that shows the thirteenth and a drag carry that sheet. The origin is in
    the tree's pixels, which map through the scrolled rows as the press's do."""
    names = [f"Sheet {number}" for number in range(1, 21)]
    owner = sheet_list(Book(names))
    dragged = bind_drag(owner)
    owner.tree.visible = 5
    click(owner, 0)
    wheel(owner, 10)
    owner.run_queue()  # The hold the paint of the scrolled rows began ends.
    native_press(owner, 12)
    if listener:
        owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Sheet 13"]]


def moved_under_a_held_press(
    change: str, also: bool, ended: bool = True
) -> tuple[Any, list[list[str]], str]:
    """Eight sheets of which four show. The user picks a sheet, with `also` the sheet that the rows'
    change below brings under the press too, and presses the pick's gutter, which changes nothing
    natively; its listener runs. While the button is held the rows move: the wheel scrolls them by
    one, the view grows by a row, as when the selection notice goes and a list scrolled to its end
    shows one more above, or another window moves the pressed sheet down and the refresh rebuilds
    the rows. The change holds presses until work posted after it has run, which runs once `ended`.
    Returns the list, the drags it started, and the next sheet, which the press's point now
    shows."""
    names = list(NAMES)
    owner = sheet_list(Book(names))
    owner.tree.visible = 4
    pressed, there = {"wheel": ("Charlie", "Delta"), "taller": ("Golf", "Foxtrot")}.get(
        change, ("Bravo", "Charlie")
    )
    if change == "taller":
        wheel(owner, len(names))  # Echo to Hotel.
        owner.run_queue()
    click(owner, row(pressed))
    if also:
        queued_click(owner, row(there))
        owner.run_queue()
    dragged = bind_drag(owner)
    native_press(owner, row(pressed), x=HIT_X - 10)
    owner.run_queue()
    if change == "wheel":
        wheel(owner, 1)  # Bravo to Echo: the press's line now shows Delta.
    elif change == "taller":
        resize(owner, 5)  # Delta to Hotel: the press's line now shows Foxtrot.
        paint(owner)
    else:
        owner.book.move("Bravo", row("Delta"))  # Alfa, Charlie, Delta, Bravo.
        owner.post(owner.refresh, "refreshing the sheet list")
        work, _ = owner.queue.pop(0)
        work()
    if ended:
        owner.run_queue()
    node = owner.tree.getClosestNodeForLocation(LABEL_X, owner.tree.origin[1])
    assert node is not None and node.label == there
    return owner, dragged, there


@pytest.mark.parametrize("ended", [True, False], ids=["hold-ended", "held"])
@pytest.mark.parametrize("also", [False, True], ids=["pressed-alone", "and-the-sheet-now-there"])
@pytest.mark.parametrize("change", ["wheel", "taller", "refresh"])
def test_a_drag_from_a_held_press_after_the_rows_moved_needs_the_sheet_now_there_picked(
    change: str, also: bool, ended: bool
) -> None:
    """The cost of #386's second review. The held press's own drag, once the change's hold has
    ended, carried the pressed sheet. But its gesture's origin is the press's point, which now
    shows the next sheet, and a later press there, after a release, gives the same gesture (the
    next test): the list cannot tell which sheet the user pressed. The drag starts only if both are
    picks, and then carries every pick, as a drag from either would. While the hold lasts, none
    starts."""
    owner, dragged, _ = moved_under_a_held_press(change, also, ended)
    owner.start_drag(drag_gesture(owner))
    assert dragged == ([picks(owner)] if also and ended else [])


def native_release(owner: Any, x: int) -> None:
    """The release of the held press as the tree handles it at once, its listener queued behind
    the work already posted, as VCL queues a window's mouse listeners
    (`VCLXWindowImpl::callBackAsync`)."""
    line = owner.tree.origin[1]
    owner.tree.release()
    event = SimpleNamespace(Buttons=LEFT, X=x, Y=line, Modifiers=0, ClickCount=1)
    owner.post(lambda: listen(owner, owner.mouse_released, event), "a mouse release")


@pytest.mark.parametrize("also", [False, True], ids=["pressed-alone", "and-the-sheet-now-there"])
@pytest.mark.parametrize("change", ["wheel", "taller", "refresh"])
def test_a_later_press_at_a_held_presss_point_never_drags_the_held_presss_sheet(
    change: str, also: bool
) -> None:
    """#386's second review. As above, and the user releases the held press and presses the gutter
    at the same pixel, the next sheet's, after the double-click time, so that VCL counts a new
    click. LibreOffice is busy: the release's listener and the new press's wait, and the gesture
    comes first. The held press's record, which its release's listener clears, still has that
    point, so an earlier build of this fix took its sheet for the pressed one, and the drag carried
    it, as `main` did. The drag starts only if the sheet the user pressed is a pick too."""
    owner, dragged, there = moved_under_a_held_press(change, also)
    point = owner.tree.origin
    native_release(owner, HIT_X - 10)
    native_press(owner, owner.book.names().index(there), x=HIT_X - 10)
    assert owner.tree.origin == point
    owner.start_drag(drag_gesture(owner))
    assert dragged == ([picks(owner)] if also else [])


def test_a_drag_from_the_point_of_a_ctrl_press_that_deselected_its_sheet_drags_nothing() -> None:
    """Bravo, Charlie and Delta picked; a Ctrl+press on Charlie deselects it, and its listener
    runs. With the button held, the wheel scrolls Delta under the press. The gesture's origin now
    shows Delta, a pick, but the user pressed Charlie, which a build that mapped the origin
    alone took for Delta: the drag carried Bravo and Delta. A later press there would have pressed
    Delta; the list cannot tell which, so no drag starts."""
    owner = sheet_list(Book(list(NAMES)))
    owner.tree.visible = 4
    click(owner, row("Bravo"))
    for name in ("Charlie", "Delta"):
        queued_click(owner, row(name))
        owner.run_queue()
    dragged = bind_drag(owner)
    native_press(owner, row("Charlie"), MOD1)
    owner.run_queue()
    assert picks(owner) == ["Bravo", "Delta"]
    wheel(owner, 1)
    owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    assert dragged == []


def test_a_drag_from_another_point_is_not_refused_for_a_press_whose_release_waits() -> None:
    """Bravo and Delta picked; a Ctrl+press on Bravo deselects it, its listener runs, and the user
    releases it while LibreOffice is busy, so the release's listener waits. A press on Delta,
    dragged before its listener: the gesture's origin is not the deselecting press's point, so the
    gesture is the later press's, and the drag carries Delta."""
    owner = sheet_list(Book(list(NAMES)))
    click(owner, row("Bravo"))
    queued_click(owner, row("Delta"))
    owner.run_queue()
    dragged = bind_drag(owner)
    native_press(owner, row("Bravo"), MOD1)
    owner.run_queue()
    native_release(owner, LABEL_X)
    native_press(owner, row("Delta"))
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Delta"]]


@pytest.mark.parametrize("raced", [True, False], ids=["before-the-write", "after-it"])
def test_a_quick_press_after_an_escaped_drag_drags_the_picks_the_release_shows(
    raced: bool,
) -> None:
    """Still as on `main`: Alfa and Bravo picked and dragged from Alfa, and Esc cancels the drag.
    Its release selects Alfa alone natively, and the release's write shows both picks again
    (#356). A quick press on Alfa, made before that write or after it, changes nothing natively,
    and the drag from it carries both, the picks the screen showed. The list cannot tell the
    press made before the write, after which the tree showed Alfa alone, from one made after it,
    nor would refusing either keep the drag of the picks that the user sees (#335)."""
    owner, dragged = clicked("Alfa")
    queued_click(owner, row("Bravo"))
    owner.run_queue()
    native_press(owner, row("Alfa"))
    owner.run_queue()
    owner.start_drag(drag_gesture(owner))
    owner.post(owner.end_drag, "ending a drag")  # Esc: the drag ends, and the release comes.
    owner.run_queue()
    owner.tree.release()
    assert owner.tree.shown() == ["Alfa"]
    event = SimpleNamespace(
        Buttons=LEFT, X=LABEL_X, Y=owner.tree.line(row("Alfa")), Modifiers=0, ClickCount=1
    )
    listen(owner, owner.mouse_released, event)
    if raced:
        native_press(owner, row("Alfa"))
        run_until(owner, "showing the selection")
    else:
        owner.run_queue()
        native_press(owner, row("Alfa"))
    assert owner.tree.shown() == ["Alfa", "Bravo"]
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Alfa", "Bravo"], ["Alfa", "Bravo"]]


# Controls and costs.


def press_then(owner: Any, steps: Callable[[Any], None]) -> None:
    native_press(owner, row("Delta"))
    steps(owner)
    owner.start_drag(drag_gesture(owner))


def no_steps(owner: Any) -> None:
    pass


def listener(owner: Any) -> None:
    run_until(owner, "a mouse press")


def listener_and_write(owner: Any) -> None:
    owner.run_queue()


@pytest.mark.parametrize(
    "steps",
    [
        pytest.param(no_steps, id="before-the-listener"),
        pytest.param(listener, id="after-the-listener"),
        pytest.param(listener_and_write, id="after-the-write"),
    ],
)
def test_a_drag_drags_the_pressed_sheet(steps: Callable[[Any], None]) -> None:
    """Control: Bravo picked; a press on Delta and a drag, before the press's listener, after it
    and after its write: the drag carries Delta."""
    owner, dragged = clicked("Bravo")
    press_then(owner, steps)
    assert dragged == [["Delta"]]


def test_a_drag_after_keys_that_were_shown_drags_the_pressed_sheet() -> None:
    """Control: keys and a type-ahead whose writes and holds have ended hold no later drag."""
    owner, dragged = clicked("Bravo")
    key(owner, DOWN)
    key(owner, DOWN, MOD1)
    typed(owner, "e")
    owner.run_queue()
    assert owner._ranges_held is None and owner._toggles_held is None
    press_then(owner, no_steps)
    assert dragged == [["Delta"]]


def test_a_drag_of_a_ctrl_click_carries_the_picks_it_added_to() -> None:
    """Control: a Ctrl+click on Delta and a drag after its listener carry Bravo and Delta."""
    owner, dragged = clicked("Bravo")
    queued_click(owner, row("Delta"))
    run_until(owner, "a mouse press")
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Bravo", "Delta"]]


def test_a_drag_after_a_key_typed_while_the_button_is_held_drags_nothing() -> None:
    """Bravo picked; a press on Delta, whose listener picks it, and Down typed while the button is
    held, which picks Echo. The gesture before the key's write carried Echo, which the tree did
    not show when the user pressed; the key's holds refuse it."""
    owner, dragged = clicked("Bravo")
    native_press(owner, row("Delta"))
    run_until(owner, "a mouse press")
    owner.tree_key(DOWN, 0)
    assert picks(owner) == ["Echo"]
    owner.start_drag(drag_gesture(owner))
    assert dragged == [], "dragged the key's pick"


def test_a_plain_press_on_a_picked_row_during_a_range_hold_keeps_the_picks() -> None:
    """Control: Bravo and Delta picked; Ctrl+Down, which moves the cursor and holds range presses
    but leaves the picks as the tree shows them, so toggles are not held; a press on Bravo, which
    the tree shows selected, before the key's write. Its listener keeps both picks for a drag,
    and the drag after the writes carries them."""
    owner, dragged = clicked("Bravo")
    queued_click(owner, row("Delta"))
    owner.run_queue()
    owner.tree_key(DOWN, MOD1)
    assert owner._ranges_held is not None and owner._toggles_held is None
    native_press(owner, row("Bravo"))
    owner.run_queue()
    assert picks(owner) == ["Bravo", "Delta"]
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Bravo", "Delta"]]


def test_a_drag_whose_listener_ran_before_a_plain_keys_write_is_refused() -> None:
    """A cost: the user presses Delta, Down is typed before the press's listener, which runs
    before the key's write and picks Delta. The record holds the press, but the key's range hold
    lasts until its write: no drag starts."""
    owner, dragged = clicked("Bravo")
    native_press(owner, row("Delta"))
    owner.tree_key(DOWN, 0)
    run_until(owner, "a mouse press")
    assert picks(owner) == ["Delta"]
    owner.start_drag(drag_gesture(owner))
    assert dragged == []


def test_a_drag_after_a_shift_clicks_listener_before_its_write_is_refused() -> None:
    """A cost: Bravo picked, a Shift+click on Delta, and a drag after its press listener and
    before its write. The listener does not account for the Shift press's change, since the
    tree's range may not be the list's, so no drag starts until the write. After it, one does."""
    owner, dragged = clicked("Bravo")
    queued_click(owner, row("Delta"), SHIFT)
    run_until(owner, "a mouse press")
    owner.start_drag(drag_gesture(owner))
    assert dragged == []
    run_until(owner, "showing the selection")
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Bravo", "Charlie", "Delta"]]

"""Where keys and ranges start: after Ctrl with a cursor key (#313), after another window renamed
the cursor's sheet before the list refreshed (#314), and after another window moved a sheet into a
range (#352).

The list consumes its selection keys, so the tree never handles them; it shows the list's cursor
when the list's write runs. That write leaves the tree no range anchor, and the tree makes one at
its cursor for the next Shift or Ctrl+Shift press (`SvImpLBox::SelAllDestrAnch`,
`ImpLBSelEng::CreateAnchor`, read in 26.8.2.2), as VCL's own Ctrl with a cursor key drops its
anchor (`SelectionEngine::CursorPosChanging`). The list's anchor stayed behind at such a key, so a
Ctrl+Shift+click added another range to the picks than the tree had shown: refused when the two
ranges differed in size, and acted on when they did not. A plain cursor key and type-ahead's jump
move the anchor with the cursor as well, so a range click that the tree handles before their
write, or whose listener runs after them, ranged in the list from another row than in the tree;
like a Ctrl key, they hold range presses until a write has shown the cursor (#326).

A key revalidated the picks, the cursor and the anchor against the sheets' names. When another
window had renamed the cursor's sheet and the list had not refreshed yet, the cursor went, and the
key moved from the first row, picking a sheet the user had never moved to. The rows change only
at a refresh, so the cursor and the anchor keep their rows until then; the renamed sheet itself is
never picked, since its ref no longer proves it (#28).

A sheet that another window moved into a range since the list's write can lie in the list's range
from its anchor and not in the tree's from its cursor, or the reverse. A Ctrl+Shift+click's listener
compared the tree's changes with the rows the list's range adds, and refused the press when they
differed; it now compares them with the rows the tree's range adds, and its write shows the list's
range. It does so only while the picks are the record that the list's last write showed with the
tree's cursor, and the list's anchor is a pick: after a press the engine skipped, a key, an intake,
or a listener that changed the picks since that write, also input or a write run inside the
listener's native calls, and from an anchor the picks lack, the tree may have ranged against other
picks or from another anchor than the list's, and the count compares with the rows the list adds, as
before. A refresh run inside a range press's listener, after the last sheet's deletion, left the
listener ranging from a row that no longer exists, which raised `IndexError`.

A refused range press that found no picks to drop left the list's anchor on its older row, while
its write showed the tree's cursor on the refused row, where the tree makes its next anchor: a
Shift+click, a Shift key or a Ctrl+Shift+click after it ranged in the list from the older row
(#392). The anchor now moves to the cursor, as when the refusal drops picks.

The real list runs over the simulated peer of `list_peer`, whose native range presses select from
the tree's anchor, made at its cursor when it has none, and whose `select` and `clearSelection`
leave the tree no anchor when it showed a selected row.
"""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from sheet_manager.selection import Ref, Selection
from tests.unit.list_peer import (
    DOWN,
    END,
    HOME,
    MOD1,
    PAGEDOWN,
    PAGEUP,
    SHIFT,
    SPACE,
    UP,
    A,
    Book,
    NativeFailure,
    bind_drag,
    changed,
    click,
    cursor,
    drag_gesture,
    key,
    move_to_top,
    native_press,
    paint,
    picks,
    press,
    queued_click,
    release,
    sheet_list,
)

NAMES = ["Alfa", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel"]
RENAMED = "India"  # Charlie's name after another window renamed it.


def row(name: str) -> int:
    return NAMES.index(name)


def clicked(name: str) -> Any:
    owner = sheet_list(Book(list(NAMES)))
    click(owner, row(name))
    assert picks(owner) == [name] and owner.tree.shown() == [name]
    return owner


def anchor(owner: Any) -> str | None:
    ref = owner._selection.anchor
    return ref.name if ref is not None else None


def refresh(owner: Any) -> None:
    """The document change's refresh, once the schedule's timer is due."""
    changed(owner)
    owner.retry()
    owner.run_queue()


# After Ctrl with a cursor key (#313).


@pytest.mark.parametrize(
    "start,keys,end,shown",
    [
        pytest.param("Alfa", [DOWN] * 4, "Golf", ["Alfa", "Echo", "Foxtrot", "Golf"], id="down"),
        # Both ranges add three rows. Before #313 the list added Bravo to Delta, which the
        # tree never showed.
        pytest.param(
            "Alfa", [DOWN] * 5, "Delta", ["Alfa", "Delta", "Echo", "Foxtrot"], id="same-size"
        ),
        pytest.param(
            "Hotel", [HOME, DOWN], "Delta", ["Bravo", "Charlie", "Delta", "Hotel"], id="home"
        ),
        pytest.param("Alfa", [END, UP, UP], "Echo", ["Alfa", "Echo", "Foxtrot"], id="end"),
        # Ctrl+Page Up and Ctrl+Page Down are Calc's sheet switch, which the list forwards.
    ],
)
def test_a_ctrl_shift_click_after_ctrl_keys_adds_the_range_the_tree_shows(
    start: str, keys: list[int], end: str, shown: list[str]
) -> None:
    """A click, Ctrl with cursor keys, each written before the next input, and a Ctrl+Shift+click:
    the tree adds the rows from its cursor, where the keys' write left it, to the clicked row.
    The list adds the same range, from the cursor, with no notice, and Move to Top moves what the
    tree showed."""
    owner = clicked(start)
    for code in keys:
        key(owner, code, MOD1)
    assert picks(owner) == [start] and anchor(owner) == cursor(owner)
    queued_click(owner, row(end), MOD1 | SHIFT)
    assert owner.tree.shown() == shown, "the tree's range"
    owner.run_queue()
    assert picks(owner) == shown and owner.tree.shown() == shown
    assert owner.notices == [] and cursor(owner) == end
    assert move_to_top(owner) == shown


def test_keys_and_a_shift_click_after_ctrl_keys_start_at_the_cursor() -> None:
    """Alfa clicked and Ctrl+Down four times to Echo. A Shift+Down then picks Echo and Foxtrot,
    as VCL's own handling of these keys would, and Ctrl+Shift+Down adds them to Alfa; a
    Shift+click on Golf picks Echo to Golf. Before #313, the list ranged from Alfa each time."""
    for code, modifiers, wanted in [
        (DOWN, SHIFT, ["Echo", "Foxtrot"]),
        (DOWN, MOD1 | SHIFT, ["Alfa", "Echo", "Foxtrot"]),
        (PAGEDOWN, SHIFT, ["Echo", "Foxtrot", "Golf", "Hotel"]),
        (None, SHIFT, ["Echo", "Foxtrot", "Golf"]),
    ]:
        owner = clicked("Alfa")
        for _ in range(4):
            key(owner, DOWN, MOD1)
        if code is None:
            queued_click(owner, row("Golf"), modifiers)
            owner.run_queue()
        else:
            key(owner, code, modifiers)
        assert picks(owner) == wanted and owner.tree.shown() == wanted
        assert anchor(owner) == "Echo"


def test_a_refused_ctrl_key_moves_the_anchor_with_the_cursor() -> None:
    """Alfa picked; Charlie selected through accessibility before any intake, so Ctrl+Down is
    refused: the picks go, with the notice, and the cursor moves to Bravo, the anchor with it. The
    refusal's write clears the tree with its cursor on Bravo, and a Ctrl+Shift+click on Delta then
    adds Bravo to Delta in the tree and in the list. With the anchor left on Alfa, the list's range
    added four rows to the tree's three, and the press was refused too."""
    owner = clicked("Alfa")
    owner.tree.assistive_select("Charlie")
    key(owner, DOWN, MOD1)
    assert picks(owner) == [] and owner.tree.shown() == [] and len(owner.notices) == 1
    assert cursor(owner) == anchor(owner) == "Bravo"
    queued_click(owner, row("Delta"), MOD1 | SHIFT)
    owner.run_queue()
    wanted = ["Bravo", "Charlie", "Delta"]
    assert picks(owner) == wanted and owner.tree.shown() == wanted
    assert len(owner.notices) == 1
    assert move_to_top(owner) == wanted


@pytest.mark.parametrize("modifiers", [MOD1 | SHIFT, SHIFT], ids=["ctrl-shift", "shift"])
def test_a_range_click_before_the_ctrl_keys_write_is_refused(modifiers: int) -> None:
    """Alfa and Charlie picked; Ctrl+Down twice and a Ctrl+Shift+click or Shift+click on Golf,
    which the tree handles before the keys' write, as when LibreOffice is busy. The tree ranges
    from its cursor on Charlie, where it still shows it, and the list's anchor is on Echo now, so
    the press picks nothing: the picks go, with the notice, and the write clears the tree's range.
    Without the hold, the listener ran after that write and added the range from Echo, which the
    tree never showed."""
    owner = clicked("Alfa")
    queued_click(owner, row("Charlie"))
    owner.run_queue()
    for _ in range(2):
        owner.tree_key(DOWN, MOD1)
    queued_click(owner, row("Golf"), modifiers)
    owner.run_queue()
    assert picks(owner) == [] and owner.tree.shown() == []
    assert len(owner.notices) == 1
    assert move_to_top(owner) is None
    # The refusal moved the cursor and the anchor to Golf, as a refused toggle does, and its
    # write showed them: a range from there acts.
    assert cursor(owner) == anchor(owner) == "Golf"
    queued_click(owner, row("Echo"), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == ["Echo", "Foxtrot", "Golf"] == owner.tree.shown()


def test_a_range_click_before_a_refused_range_clicks_write_is_refused() -> None:
    """Alfa clicked; Ctrl+Down, and a Ctrl+Shift+click on Charlie handled before the key's write,
    which is refused and moves the list's cursor and anchor to Charlie. Before the refusal's write
    shows that cursor, a Ctrl+Shift+click on Echo ranges natively from the tree's anchor, which is
    on Alfa, where the first range started: the key's write found that range in the tree and wrote
    nothing (#307). It is refused too: the list would have added Charlie to Echo (#313's
    fuzzing)."""
    owner = clicked("Alfa")
    owner.tree_key(DOWN, MOD1)
    queued_click(owner, row("Charlie"), MOD1 | SHIFT)
    while owner.queue:  # The key's write, then the refused click's listeners.
        work, where = owner.queue.pop(0)
        work()
        if where == "a mouse release":
            break
    assert picks(owner) == [] and cursor(owner) == anchor(owner) == "Charlie"
    assert any(where == "showing the selection" for _, where in owner.queue), "the write ran"
    assert owner.tree.anchor is owner.tree.node("Alfa")
    queued_click(owner, row("Echo"), MOD1 | SHIFT)
    owner.run_queue()
    assert "Charlie" not in picks(owner), "a range from the anchor the tree did not have"
    assert picks(owner) == [] and owner.tree.shown() == []
    assert move_to_top(owner) is None


def test_a_ctrl_click_behind_a_refused_range_click_does_not_toggle_against_its_range() -> None:
    """Nothing picked; Ctrl+Down, then a Ctrl+Shift+click on Alfa and a Ctrl+click on Bravo, all
    before the key's write. The tree adds Alfa from its own cursor and, in its add mode, leaves
    Bravo unselected. The range press is refused; the Ctrl+click's listener must not then pick
    Bravo against picks that lack the range the tree showed, as when the refusal held no toggles
    (#313's fuzzing): toggles are held, as at every refused toggle."""
    owner = sheet_list(Book(list(NAMES)))
    owner.tree_key(DOWN, MOD1)
    queued_click(owner, row("Alfa"), MOD1 | SHIFT)
    queued_click(owner, row("Bravo"))
    owner.run_queue()
    assert "Bravo" not in picks(owner), "the row the user had just deselected"
    assert picks(owner) == [] and owner.tree.shown() == []
    assert move_to_top(owner) is None


@pytest.mark.parametrize("modifiers", [MOD1 | SHIFT, SHIFT], ids=["ctrl-shift", "shift"])
def test_a_range_click_whose_listener_runs_after_ctrl_keys_is_refused(
    modifiers: int,
) -> None:
    """Alfa clicked; a Ctrl+Shift+click or Shift+click on Charlie, which the tree handles from its
    cursor on Alfa, and Ctrl+Down three times typed before the press's listener runs, as when
    LibreOffice is busy. The keys moved the list's anchor to Delta, so the listener would have
    ranged from Delta, a sheet the user never selected; it picks nothing, with the notice."""
    owner = clicked("Alfa")
    queued_click(owner, row("Charlie"), modifiers)
    assert owner.tree.shown() == ["Alfa", "Bravo", "Charlie"]
    for _ in range(3):
        owner.tree_key(DOWN, MOD1)
    owner.run_queue()
    assert "Delta" not in picks(owner), "the range from the anchor that later keys moved"
    assert picks(owner) == [] and owner.tree.shown() == []
    # The first Ctrl+Down is refused too, since the press's change waits: each refusal renews the
    # one notice.
    assert len(owner.notices) == 2
    assert move_to_top(owner) is None


def test_a_range_click_before_a_refused_ctrl_keys_write_is_refused() -> None:
    """Alfa picked and Hotel selected through accessibility, so Ctrl+Down is refused: the picks go,
    and the cursor and the anchor move to Bravo. A Shift+click on Echo before the refusal's write
    ranges natively from the tree's cursor, still on Alfa. It is refused too; without the hold the
    list picked Bravo to Echo, which the tree never showed (#325's review)."""
    owner = clicked("Alfa")
    owner.tree.assistive_select("Hotel")
    owner.tree_key(DOWN, MOD1)
    assert cursor(owner) == anchor(owner) == "Bravo"
    queued_click(owner, row("Echo"), SHIFT)
    owner.run_queue()
    assert "Bravo" not in picks(owner), "a range from the anchor the tree did not have"
    assert picks(owner) == [] and owner.tree.shown() == []
    assert move_to_top(owner) is None


def test_a_range_click_behind_a_ctrl_shift_click_the_count_refuses_is_refused() -> None:
    """Alfa clicked; a Ctrl+Shift+click on Charlie, Hotel selected through accessibility, and a
    Shift+click on Echo, all before the listeners. The count refuses the Ctrl+Shift press, which
    moves the cursor and the anchor to Charlie before its write shows them, while the Shift press
    ranged natively from the tree's anchor on Alfa. It is refused too; without the hold the list
    picked Charlie to Echo (#325's review)."""
    owner = clicked("Alfa")
    queued_click(owner, row("Charlie"), MOD1 | SHIFT)
    owner.tree.assistive_select("Hotel")
    queued_click(owner, row("Echo"), SHIFT)
    owner.run_queue()
    assert "Charlie" not in picks(owner), "a range from the anchor the tree did not have"
    assert picks(owner) == [] and owner.tree.shown() == []
    assert move_to_top(owner) is None


def test_a_write_without_a_cursor_ends_the_range_hold() -> None:
    """Bravo clicked; Ctrl+Down, and a sheet inserted before the key's write. The refresh that write
    asks for cannot prove the sheets, so it drops the picks and the cursor, and its write shows no
    cursor: that write ends the hold. VCL's next paint puts the tree's cursor on the first row,
    which the list follows, and a later Shift+click ranges from there. Without it the hold stayed,
    and the next range click was refused, however late (#325's review)."""
    owner = clicked("Bravo")
    owner.tree_key(DOWN, MOD1)
    owner.book.insert("India", 3)
    owner.run_queue()
    assert cursor(owner) is None and owner._ranges_held is None
    paint(owner)
    assert cursor(owner) == "Alfa"
    queued_click(owner, row("Charlie"), SHIFT)
    owner.run_queue()
    assert picks(owner) == ["Alfa", "Bravo", "Charlie"] == owner.tree.shown()


@pytest.mark.parametrize(
    "start,code,end",
    [
        pytest.param("Alfa", HOME, "Charlie", id="ctrl-home-on-the-first-row"),
        pytest.param("Alfa", UP, "Charlie", id="ctrl-up-on-the-first-row"),
        pytest.param("Hotel", END, "Foxtrot", id="ctrl-end-on-the-last-row"),
        pytest.param("Hotel", DOWN, "Foxtrot", id="ctrl-down-on-the-last-row"),
    ],
)
def test_a_ctrl_key_that_moves_nothing_holds_no_range_press(
    start: str, code: int, end: str
) -> None:
    """A Ctrl key that leaves the cursor and the anchor on their row, then a Shift+click before
    the key's write: the tree and the list range from the same row, so the click acts. With the
    hold it was refused (#325's review)."""
    owner = clicked(start)
    owner.tree_key(code, MOD1)
    queued_click(owner, row(end), SHIFT)
    owner.run_queue()
    first, last = sorted((row(start), row(end)))
    assert picks(owner) == NAMES[first : last + 1] == owner.tree.shown()
    assert owner.notices == []


def test_a_refused_ctrl_key_holds_range_presses_also_when_nothing_moves() -> None:
    """Not so when the key is refused: Alfa picked, a Ctrl+click on Delta whose listener waits,
    and Ctrl+Home, refused over that change, with the cursor and the anchor left on Alfa. The
    untaken change is a press's, which moved the tree's cursor to Delta, so the tree's next range
    starts there and the list's may not: a Ctrl+Shift+click on Charlie before the refusal's write
    is refused too. Skipping the hold here let the list range from another row than the tree did
    in the review's fuzzing (#325)."""
    owner = clicked("Alfa")
    queued_click(owner, row("Delta"))
    owner.tree_key(HOME, MOD1)
    assert cursor(owner) == anchor(owner) == "Alfa" and owner._ranges_held is not None
    assert owner.tree.cursor is owner.tree.node("Delta")
    queued_click(owner, row("Charlie"), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == [] and owner.tree.shown() == []
    assert move_to_top(owner) is None


# After plain cursor keys and type-ahead (#326).


def typed(owner: Any, char: str) -> None:
    """A character typed in the list: its key handler queues the type-ahead (`queue_input`),
    which runs when the queue next does."""
    code = A + ord(char) - ord("a")
    owner.key_handler.keyPressed(SimpleNamespace(KeyCode=code, Modifiers=0, KeyChar=char))


@pytest.mark.parametrize("modifiers", [MOD1 | SHIFT, SHIFT], ids=["ctrl-shift", "shift"])
def test_a_range_click_before_plain_keys_write_is_refused(modifiers: int) -> None:
    """Alfa clicked; Down three times, and a Ctrl+Shift+click or Shift+click on Golf that the tree
    handles before the keys' write. The tree ranges from its cursor, still on Alfa, while the keys
    moved the list's anchor to Delta, and the listener picked Delta to Golf. That is what the input
    asked for, since the keys came first, but the hold cannot tell that order from the next test's,
    so the press is refused as after Ctrl keys: the picks go, with the notice."""
    owner = clicked("Alfa")
    for _ in range(3):
        owner.tree_key(DOWN, 0)
    queued_click(owner, row("Golf"), modifiers)
    owner.run_queue()
    assert picks(owner) == [] and owner.tree.shown() == []
    assert len(owner.notices) == 1
    assert move_to_top(owner) is None
    # The refusal's write showed the cursor on Golf: a range from there acts.
    assert cursor(owner) == anchor(owner) == "Golf" and owner._ranges_held is None
    queued_click(owner, row("Echo"), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == ["Echo", "Foxtrot", "Golf"] == owner.tree.shown()


@pytest.mark.parametrize("modifiers", [MOD1 | SHIFT, SHIFT], ids=["ctrl-shift", "shift"])
def test_a_range_click_whose_listener_runs_after_a_plain_key_is_refused(
    modifiers: int,
) -> None:
    """Alfa clicked; a Ctrl+Shift+click or Shift+click on Charlie, and Down typed before the press's
    listener runs. Down moved the anchor to Bravo, and the listener picked Bravo and Charlie: not
    the range the tree showed, and not the input's either, since the click came first. Bravo is a
    sheet the user never selected. The press picks nothing, with the notice."""
    owner = clicked("Alfa")
    queued_click(owner, row("Charlie"), modifiers)
    assert owner.tree.shown() == ["Alfa", "Bravo", "Charlie"]
    owner.tree_key(DOWN, 0)
    owner.run_queue()
    assert "Bravo" not in picks(owner), "a range from the anchor the key moved"
    assert picks(owner) == [] and owner.tree.shown() == []
    assert len(owner.notices) == 1
    assert move_to_top(owner) is None


@pytest.mark.parametrize("modifiers", [MOD1 | SHIFT, SHIFT], ids=["ctrl-shift", "shift"])
def test_a_range_click_before_a_type_aheads_jump_is_refused(modifiers: int) -> None:
    """Alfa clicked; "e" typed, and a Ctrl+Shift+click or Shift+click on Golf that the tree handles
    before the type-ahead runs. The tree ranges from its cursor on Alfa; the jump picks Echo and
    moves the anchor there, and the listener, which runs after it, picked Echo to Golf, which the
    tree never showed. The press picks nothing, with the notice."""
    owner = clicked("Alfa")
    typed(owner, "e")
    queued_click(owner, row("Golf"), modifiers)
    owner.run_queue()
    assert "Echo" not in picks(owner), "a range from the anchor the jump moved"
    assert picks(owner) == [] and owner.tree.shown() == []
    assert len(owner.notices) == 1
    assert move_to_top(owner) is None


def test_a_range_click_whose_listener_runs_after_shift_keys_acts() -> None:
    """Shift keys hold no range presses (#326): Alfa clicked; a Ctrl+Shift+click on Golf, which
    the tree adds Alfa to Golf for from its cursor on Alfa, and Shift+Down twice typed before the
    click's listener runs. The keys keep the anchor on Alfa, the range's start, with every row up
    to the cursor picked, so the list adds the same range as the tree: the click acts, with no
    notice. Holding range presses for Shift keys refused it (#330's review)."""
    owner = clicked("Alfa")
    queued_click(owner, row("Golf"), MOD1 | SHIFT)
    for _ in range(2):
        owner.tree_key(DOWN, SHIFT)
    assert picks(owner) == ["Alfa", "Bravo", "Charlie"] and owner._ranges_held is None
    owner.run_queue()
    assert picks(owner) == NAMES[: row("Golf") + 1] == owner.tree.shown()
    assert owner.notices == []


def test_a_plain_key_holds_range_presses_also_when_nothing_moves() -> None:
    """Hotel clicked and End, which leaves the cursor and the anchor on Hotel, then a Ctrl+Shift+
    click on Foxtrot before the key's write. A plain key sets the whole selection over every change
    counted so far, a press's whose listener waits included, so the tree's cursor may be another
    row's; unlike a Ctrl key's, its hold is not skipped. The cost: this press, whose ranges agree,
    is refused."""
    owner = clicked("Hotel")
    owner.tree_key(END, 0)
    assert cursor(owner) == anchor(owner) == "Hotel" and owner._ranges_held is not None
    queued_click(owner, row("Foxtrot"), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == [] and owner.tree.shown() == []


def test_range_clicks_after_plain_keys_and_type_ahead_act_once_shown() -> None:
    """Control: a Shift+click or Ctrl+Shift+click after the keys' or the jump's write has shown the
    cursor ranges from it, in the tree and in the list alike."""
    owner = clicked("Alfa")
    for _ in range(2):
        key(owner, DOWN)
    queued_click(owner, row("Echo"), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == ["Charlie", "Delta", "Echo"] == owner.tree.shown()
    assert owner.notices == []
    owner = clicked("Alfa")
    typed(owner, "f")
    owner.run_queue()
    assert picks(owner) == ["Foxtrot"] and owner._ranges_held is None
    queued_click(owner, row("Hotel"), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == ["Foxtrot", "Golf", "Hotel"] == owner.tree.shown()
    assert owner.notices == []


def test_a_ctrl_shift_click_after_a_shift_range_adds_the_rows_the_tree_shows() -> None:
    """Control: after a Shift range the anchor stays at its start, and every row up to the cursor
    is picked, so the tree's range from the cursor and the list's from the anchor add alike."""
    for end, wanted in [("Echo", NAMES[1:5]), ("Bravo", NAMES[1:3]), ("Alfa", NAMES[:3])]:
        owner = clicked("Bravo")
        queued_click(owner, row("Charlie"), SHIFT)
        owner.run_queue()
        assert picks(owner) == ["Bravo", "Charlie"] and anchor(owner) == "Bravo"
        queued_click(owner, row(end), MOD1 | SHIFT)
        tree = owner.tree.shown()
        owner.run_queue()
        assert picks(owner) == tree == wanted and owner.notices == []


def test_ctrl_keys_keep_the_picks() -> None:
    """Control: Ctrl with a cursor key moves only the cursor and keeps the picks."""
    owner = clicked("Alfa")
    queued_click(owner, row("Charlie"))
    owner.run_queue()
    for code in (DOWN, DOWN, END, UP, HOME):
        key(owner, code, MOD1)
        assert picks(owner) == ["Alfa", "Charlie"] == owner.tree.shown()
    assert cursor(owner) == "Alfa"
    key(owner, SPACE, MOD1)
    assert picks(owner) == ["Charlie"]


# After another window renamed the cursor's sheet, before the refresh (#314).


def renamed(*keys: tuple[int, int]) -> Any:
    """Charlie clicked; another window renames it; the keys before the list refreshes."""
    owner = clicked("Charlie")
    owner.book.rename("Charlie", RENAMED)
    for code, modifiers in keys:
        key(owner, code, modifiers)
    return owner


@pytest.mark.parametrize(
    "keys,wanted",
    [
        pytest.param([(DOWN, 0)], ["Delta"], id="down"),
        pytest.param([(UP, 0)], ["Bravo"], id="up"),
        pytest.param([(PAGEDOWN, 0)], ["Foxtrot"], id="page-down"),
        pytest.param([(DOWN, SHIFT)], ["Delta"], id="shift-down"),
        pytest.param([(DOWN, MOD1 | SHIFT)], ["Delta"], id="ctrl-shift-down"),
        pytest.param([(END, SHIFT)], NAMES[3:], id="shift-end"),
        pytest.param([(HOME, SHIFT)], ["Alfa", "Bravo"], id="shift-home"),
        pytest.param([(END, SHIFT), (UP, SHIFT)], NAMES[3:7], id="shift-end-up"),
        pytest.param([(DOWN, SHIFT), (UP, SHIFT)], [], id="shift-down-up"),
        pytest.param([(PAGEUP, SHIFT)], ["Alfa", "Bravo"], id="shift-page-up"),
        pytest.param([(DOWN, MOD1), (SPACE, MOD1)], ["Delta"], id="ctrl-down-space"),
        pytest.param([(SPACE, MOD1), (DOWN, 0)], ["Delta"], id="ctrl-space-down"),
        pytest.param([(A, MOD1), (DOWN, 0)], ["Delta"], id="ctrl-a-down"),
        pytest.param([(DOWN, 0), (UP, 0), (DOWN, 0)], ["Delta"], id="down-up-down"),
    ],
)
def test_keys_after_a_rename_of_the_cursors_sheet_move_from_its_row(
    keys: list[tuple[int, int]], wanted: list[str]
) -> None:
    """The keys move from Charlie's row, where the user saw the cursor, and ranges start there;
    the renamed sheet is never picked. After the refresh the list shows India unpicked, and Move
    to Top moves what the keys picked. Before #314, the keys moved from the first row. Down
    picked Bravo, and Ctrl+Space picked Alfa."""
    owner = renamed(*keys)
    assert picks(owner) == wanted and owner.tree.shown() == wanted
    refresh(owner)
    assert owner.names()[row("Charlie")] == RENAMED
    assert picks(owner) == wanted and owner.tree.shown() == wanted
    assert RENAMED not in picks(owner)
    assert move_to_top(owner) == (wanted or None)


def test_a_toggle_on_the_renamed_cursors_row_picks_nothing_and_keeps_the_cursor_there() -> None:
    """Space on the renamed sheet's row toggles nothing: the sheet is not picked under the name
    it no longer has. The write shows the cursor on that row, where the next key moves from."""
    owner = renamed((SPACE, MOD1))
    assert picks(owner) == [] and owner.tree.shown() == []
    assert cursor(owner) == "Charlie" and owner.tree.cursor is owner.tree.node("Charlie")
    key(owner, UP, 0)
    assert picks(owner) == ["Bravo"]
    refresh(owner)
    assert move_to_top(owner) == ["Bravo"]


def test_a_commands_check_of_its_picks_keeps_the_renamed_cursors_row() -> None:
    """The keyboard menu's check of the picks before the refresh, as every command's, keeps the
    cursor on the renamed sheet's row, as the key handler does: the next key moves from there."""
    owner = renamed((SPACE, MOD1))
    owner.open_menu_for_keyboard()  # Nothing is picked, so no menu opens.
    owner.run_queue()
    assert cursor(owner) == "Charlie" and owner.tree.cursor is owner.tree.node("Charlie")
    key(owner, DOWN, 0)
    assert picks(owner) == ["Delta"]


def test_the_refresh_keeps_the_renamed_cursor_and_anchor_on_their_row() -> None:
    """Two Ctrl+clicks on Delta leave the cursor and the anchor there, and another window renames
    it. The refresh keeps both on its row, as keys before it do, and the tree shows the cursor
    there. It dropped them, and its write put the cursor on the first pick (#327)."""
    owner = clicked("Alfa")
    for _ in range(2):
        queued_click(owner, row("Delta"))
        owner.run_queue()
    assert picks(owner) == ["Alfa"] and cursor(owner) == anchor(owner) == "Delta"
    owner.book.rename("Delta", "Juliett")
    refresh(owner)
    assert picks(owner) == ["Alfa"] and cursor(owner) == anchor(owner) == "Juliett"
    assert owner.tree.cursor.DataValue == "Juliett" and owner.notices == []
    key(owner, DOWN)
    assert picks(owner) == ["Echo"]


def test_a_key_after_a_rename_of_another_sheet_moves_from_the_cursor() -> None:
    """Control: Foxtrot renamed by another window; Down from Charlie picks Delta."""
    owner = clicked("Charlie")
    owner.book.rename("Foxtrot", "Juliett")
    key(owner, DOWN, 0)
    assert picks(owner) == ["Delta"]


@pytest.mark.parametrize("modifiers", [SHIFT, MOD1 | SHIFT], ids=["shift", "ctrl-shift"])
def test_a_range_click_after_a_rename_of_its_anchors_sheet_starts_at_its_row(
    modifiers: int,
) -> None:
    """Charlie clicked, then renamed by another window; a Shift+click or a Ctrl+Shift+click on
    Echo ranges from Charlie's row, as the tree's from its cursor there, without the renamed
    sheet. Before #314, the range started at Echo: the Shift+click picked Echo alone, and the
    Ctrl+Shift+click, whose range then added one row to the tree's two, was refused."""
    owner = clicked("Charlie")
    owner.book.rename("Charlie", RENAMED)
    queued_click(owner, row("Echo"), modifiers)
    assert owner.tree.shown() == ["Charlie", "Delta", "Echo"]
    owner.run_queue()
    assert picks(owner) == ["Delta", "Echo"] == owner.tree.shown()
    assert owner.notices == []
    refresh(owner)
    assert move_to_top(owner) == ["Delta", "Echo"]


def test_revalidation_between_refreshes_keeps_the_cursors_and_anchors_rows() -> None:
    """`Selection.revalidate(keep_rows=True)` drops a renamed pick and keeps a renamed cursor and
    anchor, unread; a range then starts at the anchor's row without the renamed sheet. A
    revalidation without it, as a refresh's, drops them too."""
    order = ["Alfa", "Bravo", "Charlie", "Delta", "Echo"]
    reads: list[str] = []

    class Handle:
        def __init__(self, name: str) -> None:
            self.name = name

        def getName(self) -> str:
            reads.append(self.name)
            return self.name

    tokens = {name: Handle(name) for name in order}
    selection = Selection(lambda ref: ref.token.getName() == ref.name)
    selection.choose("Bravo", tokens, order)
    selection.choose("Charlie", tokens, order, extend=True)
    assert selection.names() == ["Bravo", "Charlie"]
    tokens["Bravo"].name = tokens["Charlie"].name = "Renamed"
    reads.clear()
    assert selection.revalidate(keep_rows=True)
    assert selection.picked == [] and len(reads) == 2, "only the picks were read"
    assert isinstance(selection.cursor, Ref) and selection.cursor.name == "Charlie"
    assert isinstance(selection.anchor, Ref) and selection.anchor.name == "Bravo"
    selection.choose("Delta", tokens, order, extend=True)
    assert [ref.name for ref in selection.picked] == ["Bravo", "Charlie", "Delta"]
    assert selection.revalidate(keep_rows=True) and selection.names() == ["Delta"]
    assert selection.anchor is not None and selection.anchor.name == "Bravo"
    selection.revalidate()
    assert selection.anchor is None and selection.names() == ["Delta"]


# After another window moved a sheet into a range, before a Ctrl+Shift+click (#352).


def moved_into_the_range(first: str, last: str, moved: str, index: int) -> Any:
    """`first` clicked and `last` Shift+clicked, then another window moves `moved` to `index`, and
    the refresh shows it: the picks keep their sheets, the list's anchor stays on `first`, and the
    refresh's write puts the tree's cursor on `last`."""
    owner = clicked(first)
    queued_click(owner, row(last), SHIFT)
    owner.run_queue()
    owner.book.move(moved, index)
    refresh(owner)
    assert anchor(owner) == first and cursor(owner) == last and owner.notices == []
    return owner


def ctrl_shift_click(owner: Any, name: str) -> list[str]:
    """A Ctrl+Shift+click on `name` as the tree handles it; what the tree shows then; and its
    listeners and writes."""
    queued_click(owner, owner.names().index(name), MOD1 | SHIFT)
    return owner.tree.shown()


@pytest.mark.parametrize(
    "first,last,moved,index,pressed,tree,wanted",
    [
        # The tree adds Delta and Foxtrot, from Charlie; the list Echo too, from Alfa.
        pytest.param(
            "Alfa",
            "Charlie",
            "Echo",
            1,
            "Foxtrot",
            ["Alfa", "Bravo", "Charlie", "Delta", "Foxtrot"],
            ["Alfa", "Echo", "Bravo", "Charlie", "Delta", "Foxtrot"],
            id="before-the-range-end",
        ),
        # The tree adds Alfa, Bravo and Golf, from Echo; the list Alfa and Bravo, from Charlie.
        pytest.param(
            "Charlie",
            "Echo",
            "Golf",
            3,
            "Alfa",
            ["Alfa", "Bravo", "Charlie", "Golf", "Delta", "Echo"],
            ["Alfa", "Bravo", "Charlie", "Delta", "Echo"],
            id="inside-the-picks",
        ),
    ],
)
def test_a_ctrl_shift_click_after_a_sheet_moved_into_the_range_adds_the_lists_range(
    first: str, last: str, moved: str, index: int, pressed: str, tree: list[str], wanted: list[str]
) -> None:
    """A range, then another window moves a sheet into it, and a Ctrl+Shift+click. The tree adds
    the rows of the range from its cursor, on the range's end, that it did not show; the list adds
    those of its range from its anchor, on the range's start. The press's listener compared the
    tree's changes with the rows the list adds, and with one more or fewer it refused the press:
    the selection cleared, with the notice. It now compares them with the rows the tree adds, and
    its write shows the list's range, as a Shift+click's and Ctrl+Shift with arrow keys do."""
    owner = moved_into_the_range(first, last, moved, index)
    assert ctrl_shift_click(owner, pressed) == tree
    owner.run_queue()
    assert picks(owner) == wanted == owner.tree.shown() and owner.notices == []


def test_a_ctrl_shift_click_after_a_moved_sheet_and_an_assistive_change_is_refused() -> None:
    """Echo moved into Alfa to Charlie, and Hotel then selected through accessibility: with the
    press's two rows, three changes, as many as the list's range adds, so the listener added that
    range and wrote it over Hotel. Three are not the two rows that the tree adds: refused."""
    owner = moved_into_the_range("Alfa", "Charlie", "Echo", 1)
    owner.tree.assistive_select("Hotel")
    ctrl_shift_click(owner, "Foxtrot")
    owner.run_queue()
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1


def test_a_ctrl_shift_clicks_range_that_the_tree_does_not_show_is_not_taken() -> None:
    """Echo moved into Alfa to Charlie, a Ctrl+Shift+click on Foxtrot, and Hotel selected through
    accessibility after its listeners, before its write. The write finds a newer change and leaves
    the tree as it is; the tree shows its own range, without Echo, which the list did not pick:
    no intake takes it, and the picks go, with the notice, as after a Shift+click (#349)."""
    owner = moved_into_the_range("Alfa", "Charlie", "Echo", 1)
    ctrl_shift_click(owner, "Foxtrot")
    for listener in ("a mouse press", "a mouse release"):
        work, label = owner.queue.pop(0)
        assert label == listener
        work()
    assert picks(owner) == ["Alfa", "Echo", "Bravo", "Charlie", "Delta", "Foxtrot"]
    assert owner.notices == []
    owner.tree.assistive_select("Hotel")
    owner.run_queue()
    assert picks(owner) == [] and len(owner.notices) == 1
    assert move_to_top(owner) is None


def run_listeners(owner: Any) -> None:
    """Run the queued listeners of the latest click's press and release, but not its write."""
    for listener in ("a mouse press", "a mouse release"):
        work, label = owner.queue.pop(0)
        assert label == listener
        work()


@pytest.mark.parametrize(
    "act,shown",
    [
        ("drag", "Echo"),
        ("move-to-top", "Echo"),
        ("drag", None),
        ("move-to-top", None),
    ],
    ids=["drag", "move-to-top", "drag-agreeing", "move-to-top-agreeing"],
)
def test_nothing_acts_on_a_ctrl_shift_clicks_range_before_its_write_shows_it(
    act: str, shown: str | None
) -> None:
    """Echo moved into Alfa to Charlie, and a Ctrl+Shift+click on Foxtrot, whose listeners run.
    The tree adds Delta and Foxtrot, as many rows as it changed, and the list adds Echo too, which
    the tree has not shown selected. A drag or Move to Top before the press's write carried or moved
    Echo, where the count check before #352 refused the press. Until the write shows the list's
    range, the record is unknown. Either action writes the picks first and acts on nothing. The
    next acts on them. Controls where both ranges add the same rows act at once."""
    if shown is not None:
        owner = moved_into_the_range("Alfa", "Charlie", "Echo", 1)
        wanted = ["Alfa", "Echo", "Bravo", "Charlie", "Delta", "Foxtrot"]
    else:
        owner = clicked("Alfa")
        wanted = ["Alfa", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]
    dragged = bind_drag(owner)
    ctrl_shift_click(owner, "Foxtrot")
    run_listeners(owner)
    assert picks(owner) == wanted and owner.notices == []
    if shown:
        assert shown not in owner.tree.shown()
    else:
        assert owner.tree.shown() == wanted
    acts = 0 if shown else 1
    # The gesture starts on Foxtrot, a pick, so that only the unknown record refuses the drag, and
    # not the rule that a drag needs the pressed sheet among the picks (#335).
    gesture = drag_gesture(owner)
    assert gesture.DragOriginY == owner.tree.line(row("Foxtrot")) and "Foxtrot" in wanted
    for _ in range(2):
        if act == "drag":
            owner.start_drag(gesture)
            owner._drag = None
            assert dragged == [wanted] * acts
        else:
            assert move_to_top(owner) == (wanted if acts else None)
        assert owner.tree.shown() == wanted and owner.notices == []
        acts += 1
    owner.run_queue()
    assert picks(owner) == wanted == owner.tree.shown() and owner.notices == []


@pytest.mark.parametrize("assistive", [False, True], ids=["alone", "then-hotel"])
def test_a_ctrl_shift_click_ranging_otherwise_in_the_tree_without_a_new_pick_is_unread(
    assistive: bool,
) -> None:
    """Charlie to Echo picked, and another window moves Golf to fourth, inside the range. A
    Ctrl+Shift+click on Charlie: the tree ranges from Echo and adds Golf, the list ranges from
    Charlie and adds nothing, so its write shows the picks without Golf. With Hotel selected
    through accessibility after the listeners and before that write, the write leaves the tree as
    it is, and the intake took Golf and Hotel, since a press that left the picks as they were
    counted as one the tree showed. It is unread: the picks go, with the notice."""
    owner = moved_into_the_range("Charlie", "Echo", "Golf", 3)
    assert ctrl_shift_click(owner, "Charlie") == ["Charlie", "Golf", "Delta", "Echo"]
    run_listeners(owner)
    assert picks(owner) == ["Charlie", "Delta", "Echo"] and owner.notices == []
    if assistive:
        owner.tree.assistive_select("Hotel")
    owner.run_queue()
    if assistive:
        assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1
    else:
        assert picks(owner) == ["Charlie", "Delta", "Echo"] == owner.tree.shown()
        assert owner.notices == []


# A press that moved the tree's cursor since the write that `_range_start` records (#352).


def clicked_ahead(owner: Any, name: str, modifiers: int, listened: bool) -> None:
    """A click on `name`, handled by the tree, with its listeners run or still queued; its write is
    queued in either case."""
    if listened:
        press(owner, row(name), modifiers=modifiers)
        release(owner, row(name))
    else:
        queued_click(owner, row(name), modifiers)


@pytest.mark.parametrize(
    "before,click,modifiers,listened,pressed,wanted",
    [
        (["Alfa"], "Charlie", 0, False, "Echo", ["Charlie", "Delta", "Echo"]),
        (["Alfa"], "Charlie", 0, True, "Echo", ["Charlie", "Delta", "Echo"]),
        (["Bravo", "Golf"], "Alfa", MOD1, True, "Charlie", ["Alfa", "Bravo", "Charlie", "Golf"]),
    ],
    ids=["click-before-its-listener", "click-before-its-write", "ctrl-click-before-its-write"],
)
def test_a_ctrl_shift_click_behind_a_click_ranges_from_the_clicked_row(
    before: list[str],
    click: str,
    modifiers: int,
    listened: bool,
    pressed: str,
    wanted: list[str],
) -> None:
    """The first of `before` clicked and the others Ctrl+clicked, and the last write put the
    tree's cursor on the last of them. Then a click or Ctrl+click on `click`, and a Ctrl+Shift+click
    on `pressed`, which the tree handles before that click's write, and before its listener or after
    it: the tree ranges from `click`, where that click moved its cursor. The Ctrl+Shift+click's
    listener ranged from where the last write had put the cursor, and refused the press, with the
    notice. Until a write shows the cursor again, the count compares with the rows the list adds."""
    owner = clicked(before[0])
    for name in before[1:]:
        press(owner, row(name), modifiers=MOD1)
        release(owner, row(name))
        owner.run_queue()
    assert picks(owner) == before and owner.tree.cursor.label == before[-1]
    clicked_ahead(owner, click, modifiers, listened)
    ctrl_shift_click(owner, pressed)
    owner.run_queue()
    assert picks(owner) == wanted == owner.tree.shown() and owner.notices == []


def test_a_ctrl_shift_click_behind_a_ctrl_click_and_an_assistive_change_is_refused() -> None:
    """Foxtrot clicked, then Delta Ctrl+clicked, whose listeners run and whose write is queued.
    A Ctrl+Shift+click on Delta, which changes nothing in the tree, and Bravo selected through
    accessibility, before that write. From Foxtrot, where the last write put the tree's cursor, the
    tree would add Echo, one row, as many as Bravo's change: the press was accepted, and its write
    showed the picks over Bravo. The Ctrl+click moved the cursor to Delta, so the count compares
    with the rows the list adds, none: refused, with the notice."""
    owner = clicked("Foxtrot")
    clicked_ahead(owner, "Delta", MOD1, listened=True)
    ctrl_shift_click(owner, "Delta")
    owner.tree.assistive_select("Bravo")
    owner.run_queue()
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1


@pytest.mark.parametrize("listened", [True, False], ids=["before-the-write", "after-the-write"])
def test_a_ctrl_shift_click_behind_a_click_on_a_pick_whose_write_waits_is_refused(
    listened: bool,
) -> None:
    """Charlie clicked, then Alfa Ctrl+clicked twice: Charlie is the only pick, and the last write
    left the tree's cursor on Alfa. A click on Charlie, whose write waits while the button is held
    (#359); the native release then deselects every row and selects Charlie with the cursor, two
    changes, and its write is queued. A Ctrl+Shift+click on Echo, which the tree handles before
    that write: it ranges from Charlie and adds Delta and Echo. Its listener runs before the write
    or after it. From Alfa, where `_range_start` stays until the write, the tree's range would add
    Alfa, Bravo, Delta and Echo, as many as the four changes counted: the press was accepted by a
    coincidence of counts. The click on Charlie moved the tree's cursor, so the count compares with
    the rows the list adds, two: refused, with the notice. This also held before #359."""
    owner = clicked("Charlie")
    for _ in range(2):
        press(owner, row("Alfa"), modifiers=MOD1)
        release(owner, row("Alfa"))
        owner.run_queue()
    assert picks(owner) == ["Charlie"] == owner.tree.shown() and owner.tree.cursor.label == "Alfa"
    press(owner, row("Charlie"))
    owner.run_queue()
    assert owner._write_waits and owner.tree.cursor.label == "Alfa"
    release(owner, row("Charlie"))
    assert owner._write_waits and owner.tree.cursor.label == "Charlie"
    if listened:
        press(owner, row("Echo"), modifiers=MOD1 | SHIFT)
        release(owner, row("Echo"))
    else:
        ctrl_shift_click(owner, "Echo")
    owner.run_queue()
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1


# Input since the write that leaves the picks, or the list's anchor, other than the tree showed when
# it ranged (#352).


def test_a_ctrl_shift_double_clicks_skipped_press_keeps_the_record() -> None:
    """Delta clicked. A Ctrl+Shift double click's second press on Delta, which the engine skips,
    and a Shift+click on Golf, both with their listeners queued; then Space, which the list handles
    first: with the Shift+click's changes untaken, it drops the picks, with the notice. The skipped
    press's listener read the tree's range from Delta as other rows than the list's, though the tree
    made none, and marked the record unknown: the Shift+click's write found no record, and its
    range went too, with a second notice. A press the engine skipped ranged nowhere in the tree, so
    the count compares with the list's range, and the Shift+click picks Golf."""
    owner = clicked("Delta")
    queued_click(owner, row("Delta"), MOD1 | SHIFT, clicks=2)
    queued_click(owner, row("Golf"), SHIFT)
    owner.tree_key(SPACE, 0)
    owner.run_queue()
    assert picks(owner) == ["Golf"] == owner.tree.shown() and len(owner.notices) == 1


def test_a_skipped_ctrl_shift_press_after_a_moved_sheet_keeps_the_record() -> None:
    """Echo moved into Alfa to Charlie, and a Ctrl+Shift double click's second press on Foxtrot
    alone, which the engine skips: the tree adds nothing, and the list its range, which its write
    shows. The listener compared the tree's range from Charlie with the list's, found other rows,
    and marked the record unknown, though the tree made no range. The listener treats the press
    as read."""
    owner = moved_into_the_range("Alfa", "Charlie", "Echo", 1)
    queued_click(owner, row("Foxtrot"), MOD1 | SHIFT, clicks=2)
    assert owner.tree.shown() == ["Alfa", "Bravo", "Charlie"]
    run_listeners(owner)
    assert owner._shown == ("Alfa", "Bravo", "Charlie")
    owner.run_queue()
    wanted = ["Alfa", "Echo", "Bravo", "Charlie", "Delta", "Foxtrot"]
    assert picks(owner) == wanted == owner.tree.shown() and owner.notices == []


def test_a_ctrl_shift_click_after_a_shift_click_that_narrowed_the_picks_adds_its_range() -> None:
    """Alfa to Foxtrot picked. Before the next write, a Ctrl+Shift+click on Echo, which adds
    nothing, a Shift+click on Alfa, which narrows the picks to Alfa while the tree keeps its range
    from Foxtrot, where the first press made its anchor, and a Ctrl+Shift+click on Charlie, whose
    range in the tree ends there instead and deselects Alfa and Bravo. The last listener read the
    tree's range from Foxtrot against the narrowed picks, four rows, not the two changes, and
    refused the press. The Shift+click's listener changed the picks without a write, so the count
    compares with the rows the list adds: Bravo and Charlie are added."""
    owner = clicked("Alfa")
    queued_click(owner, row("Foxtrot"), SHIFT)
    owner.run_queue()
    for name, modifiers in (("Echo", MOD1 | SHIFT), ("Alfa", SHIFT), ("Charlie", MOD1 | SHIFT)):
        press(owner, row(name), modifiers=modifiers)
        release(owner, row(name))
    owner.run_queue()
    assert picks(owner) == ["Alfa", "Bravo", "Charlie"] == owner.tree.shown()
    assert owner.notices == []


def test_a_ctrl_shift_click_with_an_unknown_record_compares_with_the_lists_range() -> None:
    """Foxtrot to Hotel picked; a Ctrl+Shift+click on Foxtrot, whose write is queued, then a
    Shift+click on Foxtrot and a Ctrl+Shift+click on Golf, queued behind it. The Shift+click's
    listener leaves the record unknown, and the last listener read the tree's range from Hotel
    against the picks, two rows, not the one change counted, and refused the press. With the record
    unknown, the count compares with the rows the list adds."""
    owner = clicked("Foxtrot")
    queued_click(owner, row("Hotel"), SHIFT)
    owner.run_queue()
    press(owner, row("Foxtrot"), modifiers=MOD1 | SHIFT)
    release(owner, row("Foxtrot"))
    queued_click(owner, row("Foxtrot"), SHIFT)
    queued_click(owner, row("Golf"), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == ["Foxtrot", "Golf"] == owner.tree.shown() and owner.notices == []


def test_a_ctrl_shift_click_after_keys_that_moved_the_anchor_is_refused() -> None:
    """Bravo clicked; Ctrl+Shift+Home picks Alfa too, and Ctrl+Space toggles it off and moves the
    list's anchor there, while the tree's cursor stays on Bravo until the keys' write. A
    Ctrl+Shift+click on Hotel before that write: the tree ranges from Bravo and adds six rows, the
    list from Alfa and adds seven. The listener read the tree's range, as many rows as it changed,
    and added the list's, Alfa included, which the user had just toggled off. A key since the write
    can move the list's anchor without the tree's cursor, so the count compares with the rows the
    list adds: refused, with the notice."""
    owner = clicked("Bravo")
    owner.tree_key(HOME, MOD1 | SHIFT)
    owner.tree_key(SPACE, MOD1)
    press(owner, row("Hotel"), modifiers=MOD1 | SHIFT)
    release(owner, row("Hotel"))
    owner.run_queue()
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1


def test_a_ctrl_shift_click_behind_a_drags_intake_is_refused() -> None:
    """Charlie clicked. A Ctrl+Shift+click on Alfa, a press on Echo whose drag starts before their
    listeners run, carrying Echo, which its intake takes for the record, and a Shift+click on
    Foxtrot. The Ctrl+Shift+click's listener read the tree's range from Charlie against Echo, three
    rows, as many as the Shift+click's changes, and added the list's range from Echo, which the
    tree never showed. An intake's record is the tree's own selection, not one a write showed with
    the cursor, so the count compares with the rows the list adds: refused, with the
    notice, and the Shift+click's range after it too."""
    owner = clicked("Charlie")
    dragged = bind_drag(owner)
    queued_click(owner, row("Alfa"), MOD1 | SHIFT)
    native_press(owner, row("Echo"))
    owner.start_drag(drag_gesture(owner))
    assert dragged == [["Echo"]]
    owner.post(owner.end_drag, "ending a drag")
    queued_click(owner, row("Foxtrot"), SHIFT)
    owner.run_queue()
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 2


def ctrl_shift_click_running(owner: Any, name: str, inside: Callable[[], None]) -> None:
    """A Ctrl+Shift+click on `name` whose listener lets `inside` run within its first read of the
    rows' geometry, after the listener read the count, the record and where the tree ranged from,
    as a UNO call can let queued work run (`_Mouse._handle`); then its release and its write."""
    geometry = owner.geometry
    ran = False

    def read() -> Any:
        nonlocal ran
        found = geometry()
        if not ran:
            ran = True
            inside()
        return found

    owner.geometry = read
    press(owner, row(name), modifiers=MOD1 | SHIFT)
    owner.geometry = geometry
    release(owner, row(name))
    owner.run_queue()


def test_a_ctrl_shift_click_with_keys_inside_its_listener_is_refused() -> None:
    """Bravo clicked, then a Ctrl+Shift+click on Hotel: the tree ranges from Bravo and adds six
    rows. Inside the listener's native calls, Shift+Home picks Alfa too and Ctrl+Space toggles it
    off, which moves the list's anchor there: the picks are the record again, but the list's range
    from Alfa adds seven rows. The listener took the tree's range, as many rows as it changed, and
    added the list's, Alfa included, which the user had just toggled off. Keys inside those calls,
    and an anchor the picks lack, each leave the count compared with the rows the list adds. The
    press is refused with the notice."""
    owner = clicked("Bravo")

    def keys() -> None:
        owner.tree_key(HOME, SHIFT)
        owner.tree_key(SPACE, MOD1)

    ctrl_shift_click_running(owner, "Hotel", keys)
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1


def test_a_ctrl_shift_click_with_keys_restoring_the_record_inside_is_refused() -> None:
    """Bravo clicked and Charlie Shift+clicked; Ctrl+Down twice, and their write, leave the tree's
    cursor and the list's anchor on Echo. A Ctrl+Shift+click on Hotel: the tree ranges from Echo
    and adds four rows. Inside the listener's native calls, Up three times and Shift+Down pick
    Bravo and Charlie again, with the anchor on Bravo: the picks are the record and the anchor is
    a pick, but the list's range from Bravo adds Delta too, five rows. The listener took the tree's
    range and added the list's, Delta included, which the tree never selected. A key inside those
    calls leaves the count compared with the rows the list adds: refused, with the
    notice."""
    owner = clicked("Bravo")
    queued_click(owner, row("Charlie"), SHIFT)
    owner.run_queue()
    owner.tree_key(DOWN, MOD1)
    owner.tree_key(DOWN, MOD1)
    owner.run_queue()
    assert anchor(owner) == "Echo" == NAMES[owner._range_start]

    def keys() -> None:
        for code, modifiers in ((UP, 0), (UP, 0), (UP, 0), (DOWN, SHIFT)):
            owner.tree_key(code, modifiers)
        assert picks(owner) == ["Bravo", "Charlie"] and anchor(owner) == "Bravo"

    ctrl_shift_click_running(owner, "Hotel", keys)
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1


def test_a_ctrl_shift_click_with_calc_tabs_followed_inside_its_listener_is_refused() -> None:
    """Bravo clicked and Echo Ctrl+clicked, so the tree's cursor is on Echo. A Ctrl+Shift+click on
    Hotel: the tree ranges from Echo and adds three rows. Inside the listener's native calls, the
    list follows Calc's tabs, Bravo and Echo with Bravo shown, and writes them: the picks are the
    record again, the write marked the tree's cursor as the list's, and the list's anchor is on
    Bravo, from which its range adds five rows. A write inside those calls leaves the count
    compared with the rows the list adds: refused, with the notice."""
    owner = clicked("Bravo")
    queued_click(owner, row("Echo"), MOD1)
    owner.run_queue()
    ctrl_shift_click_running(owner, "Hotel", lambda: owner.follow_tabs(["Bravo", "Echo"], "Bravo"))
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1


@pytest.mark.parametrize(
    "call",
    ["move controls", "getModel", "SelectionType", "select", "select cleared", "select done"],
)
def test_a_ctrl_shift_click_with_a_failed_write_inside_its_listener_is_refused(call: str) -> None:
    """As above, but the write of the tabs the list follows fails at `call`, its update of the move
    controls or a native call, before it has put the tree's cursor where `_range_start` says: the
    picks are the record again and the list's anchor is on Bravo, while no write cleared the mark.
    A write sets the mark before its first native call, so one that fails inside those calls
    leaves the count compared with the rows the list adds: refused, with the
    notice."""
    owner = clicked("Bravo")
    queued_click(owner, row("Echo"), MOD1)
    owner.run_queue()
    update_moves = owner._update_moves

    def fail_moves() -> None:
        owner._update_moves = update_moves
        raise NativeFailure(call)

    def follow_failing() -> None:
        if call == "move controls":
            owner._update_moves = fail_moves
        else:
            owner.faults.fail(call)
        owner.post(lambda: owner.follow_tabs(["Bravo", "Echo"], "Bravo"), "following tabs")
        owner.run_queue()

    ctrl_shift_click_running(owner, "Hotel", follow_failing)
    assert owner._update_moves is update_moves and not owner.faults.armed
    assert owner.failures == ["following tabs"]
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1


@pytest.mark.parametrize(
    "then,wanted",
    [
        ("shift-click", ["Delta", "Echo", "Foxtrot"]),
        ("shift-down", ["Delta", "Echo"]),
        ("ctrl-shift-click", ["Delta", "Echo", "Foxtrot"]),
    ],
    ids=["shift-click", "shift-down", "ctrl-shift-click"],
)
def test_a_range_after_a_refusal_with_nothing_picked_starts_at_the_refused_row(
    then: str, wanted: list[str]
) -> None:
    """Bravo clicked and Ctrl+clicked again, so nothing is picked and the list's anchor is on
    Bravo. With Golf selected through accessibility, a Ctrl+Shift+click on Delta is refused, with
    the notice: its write shows nothing selected with the tree's cursor on Delta, where the tree
    makes its next anchor. The refusal, which found no picks to drop, left the list's anchor on
    Bravo (#392), so a Shift+click on Foxtrot picked Bravo to Foxtrot, rows the tree did not
    select for it, Shift+Down picked Bravo to Echo, and a Ctrl+Shift+click on Foxtrot, whose tree
    added three rows against the list's five, was refused with a second notice. The anchor now
    moves to the refused row, as a refusal that drops picks moves it, and each ranges from Delta,
    as the tree does."""
    owner = clicked("Bravo")
    queued_click(owner, row("Bravo"), MOD1)
    owner.run_queue()
    owner.tree.assistive_select("Golf")
    queued_click(owner, row("Delta"), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 1
    assert anchor(owner) == cursor(owner) == "Delta"
    if then == "shift-down":
        owner.tree_key(DOWN, SHIFT)
    else:
        queued_click(owner, row("Foxtrot"), SHIFT | (MOD1 if then == "ctrl-shift-click" else 0))
    owner.run_queue()
    assert picks(owner) == wanted == owner.tree.shown() and len(owner.notices) == 1


def test_a_refused_ctrl_space_with_nothing_picked_keeps_the_anchor() -> None:
    """Control: Echo clicked and Ctrl+clicked again, so nothing is picked and the anchor is on
    Echo. A Shift+click on Alfa that the tree selects Alfa to Echo for, announcing its cursor on
    Alfa, and Ctrl+Space before the click's listener runs, refused over that click's change with
    the notice. Only a refused range press moves the anchor at a refusal with nothing to drop
    (#392): moving it at this one too left the click's listener ranging from Alfa, which picked
    Alfa alone, a range the tree never showed. The anchor stays on Echo, and the click picks
    Alfa to Echo, as the tree showed it."""
    owner = clicked("Echo")
    queued_click(owner, row("Echo"), MOD1)
    owner.run_queue()
    assert picks(owner) == [] and anchor(owner) == "Echo"
    queued_click(owner, row("Alfa"), SHIFT)
    assert owner.tree.shown() == NAMES[: row("Echo") + 1] and cursor(owner) == "Alfa"
    owner.tree_key(SPACE, MOD1)
    assert anchor(owner) == "Echo"
    owner.run_queue()
    assert picks(owner) == NAMES[: row("Echo") + 1] == owner.tree.shown()
    assert len(owner.notices) == 1


@pytest.mark.parametrize(
    "second,wanted,notices",
    [("Echo", ["Alfa", "Bravo", "Charlie", "Delta", "Echo"], 0), ("Bravo", [], 1)],
    ids=["extends", "shrinks"],
)
def test_a_second_range_click_before_the_firsts_write_can_only_extend_it(
    second: str, wanted: list[str], notices: int
) -> None:
    """Alfa clicked, then a Ctrl+Shift+click on Charlie, whose listener runs and whose write is
    queued, and a second one, queued behind it, on `second`. The tree ranges from the anchor the
    first made: extending its range to Echo adds Delta and Echo, as the list does, without a
    notice; shrinking it to Bravo deselects Charlie, which the list does not, so the press is
    refused, with the notice."""
    owner = clicked("Alfa")
    press(owner, row("Charlie"), modifiers=MOD1 | SHIFT)
    release(owner, row("Charlie"))
    queued_click(owner, row(second), MOD1 | SHIFT)
    owner.run_queue()
    assert picks(owner) == wanted == owner.tree.shown() and len(owner.notices) == notices


@pytest.mark.parametrize("modifiers", [SHIFT, MOD1 | SHIFT], ids=["shift", "ctrl-shift"])
def test_a_range_press_after_a_refresh_inside_its_listener_raises_nothing(modifiers: int) -> None:
    """Golf clicked and Hotel Shift+clicked, so the tree's cursor is on Hotel, the last row; Hotel
    is deleted. A refresh that runs inside the range press's listener, while it claims the window,
    drops Hotel's row, and the listener read the tree's cursor before it: its anchor fell back to
    that row and raised `IndexError`, which ended the press. The rows the tree ranged through are
    gone, so it ranges from no row of them."""
    owner = clicked("Golf")
    queued_click(owner, row("Hotel"), SHIFT)
    owner.run_queue()
    assert owner._range_start == row("Hotel")
    owner.book.delete("Hotel")
    claim = owner.claim_window

    def refresh_inside() -> None:
        claim()
        owner.refresh()

    owner.claim_window = refresh_inside
    press(owner, row("Charlie"), modifiers=modifiers)
    owner.claim_window = claim
    owner.run_queue()
    release(owner, row("Charlie"))
    owner.run_queue()
    assert owner.failures == []
    # The refresh dropped Hotel and with it the picks, with the notice. The press ranged through
    # rows that changed: its range goes too, with a second notice.
    assert picks(owner) == [] == owner.tree.shown() and len(owner.notices) == 2

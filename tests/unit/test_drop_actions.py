"""A drop on the list moves the sheets its drag carried, whatever the drop's action (#398).

Ctrl asks for a copy and Ctrl+Shift for a link, and the list only moves sheets. gen ends a drop
whose action the drag source does not offer at the button's release, without calling the list's
`drop`, so the drag offers a copy and a link as well as a move (`DRAG_ACTIONS`). The list accepts
every drag over it, and its drop, as a move, which keeps the move cursor, and the drop posts the
move of the sheets the drag carried. Real-input `drops_with_modifiers_held` shows these drops on
gtk3, gen and the Windows desktop.
"""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from tests.unit.source_methods import DND_CONSTANTS, dnd_constant, function, method

SOURCE = "src/sheet_manager/uno_list.py"
COPY, MOVE, LINK, DEFAULT = (
    DND_CONSTANTS[f"ACTION_{name}"] for name in ("COPY", "MOVE", "LINK", "DEFAULT")
)

# The actions that drops and drags over the list report, measured on 26.8.3.1: a plain drag's move
# with ACTION_DEFAULT, Ctrl's copy, Ctrl+Shift's link, and none, which gtk3 reported over the list
# while Ctrl was held when the drag offered only a move.
ACTIONS = {"move": MOVE | DEFAULT, "copy": COPY, "link": LINK, "none": 0}


def test_a_drag_offers_a_copy_and_a_link_as_well_as_a_move() -> None:
    assert dnd_constant(SOURCE, "DRAG_ACTIONS") == COPY | MOVE | LINK


class _Context:
    """A drop target's drag or drop context, recording what the list tells it."""

    def __init__(self) -> None:
        self.calls: list[tuple[object, ...]] = []

    def acceptDrag(self, action: int) -> None:
        self.calls.append(("acceptDrag", action))

    def rejectDrag(self) -> None:
        self.calls.append(("rejectDrag",))

    def acceptDrop(self, action: int) -> None:
        self.calls.append(("acceptDrop", action))

    def rejectDrop(self) -> None:
        self.calls.append(("rejectDrop",))

    def dropComplete(self, success: bool) -> None:
        self.calls.append(("dropComplete", success))


def _owner() -> Any:
    """A list with a drag of Bravo and Delta in progress, over the gap before the fourth row."""
    owner = SimpleNamespace(
        _drag=SimpleNamespace(transferable=object(), names=["Bravo", "Delta"]),
        _gap=None,
        _pointer_y=None,
        _scroll=0,
        _disposed=False,
        moved=[],
        posted=[],
    )

    def gap_at(y: int) -> int:
        return 3

    def invalidate(flags: int) -> None:
        pass

    def set_scroll(direction: int) -> None:
        pass

    def post(work: Callable[[], None], where: str) -> None:
        owner.posted.append(work)

    def move(drag: Any, gap: int) -> None:
        owner.moved.append((drag.names, gap))

    owner.geometry = lambda: SimpleNamespace(gap_at=gap_at, row_height=20)
    owner.peer = SimpleNamespace(invalidate=invalidate)
    owner._height = lambda: 400
    owner._set_scroll = set_scroll
    clear = method(SOURCE, "SheetList", "clear_drag_feedback", {})
    owner.clear_drag_feedback = lambda: clear(owner)
    owner.post = post
    owner._move = move
    return owner


@pytest.mark.parametrize("action", ACTIONS.values(), ids=list(ACTIONS))
def test_a_drag_over_the_list_is_accepted_as_a_move_whatever_its_action(action: int) -> None:
    owner, context = _owner(), _Context()
    drag_over = method(SOURCE, "SheetList", "drag_over", {"ACTION_MOVE": MOVE})
    drag_over(owner, SimpleNamespace(Context=context, LocationY=70, DropAction=action), True)
    assert context.calls == [("acceptDrag", MOVE)]
    assert owner._gap == 3


@pytest.mark.parametrize("action", ACTIONS.values(), ids=list(ACTIONS))
def test_a_drop_moves_the_carried_sheets_whatever_its_action(action: int) -> None:
    owner, context = _owner(), _Context()
    carries = function(SOURCE, "_carries", {"_Drag": Any})
    drop = method(SOURCE, "SheetList", "drop", {"ACTION_MOVE": MOVE, "_carries": carries})
    event = SimpleNamespace(
        Context=context, LocationY=70, DropAction=action, Transferable=owner._drag.transferable
    )
    drop(owner, event)
    assert context.calls == [("acceptDrop", MOVE), ("dropComplete", True)]
    for work in owner.posted:
        work()
    assert owner.moved == [(["Bravo", "Delta"], 3)]

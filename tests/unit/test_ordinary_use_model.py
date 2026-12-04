"""The ordinary-use walk's model means what the sequence tests' gestures mean (#361).

`ordinary_use_model.Model` follows sheets by name, so that its picks survive moves in the real
list; `Gestures` in `test_input_sequences.py` numbers rows. Over inputs both know, with each row
named, the two must pick the same rows and keep the same cursor and range anchor. Moves and the
undo depth, which `Gestures` does not model, are checked here directly.
"""

import itertools
import random

import pytest

from sheet_manager.reorder import Sheet, target_order
from tests.ui.ordinary_use_model import MOD1, UNDO_STEPS, Model
from tests.unit.list_peer import DOWN, END, HOME, SPACE, UP, A
from tests.unit.test_input_sequences import Gestures, Input, inputs

KEY_NAMES = {UP: "Up", DOWN: "Down", HOME: "Home", END: "End", SPACE: "space", A: "a"}


def give(model: Model, kind: str, at: int, modifiers: int) -> None:
    """The walk's model update for one of `inputs`' gestures."""
    if kind in ("click", "gutter"):
        model.click(at, modifiers)
    elif kind == "double":
        model.double(at)
    elif kind == "key":
        model.key(KEY_NAMES[at], modifiers)
    elif kind in ("drag", "cancel"):
        model.press_drag(at)
    elif kind == "rename":
        model.rename(at, model.order[at] + "'")
    # Clicks below the rows, right clicks closed with Esc and middle clicks change nothing.


def check_agrees(sequence: tuple[Input, ...], rows: int) -> None:
    model = Model([f"Sheet {row}" for row in range(rows)], "Sheet 0")
    wanted = Gestures(rows)
    for step, (kind, at, modifiers) in enumerate(sequence):
        give(model, kind, at, modifiers)
        wanted.give(kind, at, modifiers)
        anchor = None if model.anchor is None else model.row(model.anchor)
        given = sequence[: step + 1]
        assert [model.row(name) for name in model.picks()] == sorted(wanted.picked), given
        assert (model.row(model.cursor), anchor) == (wanted.cursor, wanted.anchor), given


def test_every_pair_of_inputs_means_the_same() -> None:
    for pair in itertools.product(inputs(4), repeat=2):
        check_agrees(pair, 4)


@pytest.mark.parametrize("seed", range(4))
def test_random_longer_sequences_mean_the_same(seed: int) -> None:
    draws = random.Random(seed)
    for _ in range(200):
        check_agrees(tuple(draws.choices(inputs(8), k=draws.randint(3, 30))), 8)


def test_moves_keep_picks_on_their_sheets_and_count_undo_steps() -> None:
    names = [f"Sheet {row}" for row in range(6)]
    model = Model(names, "Sheet 0")
    model.click(1, 0)
    model.click(3, MOD1)
    picked = ["Sheet 1", "Sheet 3"]
    assert model.move("bottom") is True
    assert model.order == list(target_order([Sheet(name) for name in names], picked, "bottom"))
    assert (model.picks(), model.cursor, model.anchor) == (picked, "Sheet 3", "Sheet 3")
    assert (model.depth, model.can_undo()) == (1, True)
    assert model.move("bottom") is False  # Already there: nothing changes, no undo step.
    assert model.depth == 1
    model.undo_move()
    assert (model.order, model.picks(), model.depth, model.can_undo()) == (names, picked, 0, False)
    model.rename(0, "Renamed")  # The document API records the rename as one undo action.
    assert (model.depth, model.can_undo()) == (1, False)
    model.resync(model.order, model.active, UNDO_STEPS)
    model.rename(0, "Again")
    assert model.depth == UNDO_STEPS  # LibreOffice drops its oldest action instead.

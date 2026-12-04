"""What ordinary gestures in the sheet list mean: the reference the random walk compares with.

The selection rules follow `Gestures` in `tests/unit/test_input_sequences.py`, ported to sheet
names so picks, the cursor and the range anchor follow their sheets through moves. The move
expectations follow `docs/reordering.md` and the user guide `docs/guide/use.md`.

- A move (Top, Up, Down, Bottom by button or Alt+key, or a drop at a gap) sets the order to
  `reorder.target_order` of the picks and keeps the picks; a plan that changes nothing changes
  nothing and adds no undo step. The cursor and the anchor stay on their sheets, which the list
  holds as references (`uno_list`, `Selection.cursor`).
- Undo (Ctrl+Z) of the list's own move puts the previous order back and keeps the picks and the
  view. The walk gives Ctrl+Z only while the newest undo step is a list move that nothing has
  followed.
- A double click picks its row alone, as a plain click, and makes its sheet the viewed one.
- Wheel scrolling, right clicks closed with Esc, middle clicks and clicks below the rows change
  nothing.
- A rename by another window drops a renamed pick and the anchor (`Gestures.give("rename")`); the
  cursor stays on its row under the new name.
- The undo depth grows by one with each move that changes the order and with each rename through
  the document API, up to LibreOffice's limit, and shrinks by one with Undo; nothing else changes
  it. In the pinned lab, `XNamed.setName` on a sheet recorded one undo action each time (#376).
"""

from collections.abc import Sequence

from sheet_manager.reorder import Action, Sheet, target_order

SHIFT, MOD1 = 1, 2  # com.sun.star.awt.KeyModifier, as in tests/unit/list_peer.py.
# How many actions LibreOffice keeps for undo: the default `Office.Common/Undo/Steps`, which the
# walk's private profiles keep. Beyond it, a new action drops the oldest.
UNDO_STEPS = 100


class Model:
    def __init__(self, order: Sequence[str], active: str, depth: int = 0) -> None:
        self.order = list(order)
        self.picked: set[str] = set()
        self.cursor = self.order[0]
        self.anchor: str | None = None
        self.active = active
        # Only consecutive list moves are eligible. A rename or mismatch clears this stack.
        self.undo: list[list[str]] = []
        self.depth = depth  # The document's undo depth.

    # Reading

    def row(self, name: str) -> int:
        return self.order.index(name)

    def picks(self) -> list[str]:
        return [name for name in self.order if name in self.picked]

    def state(self) -> dict[str, object]:
        return {
            "picks": self.picks(),
            "cursor": self.cursor,
            "anchor": self.anchor,
            "active": self.active,
            "undo_steps": self.depth,
        }

    def can_undo(self) -> bool:
        return bool(self.undo)

    def target(self, action: Action, gap: int | None = None) -> list[str]:
        return list(target_order([Sheet(name) for name in self.order], self.picks(), action, gap))

    # Gestures

    def click(self, at: int, modifiers: int) -> None:
        """A click on row `at` with `modifiers`, or a key that resolved to that row."""
        if modifiers & SHIFT:
            if self.anchor is None:
                self.anchor = self.cursor
            first, last = sorted((self.row(self.anchor), at))
            ranged = set(self.order[first : last + 1])
            self.picked = self.picked | ranged if modifiers & MOD1 else ranged
        else:
            name = self.order[at]
            self.anchor = name
            self.picked = self.picked ^ {name} if modifiers & MOD1 else {name}
        self.cursor = self.order[at]

    def double(self, at: int) -> None:
        self.click(at, 0)
        self.active = self.order[at]

    def key(self, code: str, modifiers: int) -> None:
        if code == "a":  # Ctrl+A
            self.picked = set(self.order)
            return
        if code == "space":  # Ctrl+Space
            self.click(self.row(self.cursor), MOD1)
            return
        cursor = self.row(self.cursor)
        at = {"Up": cursor - 1, "Down": cursor + 1, "Home": 0, "End": len(self.order) - 1}[code]
        at = max(0, min(len(self.order) - 1, at))
        if modifiers == MOD1:
            self.cursor = self.anchor = self.order[at]
            return
        self.click(at, modifiers)

    def press_drag(self, at: int) -> None:
        """The press that starts a drag: picks stay when the row is picked."""
        name = self.order[at]
        if name in self.picked:
            self.cursor = self.anchor = name
        else:
            self.click(at, 0)

    def move(self, action: Action, gap: int | None = None) -> bool:
        """Apply a move; True if it changed the order (one undo step)."""
        before = self.order
        target = self.target(action, gap)
        if target == before:
            return False
        self.order = target
        self.undo.append(before)
        self.recorded()
        return True

    def undo_move(self) -> None:
        self.order = self.undo.pop()
        self.depth -= 1

    def recorded(self) -> None:
        """The document recorded one more undo action."""
        self.depth = min(UNDO_STEPS, self.depth + 1)

    def rename(self, at: int, new: str) -> None:
        old = self.order[at]
        self.order[at] = new
        if old in self.picked:
            self.picked.discard(old)
            self.anchor = None
        if self.cursor == old:
            self.cursor = new
        if self.anchor == old:
            self.anchor = new
        if self.active == old:
            self.active = new
        self.undo.clear()
        self.recorded()

    def resync(self, order: Sequence[str], active: str, depth: int) -> None:
        """After a mismatch: take the document's order, view and undo depth as the baseline."""
        self.order = list(order)
        self.active = active
        self.depth = depth
        self.picked &= set(order)
        if self.cursor not in order:
            self.cursor = order[0]
        if self.anchor not in order:
            self.anchor = None
        self.undo.clear()

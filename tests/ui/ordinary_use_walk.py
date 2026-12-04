"""A random walk of ordinary sheet-list input, compared with `ordinary_use_model.Model`.

Run via `tools/linux_integration.py --ordinary-use` in the private Xvfb lab. Observe only
public UNO and send gestures through the shared XTEST and workbook helpers. Keep the candidate
cases, their seeds and the pacing fixed, so that candidates stay comparable. A fixed seed replays
the same inputs only until the product or the list's geometry first differs from the run it is
compared with: each draw depends on the model's picks and the rows the list shows.

After every step the walk compares the picks, the sheet order, the rows shown, the viewed sheet,
Calc's selected tabs, the notice, dialogs, the list's focus and the undo depth with the model. A
right click must open a menu that Esc closes, a wheel turn must scroll the list its way unless it
is already at that end, and a move button's enabled state must match the model. Just before the
next input, and once more after the final step, it compares the quick observation again: a change
that comes after a step's check counts against that step. The keyboard cursor has no public
observation and is not compared.

A mismatch retains the input, the expected and observed state with both orders and the rows, the
recent inputs and a uniquely named screenshot, then attempts a reset so later steps still provide
evidence. A reset accepts and logs the current sheet order, view and undo depth; the independent
final cell check still uses the fixture.
"""

import argparse
import json
import random
import sys
import time
import traceback
from pathlib import Path
from typing import IO, Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "tests" / "integration"), str(ROOT / "src")]

import sheet_list_view as view  # noqa: E402
from lab import LIGHT_THEME_SETTINGS, Lab, configure_desktop_opener  # noqa: E402
from ordinary_use_model import MOD1, SHIFT, Model  # noqa: E402
from run import office_session  # noqa: E402
from teardown import note_progress, stalled_callbacks  # noqa: E402
from workbook import NATO, Workbook, native_dialog  # noqa: E402
from xinput import MIDDLE, RIGHT  # noqa: E402

from sheet_manager.reorder import Action  # noqa: E402

MODS = {0: (), MOD1: ("Control_L",), SHIFT: ("Shift_L",), MOD1 | SHIFT: ("Control_L", "Shift_L")}
CLICK_MODS = ([0, MOD1, SHIFT, MOD1 | SHIFT], [45, 25, 22, 8])
KINDS = [
    ("click", 30),
    ("gutter", 8),
    ("below", 2),
    ("double", 4),
    ("right", 3),
    ("middle", 2),
    ("key", 14),
    ("drag", 9),
    ("button", 6),
    ("shortcut", 6),
    ("undo", 4),
    ("rename", 3),
    ("wheel", 4),
]
KEYS = [
    (("Up", 0), 3),
    (("Down", 0), 3),
    (("Up", SHIFT), 2),
    (("Down", SHIFT), 2),
    (("Up", MOD1), 1.5),
    (("Down", MOD1), 1.5),
    (("Up", MOD1 | SHIFT), 1),
    (("Down", MOD1 | SHIFT), 1),
    (("Home", 0), 1),
    (("End", SHIFT), 0.7),
    (("space", MOD1), 1.5),
    (("a", MOD1), 0.7),
]
SHORTCUTS: list[tuple[tuple[str, Action], int]] = [
    (("Up", "up"), 3),
    (("Down", "down"), 3),
    (("Home", "top"), 1),
    (("End", "bottom"), 1),
]
GUTTER_X = (5, 8, 12, 16, 18)

# Where a drop lands in its target row, as a fraction of the row's height. `gap_at` in
# `sheet_list.SheetListGeometry` takes the gap above a row for a point above the row's midpoint
# and the gap below it otherwise, so a quarter row from the midpoint lands on the intended gap
# even when the pointer is a few pixels off.
DROP_FRACTIONS = (0.25, 0.75)
# How far a drag first moves straight down from its press, as `drag_checks.drag` does on both
# backends: the drag starts on its source row before the pointer heads for the target.
DRAG_START = 12
# The rows a drag keeps shown beyond its source and its target. The list scrolls a drag held
# within max(8, row height) pixels of its top or bottom edge (`uno_list`); a margin of three rows
# keeps the whole glide out of that band, except at the list's own ends, where it cannot scroll.
DRAG_MARGIN = 3
# The narrowest area below the last row that the walk clicks in. Its click lands in the middle,
# at least three pixels from the last row and from the list's bottom edge. A list with less space
# gets no such clicks: the case's results record that they were skipped.
BELOW_MIN_GAP = 6
# How long a step's result may take to show. At 1,000 sheets the list's refresh waits several
# times as long as the previous one took (`refresh_schedule`), so its rows lag the document by
# seconds.
SETTLE_SECONDS = 10
LARGE_SETTLE_SECONDS = 30
# A reset waits this long for the selection notice, which disappears after ten seconds
# (`uno_status`).
NOTICE_SECONDS = 16
# How long a right click's menu may take to appear. `menu_checks` finds it after 0.8 seconds.
MENU_SECONDS = 3
# The quiet time after the final step before the last comparison, in which a late change can show.
FINAL_QUIET_SECONDS = 1


def sheet_names(count: int) -> list[str]:
    return NATO[:count] + [f"Sheet {n}" for n in range(len(NATO) + 1, count + 1)]


def wheel_scrolled(down: bool, before: int, after: int, last: int) -> bool:
    """Whether the first row shown moved the way the wheel turned, unless already at that end.

    `last` is the first row shown at the end of the list. A list that scrolls one row further
    than that still passes.
    """
    if down:
        return after > before or (before >= last and after >= before)
    return after < before or before == after == 0


class Walk:
    def __init__(self, lab: Lab, book: Workbook, log: IO[str], seed: int, sheets: int) -> None:
        self.lab, self.book, self.log = lab, book, log
        self.tree, self.context = book.tree, lab.context
        self.rng = random.Random(seed)
        self.count = sheets
        self.model = Model(book.order(), book.active(), len(book.undo_titles()))
        self.notice = view.footer_text(book.panel, "Why the sheet list")
        self.timeout = SETTLE_SECONDS if sheets <= 100 else LARGE_SETTLE_SECONDS
        self.steps = 0
        self.renames = 0
        self.drawn = {kind: 0 for kind, _ in KINDS}
        self.mismatches: list[dict[str, Any]] = []
        self.recent_inputs: list[dict[str, Any]] = []
        self.width = self.tree.getOutputSize().Width
        self.below_gap, self.last_first = self.measure_end()

    # Geometry

    def rect(self, row):
        return view.row_rect(self.tree, row, scroll=False)

    def visible(self, row: int) -> bool:
        rect = self.rect(row)
        height = self.tree.getOutputSize().Height
        return rect.Y >= 0 and rect.Y + rect.Height <= height

    def show(self, row):
        """Scroll `row` into view if it is not; True if the view scrolled."""
        if self.visible(row):
            return False
        self.book.show_row(row)
        # Let the scrolled list repaint and run its posted work before points are read from it.
        time.sleep(0.3)
        view.on_main_thread(self.context, lambda: None)
        time.sleep(0.3)
        return True

    def show_with_margin(self, row):
        scrolled = False
        for other in (max(0, row - DRAG_MARGIN), min(self.count - 1, row + DRAG_MARGIN), row):
            scrolled = self.show(other) or scrolled
        return scrolled

    def measure_end(self):
        """The pixels below the last row, and the first row shown, when scrolled to the end."""
        self.show(self.count - 1)
        rect = self.rect(self.count - 1)
        gap = self.tree.getOutputSize().Height - (rect.Y + rect.Height)
        last_first = self.book.first_visible()
        self.show(0)
        return gap, last_first

    def point(self, row, x, fraction):
        rect = self.rect(row)
        return x, rect.Y + int(rect.Height * fraction)

    # Drawing an input

    def pick_row(self):
        if self.rng.random() < 0.7:
            row = self.model.row(self.model.cursor) + self.rng.randint(-12, 12)
            return max(0, min(self.count - 1, row))
        return self.rng.randrange(self.count)

    def label_x(self):
        return self.rng.randint(28, max(40, min(self.width - 30, 200)))

    def draw(self) -> dict[str, Any]:
        model = self.model
        eligible = {
            "below": self.below_gap >= BELOW_MIN_GAP,
            "drag": bool(model.picked),
            "button": bool(model.picked),
            "shortcut": bool(model.picked),
            "undo": model.can_undo(),
        }
        kinds = [(kind, weight) for kind, weight in KINDS if eligible.get(kind, True)]
        kind = self.rng.choices([k for k, _ in kinds], [w for _, w in kinds])[0]
        rng = self.rng
        if kind in ("click", "gutter"):
            mods = rng.choices(*CLICK_MODS)[0]
            x = self.label_x() if kind == "click" else rng.choice(GUTTER_X)
            return {
                "kind": kind,
                "row": self.pick_row(),
                "mods": mods,
                "x": x,
                "frac": round(rng.uniform(0.3, 0.7), 2),
            }
        if kind == "below":
            return {"kind": kind, "mods": rng.choices(*CLICK_MODS)[0], "x": self.label_x()}
        if kind in ("double", "right", "middle"):
            return {
                "kind": kind,
                "row": self.pick_row(),
                "x": self.label_x(),
                "frac": round(rng.uniform(0.3, 0.7), 2),
            }
        if kind == "key":
            code, mods = rng.choices([k for k, _ in KEYS], [w for _, w in KEYS])[0]
            return {"kind": kind, "key": code, "mods": mods}
        if kind == "drag":
            rows = sorted(model.row(name) for name in model.picked)
            source = rng.choice(rows)
            how = rng.choice(["on_source", "cancel", "drop"])
            if how == "on_source":
                target, fraction = source, rng.choice(DROP_FRACTIONS)
            elif how == "cancel":
                target, fraction = source + rng.choice([-1, 1]) * rng.randint(2, 6), 0.5
            else:
                target = source + rng.choice([-1, 1]) * rng.randint(1, 8)
                fraction = rng.choice(DROP_FRACTIONS)
            target = max(0, min(self.count - 1, target))
            return {
                "kind": kind,
                "how": how,
                "row": source,
                "target": target,
                "frac": fraction,
                "x": self.label_x(),
            }
        if kind == "button":
            return {"kind": kind, "action": rng.choice(["top", "up", "down", "bottom"])}
        if kind == "shortcut":
            key, action = rng.choices([k for k, _ in SHORTCUTS], [w for _, w in SHORTCUTS])[0]
            return {"kind": kind, "key": key, "action": action}
        if kind == "undo":
            return {"kind": kind}
        if kind == "rename":
            if model.picked and rng.random() < 0.5:
                row = model.row(rng.choice(sorted(model.picked)))
            else:
                row = self.pick_row()
            return {"kind": kind, "row": row}
        return {"kind": "wheel", "down": rng.random() < 0.5, "ticks": rng.randint(1, 4)}

    # Performing an input, and what the model expects of it

    def perform(self, step: dict[str, Any]) -> dict[str, Any]:
        """Give the input with real input; update the model; return notes for the log."""
        book, model, kind = self.book, self.model, step["kind"]
        pointer = book.pointer
        notes: dict[str, Any] = {}
        if "row" in step:
            step["name"] = model.order[step["row"]]
        if kind in ("click", "gutter", "double", "right", "middle"):
            notes["scrolled"] = self.show(step["row"])
            x, y = self.point(step["row"], min(step["x"], self.width - 10), step["frac"])
        else:
            x, y = 0, 0
        if kind in ("click", "gutter"):
            pointer.click(x, y, modifiers=MODS[step["mods"]])
            model.click(step["row"], step["mods"])
        elif kind == "below":
            notes["scrolled"] = self.show(self.count - 1)
            rect = self.rect(self.count - 1)
            gap = self.tree.getOutputSize().Height - (rect.Y + rect.Height)
            if gap < BELOW_MIN_GAP:
                raise AssertionError(f"The measured area below the list shrank to {gap} pixels")
            notes["gap"] = gap
            pointer.click(
                min(step["x"], self.width - 10),
                rect.Y + rect.Height + gap // 2,
                modifiers=MODS[step["mods"]],
            )
        elif kind == "double":
            pointer.double_click(x, y)
            model.double(step["row"])
        elif kind == "right":
            before = self.lab.input.popup_windows()
            pointer.click(x, y, button=RIGHT, pause=0.2)
            notes["menu_opened"] = self.menu_opened(before)
            self.lab.input.tap("Escape", pause=0.5)
            notes["menu_left_open"] = bool(self.lab.input.popup_windows() - before)
        elif kind == "middle":
            pointer.click(x, y, button=MIDDLE)
        elif kind == "key":
            notes["focus_before"] = bool(self.tree.hasFocus())
            self.lab.input.tap(step["key"], MODS[step["mods"]], pause=0.6)
            model.key(step["key"], step["mods"])
        elif kind == "drag":
            notes.update(self.drag(step))
        elif kind == "button":
            notes.update(self.button(step))
        elif kind == "shortcut":
            notes["focus_before"] = bool(self.tree.hasFocus())
            notes["moved"] = model.move(step["action"])
            self.lab.input.tap(step["key"], ("Alt_L",), pause=0.6)
        elif kind == "undo":
            notes["focus_before"] = bool(self.tree.hasFocus())
            self.lab.input.tap("z", ("Control_L",), pause=0.6)
            model.undo_move()
        elif kind == "rename":
            self.renames += 1
            old = model.order[step["row"]]
            base = old.split(" ~")[0]
            new = f"{base} ~{self.renames}"
            step["new"] = new
            book.document.getSheets().getByIndex(step["row"]).setName(new)
            model.rename(step["row"], new)
            time.sleep(0.3)  # A person's pause; `settle` then waits for the new name's row.
        elif kind == "wheel":
            first = book.first_visible()
            rows = max(1, self.tree.getOutputSize().Height // max(1, self.rect(0).Height))
            row = min(self.count - 1, first + rows // 2)
            x, y = self.point(row, 60, 0.5)
            pointer.wheel(x, y, down=step["down"], ticks=step["ticks"])
            notes["first_visible"] = [first]  # `step` adds the row shown once the list settles.
        else:
            raise ValueError(kind)
        return notes

    def menu_opened(self, before):
        """Whether a popup beyond `before` appears within MENU_SECONDS."""
        deadline = time.monotonic() + MENU_SECONDS
        while not self.lab.input.popup_windows() - before:
            if time.monotonic() > deadline:
                return False
            time.sleep(0.1)
        return True

    def drag(self, step: dict[str, Any]) -> dict[str, Any]:
        model, pointer = self.model, self.book.pointer
        source, target = step["row"], step["target"]
        notes: dict[str, Any] = {"scrolled": self.show_with_margin(target)}
        notes["scrolled"] = self.show_with_margin(source) or notes["scrolled"]
        if not (self.visible(source) and self.visible(target)):
            raise AssertionError(f"Drag source {source} and target {target} are not both visible")
        x = min(step["x"], self.width - 10)
        start = self.point(source, x, 0.5)
        started = (start[0], start[1] + DRAG_START)
        end = self.point(target, x, step["frac"])
        notes["points"] = [start, end]
        pointer.press(*start)
        try:
            pointer.glide(start, started)
            pointer.glide(started, end)
            time.sleep(0.4)  # A hand's pause over the target, so the list has seen the move.
            if step["how"] == "cancel":
                self.lab.input.tap("Escape", pause=0.3)
        finally:
            pointer.release()
        # `settle` returns once the state matches, at once for a drag that should change nothing,
        # so the release's own work runs first.
        time.sleep(1.0)
        model.press_drag(source)
        if step["how"] != "cancel":
            gap = target + (1 if step["frac"] >= 0.5 else 0)
            notes["gap"] = gap
            notes["moved"] = model.move("drop", gap)
        return notes

    def button(self, step: dict[str, Any]) -> dict[str, Any]:
        model, book = self.model, self.book
        buttons = view.move_buttons(book.panel)
        control = buttons[step["action"].capitalize()]
        expected = bool(model.picked) and model.target(step["action"]) != model.order
        # The buttons follow the picks in posted work; judge them once that has had its time.
        deadline = time.monotonic() + 3
        while bool(control.isEnabled()) != expected and time.monotonic() < deadline:
            time.sleep(0.1)
        notes = {"enabled": bool(control.isEnabled()), "enabled_expected": expected}
        book.click_control(control)
        notes["moved"] = model.move(step["action"])
        return notes

    # Observing and comparing

    def observe(self, full):
        book = self.book
        seen: dict[str, Any] = {
            "picks": book.selection(),
            "order": book.order(),
            "notice": self.notice.getText(),
            "active": book.active(),
            "undo_steps": len(book.undo_titles()),
        }
        if full:
            seen["tree"] = view.names(self.tree)
            seen["tabs"] = book.calc_tabs()
            seen["dialog"] = bool(native_dialog(book))
            seen["focus"] = bool(self.tree.hasFocus())
        return seen

    def differences(self, seen, full):
        model = self.model
        wrong = []
        if seen["picks"] != model.picks():
            wrong.append("picks")
        if seen["order"] != model.order:
            wrong.append("order")
        if seen["notice"]:
            wrong.append("notice")
        if seen["active"] != model.active:
            wrong.append("active")
        if seen["undo_steps"] != model.depth:
            wrong.append("undo_steps")
        if full:
            if seen["tree"] != model.order:
                wrong.append("tree_rows")
            if seen["tabs"] != [model.active]:
                wrong.append("tabs")
            if seen["dialog"]:
                wrong.append("dialog")
            if not seen["focus"]:  # The inputs all go to the list, and a move returns focus.
                wrong.append("focus")
        return wrong

    def judged(self, item, notes):
        """The step's own observations that disagree with what its input means."""
        wrong = []
        if item["kind"] == "button" and notes["enabled"] != notes["enabled_expected"]:
            wrong.append("button_enabled")
        if item["kind"] == "right" and not notes["menu_opened"]:
            wrong.append("menu_not_opened")
        if notes.get("menu_left_open"):
            wrong.append("menu_left_open")
        if item["kind"] == "wheel":
            before, after = notes["first_visible"]
            if not wheel_scrolled(item["down"], before, after, self.last_first):
                wrong.append("wheel")
        return wrong

    def settle(self, rows=False):
        """Wait for the list's work, then a quiet half second; the full observation.

        With `rows`, after a rename or a move, the wait includes the list's refresh showing the
        rows: at 1,000 sheets the document changes at once and the rate-limited refresh later.
        """
        view.on_main_thread(self.context, lambda: None)
        deadline = time.monotonic() + self.timeout
        while True:
            seen = self.observe(False)
            done = not self.differences(seen, False)
            if done and rows:
                done = view.names(self.tree) == self.model.order
            if done or time.monotonic() > deadline:
                break
            time.sleep(0.15)
        time.sleep(0.5)
        view.on_main_thread(self.context, lambda: None)
        return self.observe(True)

    def record(self, entry: dict[str, Any]) -> None:
        self.log.write(json.dumps(entry) + "\n")
        self.log.flush()

    # The walk

    def start(self):
        """Pick the first row with a plain click: the walk's start and its reset state."""
        self.show(0)
        x, y = self.point(0, 60, 0.5)
        self.book.pointer.click(x, y)
        self.model.click(0, 0)
        seen = self.settle()
        wrong = self.differences(seen, True)
        self.record(
            {"step": "start", "expected": self.model.state(), "seen": brief(seen), "wrong": wrong}
        )
        return not wrong

    def step(self, index: int) -> bool:
        note_progress()
        started = time.monotonic()
        if not self.check_late(index - 1):
            return False
        item = self.draw()
        self.drawn[item["kind"]] += 1
        try:
            notes = self.perform(item)
        except Exception:
            self.record({"step": index, "input": item, "error": traceback.format_exc()})
            raise
        seen = self.settle(rows=bool(notes.get("moved")) or item["kind"] in ("rename", "undo"))
        if item["kind"] == "wheel":
            notes["first_visible"].append(self.book.first_visible())
        wrong = self.differences(seen, True) + self.judged(item, notes)
        entry = {
            "step": index,
            "input": item,
            "notes": notes,
            "expected": self.model.state(),
            "seen": brief(seen),
            "wrong": wrong,
            "seconds": round(time.monotonic() - started, 2),
        }
        if notes.get("moved") or item["kind"] in ("undo", "rename") or wrong:
            entry["expected_order"] = self.model.order
            entry["seen_order"] = seen["order"]
            if seen["tree"] != seen["order"]:
                entry["seen_tree"] = seen["tree"]
        self.record(entry)
        self.recent_inputs.append(item)
        if len(self.recent_inputs) > 12:
            self.recent_inputs.pop(0)
        self.steps = index
        if wrong:
            self.mismatch(f"step-{index:04d}", index, item, seen, wrong, notes)
            return self.reset(f"after-{index}")
        return True

    def check_late(self, after: int, reset: bool = True) -> bool:
        """Compare the quick observation again, before the next input or after the final step.

        A change that came after step `after`'s check (0 for the start) counts against that step:
        it is logged and kept as a mismatch, and with `reset` a reset follows. Returns False only
        when that reset fails.
        """
        seen = self.observe(False)
        wrong = self.differences(seen, False)
        if not wrong:
            return True
        item = {"kind": "late", "after_step": after}
        self.record(
            {
                "step": f"late-after-{after}",
                "expected": self.model.state(),
                "seen": brief(seen),
                "wrong": wrong,
                "expected_order": self.model.order,
                "seen_order": seen["order"],
            }
        )
        self.mismatch(f"late-after-{after:04d}", after, item, seen, wrong, {})
        return not reset or self.reset(f"late-after-{after}")

    def mismatch(self, label, index, item, seen, wrong, notes):
        name = f"mismatch-{len(self.mismatches) + 1:03d}-{label}"
        evidence = {
            "step": index,
            "input": item,
            "wrong": wrong,
            "expected": self.model.state(),
            "seen": brief(seen),
            "expected_order": list(self.model.order),
            "seen_order": seen["order"],
            "notes": notes,
            "last_steps": self.recent_inputs[:],
        }
        if "tree" in seen:
            evidence["seen_tree"] = seen["tree"]
        try:
            self.lab.screenshot(name)
            evidence["screenshot"] = f"{name}.png"
        except Exception:
            evidence["screenshot_error"] = traceback.format_exc()
        self.mismatches.append(evidence)
        print(f"MISMATCH {label}: {wrong} after {item}", flush=True)

    def reset(self, label):
        """Clear the input and the notice, accept the document's state, click the first row."""
        lab = self.lab
        lab.input.release_held()
        lab.input.tap("Escape", pause=0.4)
        if native_dialog(self.book):
            name = f"dialog-{label}"
            lab.screenshot(name)
            self.record({"step": f"reset-{label}", "ok": False, "dialog": f"{name}.png"})
            print(f"A dialog stayed open at the reset {label}; ending the run", flush=True)
            return False
        deadline = time.monotonic() + NOTICE_SECONDS
        while self.notice.getText() and time.monotonic() < deadline:
            time.sleep(0.3)
        book = self.book
        order, active, depth = book.order(), book.active(), len(book.undo_titles())
        self.model.resync(order, active, depth)
        ok = self.start()
        accepted = {"order": order, "active": active, "undo_steps": depth}
        self.record({"step": f"reset-{label}", "ok": ok, "accepted": accepted})
        if not ok:
            print(f"The reset {label} failed; ending the run", flush=True)
        return ok


def brief(seen):
    """The observation without the long lists, which the step logs separately."""
    return {key: value for key, value in seen.items() if key not in ("order", "tree")}


# Keep the release measurement comparable with #360.
CASES = (
    ("gtk3", 60, 71, 200),
    ("gtk3", 60, 72, 200),
    ("gen", 60, 73, 200),
    ("gtk3", 1000, 74, 150),
)


def check_cells(book: Workbook) -> list[str]:
    """The first fixture sheet has text at A1, even if the walk renamed or moved it."""
    unexpected: list[str] = []
    markers: list[str] = []
    sheets = book.document.getSheets()
    for index in range(sheets.getCount()):
        sheet = sheets.getByIndex(index)
        cursor = sheet.createCursor()
        cursor.gotoEndOfUsedArea(False)
        address = cursor.getRangeAddress()
        formula = sheet.getCellByPosition(0, 0).getFormula()
        name = str(sheet.getName())
        if formula == "keep":
            markers.append(name)
        if (address.EndColumn, address.EndRow) != (0, 0) or formula not in ("", "keep"):
            unexpected.append(f"Unexpected content on {name}")
    expected = [name for name in book.order() if name.split(" ~", 1)[0] == NATO[0]]
    if len(expected) != 1 or markers != expected:
        unexpected.append(f"Expected the fixture marker on {expected}, found it on {markers}")
    return unexpected


def write_json(path: Path, record: dict[str, Any]) -> None:
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def walk(
    lab: Lab, output: Path, seed: int, sheets: int, steps: int, result: dict[str, Any]
) -> bool:
    started = time.monotonic()
    book = Workbook(lab, f"walk-{sheets}", sheet_names(sheets))
    result["workbook_seconds"] = round(time.monotonic() - started, 1)
    result["calibrations"] = lab.calibrations
    lab.screenshot("panel")
    with (output / "steps.jsonl").open("w", encoding="utf-8", buffering=1) as log:
        walker = Walk(lab, book, log, seed, sheets)
        result["tree_width"] = walker.width
        result["below_gap"] = walker.below_gap
        result["below_clicks_skipped"] = walker.below_gap < BELOW_MIN_GAP
        if result["below_clicks_skipped"]:
            print(f"Seed {seed}: no clicks below the rows, {walker.below_gap} pixels", flush=True)
        result["inputs"] = walker.drawn  # Both filled in place.
        result["mismatches"] = walker.mismatches
        walk_started = time.monotonic()
        try:
            if not walker.start():
                result["start_failed"] = True
                return False
            for index in range(1, steps + 1):
                if not walker.step(index) or stalled_callbacks():
                    result["ended_early"] = index
                    break
                if index % 10 == 0:
                    write_json(output / "result.json", result | {"steps_completed": walker.steps})
                    count = len(walker.mismatches)
                    print(f"Seed {seed}, step {index}: {count} mismatches", flush=True)
            if stalled_callbacks():
                return False
            if walker.steps == steps:
                time.sleep(FINAL_QUIET_SECONDS)
                walker.check_late(steps, reset=False)
            lab.screenshot("end")
            result["content_errors"] = check_cells(book)
            return walker.steps == steps and not walker.mismatches and not result["content_errors"]
        finally:
            result["steps_completed"] = walker.steps
            result["walk_seconds"] = round(time.monotonic() - walk_started, 1)
            write_json(output / "result.json", result)
            if not stalled_callbacks():
                book.close()


def summary(result: dict[str, Any], evidence: str) -> dict[str, Any]:
    """A case's line in `walk-results.json`: whether it passed and each reason it did not."""
    mismatches = result.get("mismatches", [])
    if "session_error" not in result:
        office = None
    else:  # The session records install and startup failures; later ones end it.
        office = result.get("failure_stage") or (
            "shutdown" if "office_exit_code" in result else "session"
        )
    return {
        **{key: result[key] for key in ("vcl", "sheets", "seed", "steps_planned", "pass")},
        "steps_completed": result.get("steps_completed", 0),
        "mismatches": len(mismatches),
        "mismatched": sorted({name for mismatch in mismatches for name in mismatch["wrong"]}),
        # None when the walk ended before the final cell check.
        "cell_changes": result.get("content_errors"),
        "extension_errors": result["extension_errors"],
        "walk_error": "error" in result,
        "office_failure": office,
        "inputs": result.get("inputs", {}),
        "below_clicks_skipped": result.get("below_clicks_skipped"),
        "evidence": evidence,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--program", type=Path, required=True)
    parser.add_argument("--oxt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    output = Path(arguments.output).resolve()
    cases: list[dict[str, Any]] = []
    for vcl, sheets, seed, steps in CASES:
        case_output = output / f"{vcl}-{sheets}-seed-{seed}"
        case_output.mkdir(parents=True)
        configure_desktop_opener(case_output)
        result: dict[str, Any] = {
            "vcl": vcl,
            "sheets": sheets,
            "seed": seed,
            "steps_planned": steps,
        }
        passed = False
        try:
            with office_session(
                arguments.program.resolve(),
                arguments.oxt.resolve(),
                case_output,
                result,
                headless=False,
                vcl=vcl,
                settings=LIGHT_THEME_SETTINGS,
                startup_attempts=1,
            ) as (context, desktop, directory):
                try:
                    lab = Lab(context, desktop, directory, case_output)
                    passed = walk(lab, case_output, seed, sheets, steps, result)
                except Exception:
                    # Preserve the PyUNO traceback before office_session shuts down.
                    result["error"] = traceback.format_exc()
        except Exception:
            result["session_error"] = traceback.format_exc()
        logs = "".join(
            path.read_text("utf-8", "replace") for path in case_output.glob("soffice-*.log")
        )
        result["extension_errors"] = logs.count("Sheet Manager: ")
        result["pass"] = passed and not result["extension_errors"] and "session_error" not in result
        write_json(case_output / "result.json", result)
        for key in ("error", "session_error"):
            if key in result:
                print(result[key], file=sys.stderr)
        cases.append(summary(result, case_output.name))
        write_json(output / "walk-results.json", {"cases": cases})
    print(json.dumps(cases, indent=2), flush=True)
    return int(not all(case["pass"] for case in cases))


if __name__ == "__main__":
    raise SystemExit(main())

"""Dragging rows to move sheets, a drop in place, Escape during a drag, autoscroll and the wheel.

`drag` presses on a row, glides 12 pixels down and then to a fraction of the target row, and
releases, all with real pointer input. A drop is one undo step that keeps the view and the picks;
a drop in place or a cancelled drag changes nothing, also a quick, short one of a thousand picks.
The list scrolls while a drag is held at its bottom edge, and with the wheel.
"""

import time

import sheet_list_view as view
from workbook import MOVES, NAMES, PressProbe, Workbook, wait_until
from xinput import RIGHT

from sheet_manager.reorder import Sheet, target_order
from sheet_manager.uno_calc import select_tabs


def drag(
    book,
    source,
    target,
    fraction,
    *,
    hold=0.0,
    cancel=False,
    shot=None,
    modifiers=(),
    keep=False,
    during=(),
):
    """Press on `source` with `modifiers` held, as a Ctrl+press, glide 12 pixels down, which makes
    the drag gesture, and on to `target`. The modifiers are released after the press unless `keep`
    holds them through the drop; `during` keys go down after the gesture and stay down through the
    drop. Ctrl held at the drop asks for a copy and Ctrl+Shift for a link (#398)."""
    start = book.point(source)
    end = book.point(target, fraction)
    held = []
    try:
        for modifier in modifiers:
            book.lab.input.key(modifier, True)
            held.append(modifier)
        try:
            book.pointer.press(*start)
            time.sleep(0.1 if modifiers else 0)
        finally:
            if not keep:
                for modifier in reversed(held):
                    book.lab.input.key(modifier, False)
                held.clear()
        book.pointer.glide(start, (start[0], start[1] + 12))
        for key in during:
            book.lab.input.key(key, True)
            held.append(key)
        book.pointer.glide((start[0], start[1] + 12), end)
        time.sleep(0.4 + hold)
        if shot:
            book.lab.screenshot(shot)
        if cancel:
            book.lab.input.tap("Escape", pause=0.3)
        book.pointer.release()
    finally:
        for key in reversed(held):
            book.lab.input.key(key, False)
    time.sleep(1.0)


def pick(book, rows):
    """Pick exactly these rows: a click on the first, then a Ctrl+click on each other one."""
    book.click(rows[0])
    for row in rows[1:]:
        book.click(row, modifiers=("Control_L",))
    names = [NAMES[row] for row in sorted(rows)]
    wait_until(lambda: book.selection() == names, f"{names} picked")
    return names


def drag_moves(book, source, target, picked, case, **keys):
    """Drag from `source` to the gap above `target`, with `drag`'s `keys`, and check that exactly
    `picked` moved there, as one undo step that keeps them picked; then undo it."""
    before, undo_before = book.order(), book.undo_titles()
    expected = list(target_order([Sheet(name) for name in before], picked, "drop", target))
    drag(book, source, target, 0.25, shot=f"drag-pressed-{case}", **keys)
    try:
        wait_until(lambda: book.order() != before, f"{case}: the drop to move the sheets")
    except AssertionError as error:
        error.add_note(f"{case}: nothing moved; the list shows {book.selection()}")
        raise
    after, undo_after = book.order(), book.undo_titles()
    evidence = {
        "source": source,
        "picked": picked,
        "moved": [name for name in after if after.index(name) != before.index(name)][:8],
        "as_expected": after == expected,
        "undo_added": undo_after[: len(undo_after) - len(undo_before)],
    }
    assert after == expected, (case, evidence, after[:20], expected[:20])
    assert evidence["undo_added"] == ["Move Sheets"], (case, evidence)
    wait_until(lambda: book.selection() == picked, f"{case}: the moved rows to stay picked")
    book.document.getUndoManager().undo()
    wait_until(lambda: book.order() == before, f"{case}: one undo to restore the order")
    return evidence


def check_drags_carry_the_pressed_sheet(book):
    """A drag starts only if the sheet under its press is among the picks, and carries them (#335).

    VCL reports the press's own position as the drag gesture's origin, and the list maps it to a
    row as it maps presses. A drag from an unpicked row moves that sheet alone; a drag of three
    separate picks moves them all from each of them; both also with the list scrolled. A Ctrl+press
    that deselects the middle one of three adjacent picks, dragged with Ctrl released, starts no
    drag, and nothing moves, where `main` moved the other two. An
    origin mapped to another row would refuse the first drags, or start the last one from a
    neighbouring pick.
    """
    evidence = {}
    pick(book, [2])
    evidence["one_unpicked"] = drag_moves(book, 7, 12, [NAMES[7]], "one_unpicked")
    for source in (3, 6, 10):
        picked = pick(book, [3, 6, 10])
        evidence[f"three_from_{source}"] = drag_moves(book, source, 14, picked, f"from_{source}")
    book.show_row(70)
    time.sleep(0.4)
    first = book.first_visible()
    assert first > 0, "the list did not scroll"
    evidence["scrolled_first_visible"] = first
    pick(book, [first + 1])
    evidence["scrolled_one"] = drag_moves(
        book, first + 4, first + 8, [NAMES[first + 4]], "scrolled_one"
    )
    picked = pick(book, [first + 2, first + 5])
    evidence["scrolled_two"] = drag_moves(book, first + 5, first + 9, picked, "scrolled_two")
    book.show_row(0)
    time.sleep(0.4)
    pick(book, [4, 5, 6])
    before, undo_before = book.order(), book.undo_titles()
    drag(book, 5, 12, 0.25, modifiers=("Control_L",), shot="drag-from-deselected")
    time.sleep(0.6)
    deselected = {
        "order_unchanged": book.order() == before,
        "undo_unchanged": book.undo_titles() == undo_before,
        "selection": book.selection(),
    }
    evidence["ctrl_press_deselected"] = deselected
    assert deselected["order_unchanged"] and deselected["undo_unchanged"], evidence
    assert deselected["selection"] == [NAMES[4], NAMES[6]], evidence
    return evidence


def check_drops_with_modifiers_held(book):
    """A drop moves the sheets its drag carried whatever modifiers are held at it (#398).

    Ctrl asks for a copy and Ctrl+Shift for a link; the list only moves. The drag offers every
    action, because gen ends a drop whose action the drag does not offer at the release, without
    the list's `drop`. Each drop is one undo step that keeps the moved sheets picked: Ctrl held
    from a Ctrl+press that added a row through its drop, and Ctrl or Ctrl+Shift pressed after the
    gesture and held through the drop. A drag that offered only a move lost these drops on gen,
    and nothing moved.
    """
    evidence = {}
    pick(book, [2, 5])
    evidence["ctrl_held_from_the_press"] = drag_moves(
        book,
        7,
        12,
        [NAMES[2], NAMES[5], NAMES[7]],
        "ctrl_held_from_the_press",
        modifiers=("Control_L",),
        keep=True,
    )
    for case, keys in {
        "ctrl_pressed_during_the_drag": ("Control_L",),
        "ctrl_shift_pressed_during_the_drag": ("Control_L", "Shift_L"),
    }.items():
        picked = pick(book, [2, 5])
        evidence[case] = drag_moves(book, 2, 10, picked, case, during=keys)
    return evidence


def check_drag_after_the_wheel_while_held(book):
    """A drag after the wheel scrolled the list under the held button starts only if the sheet now
    under the press is a pick too, and then carries every pick.

    The press's listener runs while the button is held, and then one notch of the wheel scrolls
    the rows: the point of the press, which VCL reports as the drag gesture's origin, now shows a
    later sheet. The paint of the scrolled rows holds presses until work posted then has run, and
    the drag begins after that. A later press at that pixel, after a release whose listener has
    not run yet, would give the same gesture, so the list cannot tell which of the two sheets the
    user pressed (#386's second review). With the pressed sheet alone picked, nothing moves; with
    the sheet now under the press picked too, the drag moves both, as one undo step.
    """
    evidence = {}
    source = 3
    for case in ("pressed_alone", "with_the_sheet_now_there"):
        book.show_row(0)
        time.sleep(0.4)
        first = book.first_visible()
        rows = [source] if case == "pressed_alone" else [source, source + evidence["scrolled_by"]]
        picked = pick(book, rows)
        before, undo_before = book.order(), book.undo_titles()
        start = book.point(source)
        book.pointer.press(*start)
        try:
            time.sleep(0.6)  # The press's listener runs.
            book.pointer.wheel(*start, down=True, ticks=1)
            time.sleep(0.6)  # The paint holds presses, and that hold ends.
            scrolled = book.first_visible()
            evidence.setdefault("scrolled_by", scrolled - first)
            assert scrolled - first == evidence["scrolled_by"] > 0, (first, scrolled, evidence)
            target = scrolled + 10
            end = book.point(target, 0.25)
            book.pointer.glide(start, (start[0], start[1] + 12))
            book.pointer.glide((start[0], start[1] + 12), end)
            time.sleep(0.4)
            book.lab.screenshot(f"drag-after-wheel-{case}")
        finally:
            book.pointer.release()
        time.sleep(1.0)
        expected = before
        if case != "pressed_alone":
            expected = list(target_order([Sheet(name) for name in before], picked, "drop", target))
        after, undo_after = book.order(), book.undo_titles()
        evidence[case] = {
            "picked": picked,
            "under_the_press_after_the_wheel": NAMES[source + scrolled - first],
            "moved": [name for name in after if after.index(name) != before.index(name)][:8],
            "as_expected": after == expected,
            "undo_added": undo_after[: len(undo_after) - len(undo_before)],
        }
        assert after == expected, evidence
        wanted = [] if case == "pressed_alone" else ["Move Sheets"]
        assert evidence[case]["undo_added"] == wanted, evidence
        if wanted:
            book.document.getUndoManager().undo()
            wait_until(lambda b=before: book.order() == b, "one undo to restore the order")
    book.show_row(0)  # Back to the top, where the checks that follow expect the list.
    return evidence


def check_drag_two_sheets(book, fraction, gap):
    select_tabs(book.lab.context, book.frame, [0, 2, 3])
    wait_until(lambda: book.calc_tabs() == NAMES[:1] + NAMES[2:4], "a native Calc group")
    book.click(2)
    book.click(5, modifiers=("Control_L",))
    wait_until(lambda: book.selection() == [NAMES[2], NAMES[5]], "two separate rows selected")
    before, undo_before = book.order(), book.undo_titles()
    active, tabs = book.active(), book.calc_tabs()
    sheets = [Sheet(name) for name in before]
    expected = list(target_order(sheets, [NAMES[2], NAMES[5]], "drop", gap))
    drag(book, 5, 12, fraction, shot=f"drag-gap-{gap}")
    wait_until(lambda: book.order() != before, "the drop to move the sheets")
    after, undo_after = book.order(), book.undo_titles()
    evidence = {
        "gap": gap,
        "fraction_of_row": fraction,
        "before": before[:16],
        "after": after[:16],
        "expected": expected[:16],
        "undo_added": undo_after[: len(undo_after) - len(undo_before)],
        "selection": book.selection(),
        "active": [active, book.active()],
        "calc_tabs": [tabs, book.calc_tabs()],
    }
    assert after == expected, evidence
    assert len(undo_after) == len(undo_before) + 1 and undo_after[0] == "Move Sheets", evidence
    assert book.active() == active and set(book.calc_tabs()) == set(tabs), evidence
    wait_until(lambda: book.selection() == [NAMES[2], NAMES[5]], "the moved rows to stay selected")
    book.document.getUndoManager().undo()
    wait_until(lambda: book.order() == before, "one undo to restore the order")
    evidence["undo_restored"] = True
    return evidence


def check_drop_in_place_and_escape(book):
    # Row 6 must not be the top row in view: a drag resting there autoscrolls, and the drop
    # then lands on a row that scrolled under the pointer.
    book.show_row(0)
    book.click(6)
    before, undo_before = book.order(), book.undo_titles()
    drag(book, 6, 6, 0.8)
    in_place = book.order() == before and book.undo_titles() == undo_before
    drag(book, 6, 15, 0.5, cancel=True, shot="drag-escape")
    cancelled = book.order() == before and book.undo_titles() == undo_before
    evidence = {"dropped_in_place_unchanged": in_place, "escape_unchanged": cancelled}
    assert in_place and cancelled, evidence
    return evidence


def check_clicks_after_a_drag(book):
    """A drag leaves its picks, and the next click with a modifier, in the gutter or of the right
    button acts (#356).

    The plain press of a drag on a selected row leaves VCL's selection engine waiting for the
    button's release. After a drop it never comes, so the engine acts on the next release instead:
    it toggled off a Ctrl+click's row, selected a Shift+click's row alone, and left nothing after
    a Ctrl+Shift+click, and the list took that for someone else's selection and cleared its picks.
    After Esc the release comes, selects the pressed row alone, and the list kept only that one.
    A press in the gutter is none of the engine's, so its release selects the row where the drag
    began alone, and the list took that row for the clicked one.
    """
    evidence = {}
    picked, source, end = [NAMES[3], NAMES[4]], 4, 11
    gestures: dict[str, tuple[str, ...]] = {
        "ctrl": ("Control_L",),
        "shift": ("Shift_L",),
        "both": ("Control_L", "Shift_L"),
        "gutter": (),
    }
    for how in ("dropped", "in_place", "cancelled"):
        for gesture, modifiers in (*gestures.items(), ("right", None)):
            before = book.order()
            book.click(3)
            book.click(source, modifiers=("Control_L",))
            wait_until(lambda: book.selection() == picked, "two rows selected")
            target = source if how == "in_place" else 8
            drag(book, source, target, 0.75, cancel=how == "cancelled")
            order = before
            if how == "dropped":
                wait_until(lambda b=before: book.order() != b, "the drop to move the sheets")
                order = book.order()
            time.sleep(0.6)
            case = f"{how}_{gesture}"
            evidence[case] = {"after_drag": book.selection(), "order": order[:12]}
            assert evidence[case]["after_drag"] == [n for n in order if n in picked], evidence
            if modifiers is None:
                entries = book.entries(picked)
                book.pointer.click(*book.point(order.index(picked[1])), button=RIGHT)
                book.choose(MOVES["bottom"], entries)
                wanted = [n for n in order if n not in picked] + [n for n in order if n in picked]
                wait_until(lambda w=wanted: book.order() == w, f"{case}: both picks at the bottom")
                book.document.getUndoManager().undo()
                wait_until(lambda o=order: book.order() == o, f"{case}: the menu's move undone")
            else:
                if gesture == "gutter":
                    book.pointer.click(8, view.row_point(book.tree, end)[1])
                else:
                    book.click(end, modifiers=modifiers)
                first, last = sorted((order.index(NAMES[source]), end))
                ranged = "Shift_L" in modifiers
                chosen = set(order[first : last + 1]) if ranged else {order[end]}
                if "Control_L" in modifiers:
                    chosen |= set(picked)
                wanted = [name for name in order if name in chosen]
                try:
                    wait_until(lambda w=wanted: book.selection() == w, f"{case}: {wanted}")
                except AssertionError as error:
                    error.add_note(f"The list shows {book.selection()}; {evidence}")
                    raise
                time.sleep(1.0)
                evidence[case]["after_click"] = book.selection()
                assert evidence[case]["after_click"] == wanted, evidence
            if how == "dropped":
                book.document.getUndoManager().undo()
            wait_until(lambda b=before: view.names(book.tree) == b, f"{case}: the order restored")
            time.sleep(0.6)
    return evidence


def check_quick_short_drag_of_many_picks(lab):
    """A quick, short drag of a thousand picks, dropped on its own row, keeps them all (#359).

    On gtk3, LibreOffice asks GDK for motion hints, and a busy main thread there loses a drag:
    GDK delivers one motion event per hint, which LibreOffice reads at its own position, so a
    pointer that passes VCL's 8-pixel drag threshold while LibreOffice is busy, then stops or
    comes back within it, makes no gesture. The list's write after a plain press on a picked
    row took a selection call for every pick, about 0.1 s for 850 picks, and the release then
    picked the pressed row alone. The pointer moves as a hand's short drag does: 3 pixels every
    20 ms to 12 pixels below the press, then back into the row, at once or after 0.6 s held
    still there, and the release follows 0.4 s later. Every sheet is picked already, so the
    picks, the order and Undo stay as they were also when no input reaches the tree. The tree's
    listeners must therefore hear the press and not its release, which only a drag takes.
    """
    names = [f"Sheet {number}" for number in range(1, 1001)]
    book = Workbook(lab, "synthetic thousand sheets", names, stored=False)
    probe = PressProbe()
    book.tree.addMouseListener(probe)
    evidence: dict[str, object] = {"sheets": len(names)}
    try:
        for pause in (0.0, 0.6):
            book.click(0)
            book.lab.input.tap("a", ("Control_L",), pause=0.6)
            wait_until(lambda: book.selection() == names, "every sheet picked", timeout=30)
            undo_before = book.undo_titles()
            time.sleep(1.0)
            start, end = book.point(4), book.point(4, 0.75)
            near = (start[0], start[1] + 12)
            heard = len(probe.heard)
            pressed = time.monotonic()
            book.pointer.press(*start)
            book.pointer.glide(start, near)
            time.sleep(pause)
            book.pointer.glide(near, end)
            time.sleep(0.4)
            book.pointer.release()
            time.sleep(1.5)
            view.on_main_thread(book.lab.context, lambda: None)  # Queued listeners have run.
            picked = book.selection()
            case = evidence[f"pause_{pause}"] = {
                "picks_kept": len(picked),
                "heard": [(kind, round(at - pressed, 3)) for kind, at in probe.heard[heard:]],
                "order_unchanged": book.order() == names,
                "undo_added": book.undo_titles()[: len(book.undo_titles()) - len(undo_before)],
            }
            assert picked == names and case["order_unchanged"], evidence
            assert not case["undo_added"], evidence
            assert [kind for kind, _ in probe.heard[heard:]] == ["pressed"], evidence
    finally:
        book.tree.removeMouseListener(probe)
        book.close()
    return evidence


def check_autoscroll(book):
    book.click(0)
    book.show_row(0)
    time.sleep(0.3)
    first = book.first_visible()
    height = book.tree.getOutputSize().Height
    start = book.point(0)
    book.pointer.press(*start)
    book.pointer.glide(start, (start[0], start[1] + 12))
    book.pointer.glide((start[0], start[1] + 12), (start[0], height - 3))
    heights = [height]
    deadline = time.monotonic() + 6
    while book.first_visible() <= first + 3 and time.monotonic() < deadline:
        current_height = book.tree.getOutputSize().Height
        if current_height != heights[-1]:
            # A timed footer can expire during the slow glide. Follow the actual bottom
            # edge once when it moves, then leave the pointer stationary to test scrolling.
            heights.append(current_height)
            book.pointer.at(start[0], current_height - 3)
        time.sleep(0.2)
    scrolled = book.first_visible()
    book.lab.screenshot("drag-autoscroll")
    book.lab.input.tap("Escape", pause=0.3)
    book.pointer.release()
    time.sleep(0.8)
    evidence = {
        "first_visible": [first, scrolled],
        "order_unchanged": book.order() == NAMES,
        "viewport_heights": heights,
    }
    assert scrolled > first + 3 and book.order() == NAMES, evidence
    return evidence


def check_wheel(book):
    book.show_row(0)
    time.sleep(0.3)
    first = book.first_visible()
    x, y = book.point(3)
    book.pointer.wheel(x, y, down=True, ticks=5)
    down = book.first_visible()
    book.pointer.wheel(x, y, down=False, ticks=10)
    up = book.first_visible()
    evidence = {"first_visible": [first, down, up]}
    assert down > first and up == first, evidence
    return evidence

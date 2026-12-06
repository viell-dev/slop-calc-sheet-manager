# Compatibility and known issues

## Where it is tested

Routine CI tests each change on the current Linux build. A manual release sweep checks the
broader Linux, Windows and Intel macOS environments before each release, using official builds from
libreoffice.org:

<!--@include: ../../README.md#environments-->

"Verified" means automated checks at the cadence shown in the table. Together, these checks
install the extension, open and resize the deck, check read-only workbooks and Writer, press
modifier keys in a real window, convert a file headlessly, and remove the extension. The checks
and their limits are listed in the
[verification map](../verification.md).

If Sheet Manager does not work in an environment where it is expected to, please
[report it](./report.md).

## Known issues

- **Grouped tabs.** Cell edits affect every grouped Calc tab. The footer identifies the group
  separately from the list's picks. Double-click a row, press Enter on a single selected row, or
  click a Calc tab to end grouping. <Unreleased since="0.0.5" /> A Calc command chosen from the
  list's menu groups its targets and leaves them grouped, even when its dialog is cancelled
  ([#100](https://github.com/viell-dev/slop-calc-sheet-manager/issues/100)). Closing the menu
  without choosing a command changes nothing. A command refused because its sheets changed
  leaves the view as it was, unless the previous sheets can no longer be proved.
  <Unreleased since="0.0.10" /> Hide Sheet is an exception: it restores a still-visible previous
  view and its
  previous group without the hidden sheets, where safe. Hiding the viewed sheet itself leaves
  Calc to choose another visible sheet.
- **Header Help.** Through published 0.0.9, the extension has no registered topic for the header's `?`.
  <Unreleased since="0.0.10" /> A bundled English entry page now supplies that topic on LibreOffice
  builds
  with XML-help support. **Sheet Manager Help (online)** in the context menu remains available
  for the full guide and builds without that optional component. Header hover sizing is
  controlled by LibreOffice and its theme
  ([#81](https://github.com/viell-dev/slop-calc-sheet-manager/issues/81)).
- **Shared spreadsheets.** <Unreleased /> Sheet Manager follows Calc's sharing restrictions for
  Rename Sheet and Tab Color. Calc automatically records changes when sharing starts, which
  also makes Delete Sheet and moves unavailable. Insert Sheet and Hide Sheet remain available
  under their usual conditions
  ([#379](https://github.com/viell-dev/slop-calc-sheet-manager/issues/379)). **Rename Sheets…** is
  also unavailable because Calc can discard batch names when saving a shared spreadsheet
  ([#387](https://github.com/viell-dev/slop-calc-sheet-manager/issues/387)).
- **Unavailable menu actions.** Native popup rendering can hide disabled commands and move
  actions, and their help text. In the gen backend, use Down to highlight the first available
  entry; Home can leave no entry highlighted when the leading actions are unavailable. Alt move
  shortcuts still apply the same permission and edge checks
  ([#84](https://github.com/viell-dev/slop-calc-sheet-manager/issues/84)).
- **Conservative selection clearing.** The list clears picks when it cannot prove that they
  still refer to the same sheets. A notice explains the clearing and expires after ten seconds.
  Undo/Redo of the list's own move normally keeps picks and view, but still clears them with
  one-step undo history, intervening structural changes or foreign undo actions, a new workbook
  window, or unexpected replay notifications. See
  [When the list clears its selection](./use.md#when-the-list-clears-its-selection) for the rules.
  A move that fails before moving any sheet loses earlier Redo history. Immediately after Reload
  or during concurrent edits, selection can remain empty or clear again; select the rows again
  once loading or edits finish
  ([#88](https://github.com/viell-dev/slop-calc-sheet-manager/issues/88)).
- **Assistive technology.** Rows give the sheet name and its hidden, protected, and scenario states;
  the current-sheet arrow and tab colours are painted only. <Unreleased since="0.0.9" /> The list's
  accessible name says which sheet Calc shows
  ([#83](https://github.com/viell-dev/slop-calc-sheet-manager/issues/83)). Through version 0.0.8,
  the panel's controls cannot be reached by moving through the accessibility hierarchy from the
  sidebar, and with LibreOffice's gtk3 interface on Linux the accessibility bridge reports nothing
  from the list. <Unreleased since="0.0.9" /> They can now, and the gtk3 bridge reports the list's
  focus, rows and name changes
  ([#133](https://github.com/viell-dev/slop-calc-sheet-manager/issues/133)). Automated checks
  read LibreOffice's accessibility interface. Separate screen-reader probes used Orca on Linux
  (gtk3) and NVDA on Windows. NVDA did not read the focused list rows in the Windows probe
  ([#249](https://github.com/viell-dev/slop-calc-sheet-manager/issues/249)).
  In Rename Sheets, <Unreleased since="0.0.11" /> Orca and NVDA spoke name refusals in **New name**
  and on the focused **Replace All** and **Rename** buttons in the tested configurations. Orca
  repeated “New name” before the reason. Use **Sheets** to hear each affected proposal and its reason.
  When a synthetic paste contained an embedded null character, the Linux gtk3 edit retained it
  and refused the name. The Windows edit took the text before the null character, so the dialog
  validated that shorter name.
  The speech probes cover Orca on gtk3/X11 and NVDA on Windows in English. Braille, other
  configurations, and other backends remain unverified
  ([#254](https://github.com/viell-dev/slop-calc-sheet-manager/issues/254)).
  A selection made through assistive technology just after a click or key, before the list has drawn
  that input, can be replaced by what the input selected. <Unreleased since="0.0.11" /> The list now
  keeps that selection, or clears it with the notice
  ([#307](https://github.com/viell-dev/slop-calc-sheet-manager/issues/307)). A refresh, a typed letter
  or a drag within that moment can still use the earlier picks
  ([#323](https://github.com/viell-dev/slop-calc-sheet-manager/issues/323),
  [#334](https://github.com/viell-dev/slop-calc-sheet-manager/issues/334)). In later builds,
  <Unreleased /> a drag that begins on one of the earlier picks, which would have carried the others
  with it, does not start: drag again. <Unreleased /> Nor does a drag begun just after a refresh
  that showed the earlier picks over the row you pressed
  ([#335](https://github.com/viell-dev/slop-calc-sheet-manager/issues/335)). A refresh or a typed
  letter within that moment can still use the earlier picks
  ([#323](https://github.com/viell-dev/slop-calc-sheet-manager/issues/323)).
- **Quick input.** <Unreleased since="0.0.11" /> A click, key or drag made before the list has handled
  the one before it, as while LibreOffice is busy, can be refused and clear the selection; repeat it.
  [Quick input](./use.md#when-the-list-clears-its-selection) lists the cases
  ([#294](https://github.com/viell-dev/slop-calc-sheet-manager/issues/294)). A drag begun while a
  click and another click or key before it are still waiting can carry the sheet that they picked
  instead of the one you pressed; it has been seen only in simulation, and one Undo restores the order
  ([#335](https://github.com/viell-dev/slop-calc-sheet-manager/issues/335)). <Unreleased /> Later
  builds start a drag only from a picked sheet, so such a drag does not start: drag again. A drag
  after the sheets moved under the held button, as when you turn the mouse wheel before you move the
  pointer, then starts only if the sheet now at the point you pressed is picked too, since the list
  cannot tell it from a drag begun by a quick second press at that point. Release and drag again. A
  Ctrl+click in the left gutter of a picked sheet that you drag at once can still drag every
  picked sheet, that one included
  ([#391](https://github.com/viell-dev/slop-calc-sheet-manager/issues/391)).
- **A quick short drag of many sheets on gtk3.** With several hundred sheets picked and
  LibreOffice's gtk3 interface, a drag that comes back to the row where it began within about a
  tenth of a second can act as a click on that row: only its sheet stays picked, and nothing moves.
  Pick the sheets again. To abandon a drag, press Esc before you release the button. Later builds
  keep such a drag, <Unreleased /> since the list no longer keeps LibreOffice busy at the press
  ([#359](https://github.com/viell-dev/slop-calc-sheet-manager/issues/359)). With gtk3, a short
  drag made while LibreOffice is busy with other work can still act as a click, because of how
  LibreOffice reads the pointer there
  ([#381](https://github.com/viell-dev/slop-calc-sheet-manager/issues/381)).
- **Correcting a range in 0.0.11.** After a range made with Shift, a Shift+click further in, or on
  the other side of its start, clears the selection, with the notice. Click again. Later builds
  pick the corrected range, <Unreleased since="0.0.12" /> as 0.0.10 does
  ([#349](https://github.com/viell-dev/slop-calc-sheet-manager/issues/349)).
- **After a drag in 0.0.11.** The first Ctrl+click, Shift+click or Ctrl+Shift+click after a drag
  clears the selection, with the notice. Click again, or click a sheet's name plainly first. A plain
  click on a sheet's arrow or tab colour can pick the sheet in the row where the drag began instead:
  check which sheets are highlighted before you move or rename any. After a drag of several sheets
  that you cancel with Esc, only the dragged one stays picked.
  In all these cases, <Unreleased since="0.0.12" /> later builds act as 0.0.10 does
  ([#356](https://github.com/viell-dev/slop-calc-sheet-manager/issues/356)).
- **After renaming one sheet.** A picked sheet renamed by Rename Sheet, on Calc's tabs or in another
  window leaves the list's selection. Up to 0.0.11, the keyboard cursor leaves its row too
  ([#327](https://github.com/viell-dev/slop-calc-sheet-manager/issues/327)), and in 0.0.11 the first
  Shift+click or Ctrl+Shift+click after that can be refused: the list clears its selection, with the
  notice. Click again, or start the range with a plain click
  ([#321](https://github.com/viell-dev/slop-calc-sheet-manager/issues/321)). In later builds,
  <Unreleased since="0.0.12" /> the cursor keeps its row, and the next range starts there, also when
  another picked sheet was renamed.
- **A sheet moved into a range.** After you select a range, if another window, Calc's tabs or Undo
  move a sheet into it, a Ctrl+Shift+click can be refused and clear the selection. Click again
  ([#352](https://github.com/viell-dev/slop-calc-sheet-manager/issues/352)). In later builds,
  <Unreleased /> the Ctrl+Shift+click adds the range from where the range started, as Shift+click
  does.
- **A range after a refused Ctrl+Shift+click.** With no sheet picked, a Ctrl+Shift+click made just
  after assistive technology changed the selection is refused and clears the selection, with the
  notice. The keyboard cursor is then on the clicked sheet, but a Shift+click or Shift with an
  arrow key after it selects from the sheet clicked before, and another Ctrl+Shift+click is
  refused again. Click a sheet plainly first. In later builds, <Unreleased /> the range starts at
  the clicked sheet
  ([#392](https://github.com/viell-dev/slop-calc-sheet-manager/issues/392)).
- **Large lists.** The list rebuilds after changes. During rapid sheet switches the active-sheet
  marker, and <Unreleased since="0.0.9" /> the list's accessible name, can lag. LibreOffice's tree
  control cannot update a single row in place, so the rebuild stays; the measurements and that
  decision are in [#22](https://github.com/viell-dev/slop-calc-sheet-manager/issues/22).
- **Final row divider.** At the end of a long list, the last row's lower divider can be absent.
  The painter leaves an ambiguous boundary pixel clear to keep decorations off scrollbars
  ([#86](https://github.com/viell-dev/slop-calc-sheet-manager/issues/86)).
- **Refused held clicks.** If a held click is refused after the list changes, its picks are restored
  and, when any survive, the keyboard cursor returns to one of them. An unpicked position made
  during that hold is not preserved
  ([#71](https://github.com/viell-dev/slop-calc-sheet-manager/issues/71)).
  <Unreleased since="0.0.11" /> The keyboard cursor now stays where your keys moved it during the hold, also outside the picks,
  while the list can still identify that sheet.
- **Rename Sheets.** <Unreleased since="0.0.6" /> Sheet names written as text are not changed: after
  a rename, a formula such as `INDIRECT("'WIP North'.A1")` refers to no sheet, or to whichever sheet
  then has that name. Calc's own formula references, named ranges, and charts follow the new names.
  After a Find & Replace in the same LibreOffice session, Calc can refuse some full-width or
  half-width names, such as `Ａ` beside `A`. Rename Sheets then undoes its own step, checks the old
  names, and says which name was refused; if it cannot confirm the old names, it says so, and you
  should check them. Restarting LibreOffice ends this
  ([#112](https://github.com/viell-dev/slop-calc-sheet-manager/issues/112)). The dialog refuses a
  few names that Calc accepts, such as `ss` beside `ß`, because LibreOffice can confuse them. Other
  windows on the same workbook clear their list's selection after a rename of several sheets.
- **Names that LibreOffice confuses.** Calc accepts two sheets whose names differ only in some
  characters, such as `ﬁ` (a single ligature character) and `fi`, or `ı` and `I`, but then finds
  whichever of them comes first for either name, also in formulas: while `ﬁ` comes first,
  `='fi'.A1` refers to a cell of `ﬁ`. This is a limit of LibreOffice; renaming one of the sheets
  avoids it ([#113](https://github.com/viell-dev/slop-calc-sheet-manager/issues/113)).
  <Unreleased since="0.0.7" /> The list shows each sheet's own state, and Show, the menu's
  commands, moves, and Rename Sheets act on the sheet you picked. Calc moves a sheet only by its
  name, so the list refuses a move that would need the name of the sheet that does not come first,
  and says which two names Calc confuses
  ([#125](https://github.com/viell-dev/slop-calc-sheet-manager/issues/125)).
  <Unreleased since="0.0.11" /> The list then tries one other, equally short way to make the move, for example by moving the sheet
  beside it instead. If Calc also confuses a name that this second way needs, the list refuses the
  move. Renaming one of the two sheets makes every move possible. Rename Sheets still
  refuses to create such a pair. Calc's Undo of Delete Sheet can also fail to restore either
  sheet of the pair, leaving it deleted
  ([#138](https://github.com/viell-dev/slop-calc-sheet-manager/issues/138)).
  <Unreleased since="0.0.9" /> The list refuses Delete for either sheet and names both; rename one
  of them before deleting. This protects commands from the list's menu. Calc's own sheet-tab menu
  remains affected.
- **Macros that suppress notifications.** The list cannot detect structural edits for which
  LibreOffice reports nothing, or a deliberately constructed edit indistinguishable from ordinary
  typed input. The reorder adapter uses the same structural monitor and has the same boundary.
  The [reordering interface](../reordering.md) describes what is detected.
- **A LibreOffice defect in two commands.** In LibreOffice 26.8.0 and 26.8.1, Calc's own
  Duplicate Sheet and Move or Copy Sheet copy formulas with relative sheet references incorrectly
  ([tdf#173608](https://bugs.documentfoundation.org/show_bug.cgi?id=173608)). LibreOffice 26.8.2
  fixes this; update to it before using these commands on such formulas. Both commands are on
  Calc's sheet tabs. Calc's Move or Copy also reverses several sheets moved to the right
  ([#3](https://github.com/viell-dev/slop-calc-sheet-manager/issues/3)); the list's own moves
  keep their order.
- **Other LibreOffice defects.** Defects in LibreOffice that affect Sheet Manager, and how each is
  handled, are listed in
  [issue #33](https://github.com/viell-dev/slop-calc-sheet-manager/issues/33). Among them, Hide
  Sheet keeps Calc's own undo, whether chosen from Calc's tabs or the list's menu: LibreOffice
  skips undoing it when no Calc window is current, as can happen when a macro undoes it, yet uses
  up the undo step ([#108](https://github.com/viell-dev/slop-calc-sheet-manager/issues/108)).

## Upgrading older builds

See the [changelog](https://github.com/viell-dev/slop-calc-sheet-manager/blob/main/CHANGELOG.md)
for the complete change history and [Releases and test builds](./releases.md) for downloads.
These older behaviours can affect how you use an existing installation:

- **Before 0.0.8:** on gtk3, Ctrl+S leaves focus in the sheet; click the list before typing there.
  From 0.0.8 the list restores focus after the save and its dialogs finish
  ([#23](https://github.com/viell-dev/slop-calc-sheet-manager/issues/23)). Undo/Redo of the list's
  own moves also clears picks and can change the viewed sheet in those older builds; 0.0.8 keeps
  them under the identity rules above
  ([#91](https://github.com/viell-dev/slop-calc-sheet-manager/issues/91)).
- **Through 0.0.6:** names Calc confuses can show another sheet's hidden, protected or colour state
  and block actions. Upgrade Sheet Manager to at least 0.0.7 for independent row state and guarded
  operations; renaming one of the pair remains the workaround for Calc's own lookup defect (#113).

# Changelog

Notable changes to Sheet Manager, newest first. Version numbers are plain dotted numbers; see
[RELEASING.md](RELEASING.md#versions-and-titles) for why there are no prerelease suffixes.

## Unreleased

- With LibreOffice's gen interface, a drag dropped while Ctrl or Ctrl+Shift is held moves the
  sheets, as with other interfaces. It moved nothing, without saying why
  ([#398](https://github.com/viell-dev/slop-calc-sheet-manager/issues/398)).
- Disable **Rename Sheets…** in shared spreadsheets, where Calc can discard the new names on save
  ([#387](https://github.com/viell-dev/slop-calc-sheet-manager/issues/387)).
- Set the tab colour of the right-clicked sheet or the picked sheets with **Tab Color…** in the
  list's context menu, using Calc's own dialog and Undo. Several targeted sheets stay grouped in
  Calc afterwards, and the footer says so.
- In shared spreadsheets, disable **Rename Sheet…** and **Tab Color…** with an explanation before
  the commands are chosen ([#379](https://github.com/viell-dev/slop-calc-sheet-manager/issues/379)).
- With LibreOffice's gtk3 interface, a quick, short drag of several hundred picked sheets stays a
  drag. A press on a picked row made the list write every pick to the tree again while the button
  was down, which kept LibreOffice busy long enough to miss the drag, and the release then picked
  only the pressed sheet. The list now leaves the tree as it is until the release or the end of the
  drag ([#359](https://github.com/viell-dev/slop-calc-sheet-manager/issues/359)).
- A Ctrl+Shift+click after another window, Calc's tabs or Undo moved a sheet into the selected
  range adds its range instead of clearing the selection with the notice
  ([#352](https://github.com/viell-dev/slop-calc-sheet-manager/issues/352)).
- Describe 0.1.0 as the current stable release in the README, the guide's status page, the issue
  chooser and the release procedure.
- Describe the extensions.libreoffice.org release form in the listing material, and add each stable
  release to the directory entry after it is published.
- Link Sheet Manager's entry in the LibreOffice Extensions directory, published with 0.1.0, from the
  README, the installation guide and the release list.
- Verified with LibreOffice 26.8.4.1 in place of 26.8.3.1. The minimum, 26.2.1, and 26.2.7.3 are
  still tested.
- A drag from a picked sheet just after assistive technology changed the selection no longer
  carries the other sheets picked before that change; it does not start, and you drag again
  ([#334](https://github.com/viell-dev/slop-calc-sheet-manager/issues/334)).
- A drag starts only from a picked sheet. While LibreOffice was busy, a drag begun just after
  another click, or from the left gutter of a sheet the list had not picked yet, could carry the
  sheets picked earlier instead of the one you pressed; it now does not start, and you drag again.
  A drag from below the last sheet, or from a sheet that Ctrl+click has just unpicked, no longer
  carries the other picked sheets. If the sheets move under the pointer after you press and before
  you drag, as when you turn the mouse wheel with the button held, the drag starts only if the
  sheet now at the point you pressed is picked too; release and drag again
  ([#335](https://github.com/viell-dev/slop-calc-sheet-manager/issues/335)).
- Update development tools to Node.js 24.24.0, Ruff 0.17.8, PyYAML 6.0.5, actions/setup-node 7.2.0,
  actions/upload-pages-artifact 5.0.1, packaging 26.4 and types-PyYAML 6.0.12.20261220, and the
  guide's build to Vite 8.4.4, which fixes
  [a vulnerability in Vite's development server](https://github.com/advisories/GHSA-p4f5-76q4-ffq7).
  These dependencies do not ship in the extension.

## 0.1.0 - 2026-12-03

First stable release. It is release candidate 0.0.12 with a new version number. A person tried an
earlier release candidate before this release
([#337](https://github.com/viell-dev/slop-calc-sheet-manager/issues/337)); 0.0.12 changed only
fixes within the same tasks. Requires LibreOffice 26.2.1 or later with Python support.
LibreOffice's **Check for Updates** offers it to installed earlier builds. Read
[Compatibility and known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues)
before use.

Sheet Manager adds a list of a workbook's sheets to Calc's sidebar:

- Every sheet in tab order, showing the viewed sheet, hidden and protected sheets, scenarios and
  tab colours, and following changes made anywhere.
- Picks that are independent of Calc's sheet tabs: click, Ctrl and Shift, type-ahead and full
  keyboard navigation, with a footer while Calc's tabs are grouped.
- Drag and drop of the picked sheets to a new position, with an insertion line and scrolling near
  the list's edges. A scenario sheet moves with the sheet it belongs to.
- Move to Top, Up, Down and Bottom from the buttons, the menu and Alt shortcuts.
- Calc's Insert, Delete, Rename and Hide sheet commands in the list's menu, acting on exactly the
  sheet right-clicked or the picked sheets, and Show Sheet for hidden ones.
- Rename Sheets for several picked sheets at once, with literal find and replace. Proposed names
  are checked, and the problems found are shown, before anything changes.
- One undo step for each move, batch rename or Show Sheet. If a move or batch rename fails
  part-way, the list undoes it, checks the result, and tells you if it could not confirm that the
  workbook was restored. Actions that cannot be done safely, such as a move in a read-only workbook
  or one whose sheet structure is protected, are unavailable, with the reason in their help text.

## 0.0.12 - 2026-12-03

Second release candidate for the stable release 0.1.0. It replaces 0.0.11, which could clear the
selection when a range was corrected and after a drag, and after a drag could pick a sheet that was
not clicked. Requires LibreOffice 26.2.1 or later with Python support. A
[short human check of this candidate](https://github.com/viell-dev/slop-calc-sheet-manager/issues/337)
precedes 0.1.0.

- A Shift+click that shortens a range, or moves it to the other side of its start, picks the
  corrected range again. 0.0.11 cleared the selection
  ([#349](https://github.com/viell-dev/slop-calc-sheet-manager/issues/349)).
- After one picked sheet is renamed, the keyboard cursor keeps its row, and a Shift+click or
  Ctrl+Shift+click starts there rather than being refused. One made when no range has started, as
  after the list cleared its selection, starts at the keyboard cursor too
  ([#321](https://github.com/viell-dev/slop-calc-sheet-manager/issues/321),
  [#327](https://github.com/viell-dev/slop-calc-sheet-manager/issues/327)).
- After a drag, a Ctrl+click, Shift+click or Ctrl+Shift+click acts again, a click on an arrow or a tab
  colour picks its own sheet, and after a drag of several sheets that Esc cancels, they all stay
  picked. 0.0.11 cleared the selection, picked the sheet in the row where the drag began, and kept
  only the dragged sheet
  ([#356](https://github.com/viell-dev/slop-calc-sheet-manager/issues/356)).
- A move shortcut does nothing once the sheets are at that end of the list, as when it is held. It
  opened an error message ([#353](https://github.com/viell-dev/slop-calc-sheet-manager/issues/353)).
- A Ctrl+click after a Ctrl+Shift+click and a middle click adds its sheet rather than clear the
  selection ([#328](https://github.com/viell-dev/slop-calc-sheet-manager/issues/328)).

Also in 0.0.12, after its release notes were written:

- Describe in the guide's known issues that, with LibreOffice's gtk3 interface and several hundred
  sheets picked, a quick short drag back to its own row can act as a click
  ([#359](https://github.com/viell-dev/slop-calc-sheet-manager/issues/359)).
- Move the maintaining agents' rules for all code, review details, and procedures for dependency
  defects and security fixes from AGENTS.md into two developer guide pages, so that the agents'
  instruction file stays short enough for agent tools to read in full.
- Update development tools to Ruff 0.17.6, PyYAML 6.0.4 and types-PyYAML 6.0.12.20261122. These
  dependencies do not ship in the extension.

## 0.0.11 - 2026-11-25

First release candidate for the stable release 0.1.0, following the 0.0.10 usability review. It
fixes the move buttons that could stay disabled and the error messages after held move shortcuts,
makes quick or unusual input safer, and improves Rename Sheets for screen readers. Requires
LibreOffice 26.2.1 or later with Python support. A
[short human check of this candidate](https://github.com/viell-dev/slop-calc-sheet-manager/issues/337)
precedes 0.1.0.

**Moves and the panel**

- The move buttons no longer stay disabled while sheets are picked when LibreOffice treats the
  focused document window as inactive
  ([#211](https://github.com/viell-dev/slop-calc-sheet-manager/issues/211)).
- Holding or quickly repeating a move shortcut, or a move button, no longer opens an error message
  for each key or click that arrives while an earlier move waits. Each completed move is one undo
  step. Holding Alt+Up or Alt+Down moves the selection one place at a time, and the list drops
  repeat requests that arrive while a move is waiting
  ([#340](https://github.com/viell-dev/slop-calc-sheet-manager/issues/340)).
- A sheet list that cannot open shows a message with what to do, instead of an empty deck
  ([#188](https://github.com/viell-dev/slop-calc-sheet-manager/issues/188)). A failed list refresh
  is retried, and the panel closes fully when part of its clean-up fails
  ([#186](https://github.com/viell-dev/slop-calc-sheet-manager/issues/186),
  [#187](https://github.com/viell-dev/slop-calc-sheet-manager/issues/187),
  [#189](https://github.com/viell-dev/slop-calc-sheet-manager/issues/189)).
- More moves work for a sheet whose name LibreOffice confuses with another's, such as `fi` beside
  `ﬁ` ([#125](https://github.com/viell-dev/slop-calc-sheet-manager/issues/125)).
- Planning a move that reorders thousands of sheets is faster
  ([#214](https://github.com/viell-dev/slop-calc-sheet-manager/issues/214)).

**Selecting sheets**

- The list now refuses more clicks, keys and drags when rows move or the selection changes before it
  handles your input. If it clears the selection, pick the sheets again: see
  [When the list clears its selection](https://viell-dev.github.io/slop-calc-sheet-manager/guide/use.html#when-the-list-clears-its-selection).
  Some closely timed inputs can still use earlier picks: see
  [Known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues)
  ([#288](https://github.com/viell-dev/slop-calc-sheet-manager/issues/288),
  [#291](https://github.com/viell-dev/slop-calc-sheet-manager/issues/291),
  [#293](https://github.com/viell-dev/slop-calc-sheet-manager/issues/293),
  [#294](https://github.com/viell-dev/slop-calc-sheet-manager/issues/294),
  [#295](https://github.com/viell-dev/slop-calc-sheet-manager/issues/295),
  [#299](https://github.com/viell-dev/slop-calc-sheet-manager/issues/299),
  [#304](https://github.com/viell-dev/slop-calc-sheet-manager/issues/304),
  [#318](https://github.com/viell-dev/slop-calc-sheet-manager/issues/318),
  [#326](https://github.com/viell-dev/slop-calc-sheet-manager/issues/326),
  [#329](https://github.com/viell-dev/slop-calc-sheet-manager/issues/329)).
- The notice that the selection was cleared no longer names a sheet change when there was none, and
  refusals no longer advise refreshing the list, which refreshes itself.
- A queued selection write now checks for a newer selection made through assistive technology. It
  can keep that selection or clear it with a notice. A refresh, typed letter or drag during the same
  interval can still use earlier picks
  ([#265](https://github.com/viell-dev/slop-calc-sheet-manager/issues/265),
  [#280](https://github.com/viell-dev/slop-calc-sheet-manager/issues/280),
  [#307](https://github.com/viell-dev/slop-calc-sheet-manager/issues/307)).
- After one picked sheet is renamed, the first Shift+click or Ctrl+Shift+click can be refused and
  clear the selection, which 0.0.10 did not do. Click again
  ([#321](https://github.com/viell-dev/slop-calc-sheet-manager/issues/321)).
- When LibreOffice fails to show a selection in the list, the list now clears it rather than take
  the rows left showing as picks. A failure while the list handles a press, just as that sheet is
  replaced, is not covered ([#319](https://github.com/viell-dev/slop-calc-sheet-manager/issues/319))
  ([#257](https://github.com/viell-dev/slop-calc-sheet-manager/issues/257),
  [#315](https://github.com/viell-dev/slop-calc-sheet-manager/issues/315),
  [#316](https://github.com/viell-dev/slop-calc-sheet-manager/issues/316)).
- Ranges made after Ctrl with an arrow, Home or End key start at the keyboard cursor
  ([#313](https://github.com/viell-dev/slop-calc-sheet-manager/issues/313)); Shift with an arrow key
  after them selects from there too. The cursor stays where your keys moved it when the list refuses
  a held click, and keeps its row until the list shows another window's rename of that sheet ([#71](https://github.com/viell-dev/slop-calc-sheet-manager/issues/71),
  [#314](https://github.com/viell-dev/slop-calc-sheet-manager/issues/314)).
- Double-click activation is deferred until the mouse callback returns. Queued list actions check
  that the list is still open. A forwarded Calc shortcut can still reach its original document view
  after the sidebar closes, and is dropped if that view has closed or been replaced
  ([#264](https://github.com/viell-dev/slop-calc-sheet-manager/issues/264),
  [#269](https://github.com/viell-dev/slop-calc-sheet-manager/issues/269),
  [#282](https://github.com/viell-dev/slop-calc-sheet-manager/issues/282),
  [#284](https://github.com/viell-dev/slop-calc-sheet-manager/issues/284),
  [#285](https://github.com/viell-dev/slop-calc-sheet-manager/issues/285)).

**Rename Sheets**

- Name conflicts and other refusals can be heard with a screen reader while you stay in **New
  name**, **Replace All** or **Rename**
  ([#247](https://github.com/viell-dev/slop-calc-sheet-manager/issues/247),
  [#254](https://github.com/viell-dev/slop-calc-sheet-manager/issues/254)).
- Replace All says so when it finds matches but changes no name
  ([#259](https://github.com/viell-dev/slop-calc-sheet-manager/issues/259)).

**Compatibility and verification**

- Verified with LibreOffice 26.8.3.1 and 26.2.7.3 in place of 26.8.2.2 and 26.2.6.3. The minimum,
  26.2.1, is still tested.
- Release checks keep each package's digest in the published history, so a replaced download stops
  publication ([#193](https://github.com/viell-dev/slop-calc-sheet-manager/issues/193)).
- The guide's account of quick input and the known issues is shorter, and the package's description
  no longer names a release stage.

Install the OXT manually over 0.0.10 or an earlier build, restart LibreOffice when asked, and check
its SHA-256 asset. LibreOffice's Extension Manager offers only stable releases, and there is none
yet. See the [known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues)
for the remaining limits, and [#93](https://github.com/viell-dev/slop-calc-sheet-manager/issues/93)
for the plan towards 0.1.0.

## 0.0.10 - 2026-11-03

Fourth beta towards the stable release 0.1.0, following the 0.0.9 usability review. It improves
disabled controls, selection colours and Hide behaviour, and adds bundled quick help. Requires
LibreOffice 26.2.1 or later with Python support. The next
[focused usability review](https://github.com/viell-dev/slop-calc-sheet-manager/issues/177)
precedes an RC; this build remains a beta.

- Open bundled English quick help from the sidebar header's `?`, including the distinction
  between list picks and Calc tabs, movement, Undo and recovery, and an online-guide link
  ([#81](https://github.com/viell-dev/slop-calc-sheet-manager/issues/81)).
- Keep disabled move and Rename labels readable on Linux with LibreOffice's theme enabled
  ([#166](https://github.com/viell-dev/slop-calc-sheet-manager/issues/166)).
- Keep the native selection tint when adapting it to the document background, instead of
  replacing a light blue selection with grey in dark appearance
  ([#167](https://github.com/viell-dev/slop-calc-sheet-manager/issues/167)).
- Keep the previous visible sheet when hiding other sheets from the list, restoring its Calc
  tab group without the hidden sheets where safe
  ([#168](https://github.com/viell-dev/slop-calc-sheet-manager/issues/168)).
- Use plain text consistently for the move controls and menu actions, and label the context
  menu's Help link as online help ([#169](https://github.com/viell-dev/slop-calc-sheet-manager/issues/169),
  [#81](https://github.com/viell-dev/slop-calc-sheet-manager/issues/81)).
- Refresh the pinned Python 3.12 development image.
- Update the development checks image and local Node.js pin together to 24.22.0, keeping the
  documentation container example aligned.
- Update setup-python to 7.1.0, Ruff to 0.17.2, and VitePress to 2.0.0-alpha.21 for development,
  CI and documentation builds.

## 0.0.9 - 2026-11-02

Third beta towards the stable release 0.1.0, following 0.0.8. It improves the sheet list's
appearance and accessibility, and refuses a Delete that Calc cannot safely undo. Requires
LibreOffice 26.2.1 or later with Python support.

- Follow Calc's document background throughout the sheet list, including its unused space
  ([#141](https://github.com/viell-dev/slop-calc-sheet-manager/issues/141)). Text and dividers stay
  readable as the colour scheme changes. Native selection colours are retained unless the
  document background hides the selection. Changing colours keeps the row height, picks, view
  and workbook state.
- Refuse Delete Sheet for either of two names that Calc confuses
  ([#138](https://github.com/viell-dev/slop-calc-sheet-manager/issues/138)). For example, Calc can
  accept both `ﬁ` and `fi` as sheet names but lose a deleted sheet when Undo tries to restore it.
  The extension's menu disables Delete with a reason naming both sheets. Rename one of them
  first. Calc's own tab menu and underlying name/formula handling remain outside this safeguard.
- Name the list after the sheet Calc shows, for assistive technology
  ([#83](https://github.com/viell-dev/slop-calc-sheet-manager/issues/83)). For example,
  "Sheets, current sheet: Bravo" changes when another sheet is shown. Rows retain their sheet
  names and hidden, protected or scenario state. An accessibility selection also survives a
  refresh that rebuilds the rows.
- Expose the list, move buttons and footer through the sidebar's accessible hierarchy
  ([#133](https://github.com/viell-dev/slop-calc-sheet-manager/issues/133)). The gtk3 bridge now
  reports their focus, rows and viewed-sheet name changes. What a particular screen reader
  announces remains unverified. Clicking or dragging in empty panel margins keeps the sidebar
  docked.

Verification now includes packaged headless integration and removal on Intel macOS 15 with the
official LibreOffice 26.8.2.2 build. Aqua rendering, real OS input, Apple Silicon, screen readers,
GUI installation/update and upgrades from published builds on macOS remain unverified. Linux and
Windows input checks continue, with broader platform checks required in a manual release sweep.
Regression checks also exercise identifying-cell view restoration and guarded Delete/Undo with
both measured confusable-name pairs
([#128](https://github.com/viell-dev/slop-calc-sheet-manager/issues/128),
[#145](https://github.com/viell-dev/slop-calc-sheet-manager/issues/145)).
The 1,000-sheet checks also measure context-menu construction and verify Delete safety
([#22](https://github.com/viell-dev/slop-calc-sheet-manager/issues/22)); routine Linux CI retains
headless diagnostics before input starts and preserves failed runner status
([#152](https://github.com/viell-dev/slop-calc-sheet-manager/issues/152)). Its timeout and required
success gate are unchanged.
Static checks cover Linux, Windows and macOS API availability; native test failures retain
more diagnostics, and the identity fixture waits for the list to finish refreshing after Undo
([#159](https://github.com/viell-dev/slop-calc-sheet-manager/issues/159),
[#160](https://github.com/viell-dev/slop-calc-sheet-manager/issues/160),
[#162](https://github.com/viell-dev/slop-calc-sheet-manager/issues/162)).
Native theme checks prepare their workbook before opening the panel, keeping all UI checks visible.

Install the OXT manually over 0.0.8 or an earlier build, restart LibreOffice when asked, and check
its SHA-256 asset. LibreOffice's Extension Manager offers only stable releases, and there is none
yet, so later test builds remain manual downloads. See the
[known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues) for the
remaining limits. A focused human usability review is still required before a release candidate;
[#130](https://github.com/viell-dev/slop-calc-sheet-manager/issues/130) tracks preparation of a new
request. The plan towards 0.1.0 is in
[#93](https://github.com/viell-dev/slop-calc-sheet-manager/issues/93).

## 0.0.8 - 2026-10-31

Second beta towards the stable release 0.1.0, following 0.0.7. It fixes two defects in the
main workflow; the feature set is unchanged. Requires LibreOffice 26.2.1 or later with Python
support.

- Keep the list's picks and the view through Undo and Redo of its own moves
  ([#91](https://github.com/viell-dev/slop-calc-sheet-manager/issues/91)). After dragging sheets
  or moving them with a button, the menu or a shortcut, Ctrl+Z and Ctrl+Y no longer clear the
  picked rows, and the sheet you were viewing and Calc's selected tabs stay as they were instead
  of jumping to a moved sheet. The list recognizes its own move only when nothing that could
  change which sheet is which has happened since; otherwise Undo and Redo still clear the picks
  and show the notice, as before. With undo history set to one step they always do. If a move
  fails before it moves any sheet, Redo history from before the move is now lost.
- Keep the keyboard focus in the sheet list after Ctrl+S
  ([#23](https://github.com/viell-dev/slop-calc-sheet-manager/issues/23)). With LibreOffice's
  gtk3 interface on Linux, a save moves the focus from any sidebar control to the sheet, Calc's
  own panels included. The list now takes it back once the save has finished, after any Save As,
  file format, or error dialog has closed, so typing goes on searching the list instead of
  editing a cell. A dialog keeps the focus while it is open.

Install the OXT manually over 0.0.7 or an earlier build, restart LibreOffice when asked, and check
its SHA-256 asset. LibreOffice's Extension Manager offers only stable releases, and there is none
yet, so later test builds remain manual downloads. Known limits are in the [known
issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues). This is the build
for the usability pass that the stable release requires: the tasks are in
[#130](https://github.com/viell-dev/slop-calc-sheet-manager/issues/130), and anyone familiar with
Calc can do them. The plan towards 0.1.0 is in
[#93](https://github.com/viell-dev/slop-calc-sheet-manager/issues/93).

## 0.0.7 - 2026-10-31

First beta towards the stable release 0.1.0, following the 0.0.6 alpha. The features planned
for 0.1.0 are complete; the remaining work before a release candidate is fixing the logged
defects and polishing. Requires LibreOffice 26.2.1 or later with Python support.

- Sheets whose names Calc's own lookup cannot tell apart, such as `ﬁ` beside `fi`, or `ı` beside
  `I`, now show their own hidden, protected and colour states, and the list acts on them instead
  of refusing every action with "The sheet list has changed"
  ([#113](https://github.com/viell-dev/slop-calc-sheet-manager/issues/113)). Calc can move a
  sheet only by its name, so a move that would need the name of the sheet that does not come
  first is refused, with the two names it confuses. Calc's formulas still find the first of the
  two; renaming one of them avoids that.
- Test with LibreOffice 26.8.2.2 instead of 26.8.1.1 on Linux and Windows. LibreOffice 26.8.2
  fixes Calc's own Duplicate Sheet and Move or Copy Sheet, which in 26.8.0 and 26.8.1 copy
  formulas with relative sheet references incorrectly
  ([tdf#173608](https://bugs.documentfoundation.org/show_bug.cgi?id=173608)); the known issues
  now say so. The list's menu still leaves both commands to Calc's sheet tabs.
- Name each test build's stage in its GitHub release title
  ([#121](https://github.com/viell-dev/slop-calc-sheet-manager/issues/121)): alpha, beta, or
  release candidate, as in `0.1.0 beta (0.0.7)` and `0.1.0 rc (0.0.9)`, where the number in
  brackets is the build's own version. Versions, the **Pre-release** flag, and the update feeds
  work as before, and earlier titles such as `0.1.0 test build (0.0.4)` are unchanged. The
  [releases page](https://viell-dev.github.io/slop-calc-sheet-manager/guide/releases#test-builds)
  explains the stages.
- Check real keyboard and mouse input in a visible Windows window
  ([#114](https://github.com/viell-dev/slop-calc-sheet-manager/issues/114)). A new workflow, not
  yet required for merging, runs the real-input checks on GitHub's hosted Windows Server 2025
  runners: typing and shortcuts in the list, dragging sheets and cancelling with Esc, the menu by
  right click, Menu key and Shift+F10, Rename Sheet and Insert Sheet on the right-clicked row,
  undoing Hide Sheet, and the Rename Sheets dialog. No change to the extension itself.

Install the OXT manually over 0.0.6, restart LibreOffice when asked, and check its SHA-256 asset.
LibreOffice's Extension Manager offers only stable releases, and there is none yet, so later test
builds remain manual downloads. Known limits are in the
[known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues). The next
beta works on keeping the list's selection through Undo and Redo of its own moves
([#91](https://github.com/viell-dev/slop-calc-sheet-manager/issues/91)); the plan towards 0.1.0
is in [#93](https://github.com/viell-dev/slop-calc-sheet-manager/issues/93). A short usability
test on a later beta will be requested before the stable release.

## 0.0.6 - 2026-10-28

Alpha build following 0.0.5, adding batch rename.
Requires LibreOffice 26.2.1 or later with Python support.

- Rename two or more sheets at once
  ([#102](https://github.com/viell-dev/slop-calc-sheet-manager/issues/102)). For several targets,
  the list's context menu offers **Rename Sheets…** in Rename Sheet's place; one sheet keeps
  Calc's own Rename Sheet…. The dialog lists every current and new name, edits the selected row's
  name, and replaces literal, case-sensitive text in every new name with **Replace All**. It
  shows each problem before anything changes: empty names, characters Calc refuses, an
  apostrophe at either end, and names that another sheet has, will have, or that Calc can treat
  as the same. Swaps and cycles of names work. Rename is one undo step; it checks the sheets and
  permissions again before changing a name and reads every rename back. If Calc refuses a name,
  it undoes its own step and checks the old names, or says that it could not. The viewed sheet
  and Calc's selected tabs stay as they were, and the renamed sheets stay picked under their new
  names. Formulas, named ranges and charts follow the new names; sheet names written as text,
  such as in `INDIRECT`, do not change.

Install the OXT manually over 0.0.5, restart LibreOffice when asked, and check its SHA-256 asset.
Later alpha builds remain manual downloads. Known limits, including LibreOffice's own refusal of
some full-width names after a Find & Replace and sheet names written as text, are in the
[known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues). Optional
feedback on the rename dialog and the menu's sheet commands is welcome in
[#117](https://github.com/viell-dev/slop-calc-sheet-manager/issues/117).

## 0.0.5 - 2026-10-28

Alpha build following the 0.0.4 test build.
Requires LibreOffice 26.2.1 or later with Python support.

- Fix Rename Sheet from the list's menu renaming the previously viewed sheet instead of the
  right-clicked or picked one. Its dialog applies to the sheet viewed when confirmed, and Sheet
  Manager restored the earlier view while the dialog was open
  ([#100](https://github.com/viell-dev/slop-calc-sheet-manager/issues/100)). Calc now stays on a
  chosen command's targets, as after its own tab menu, even if its dialog is cancelled.
- Offer **Insert Sheet…**, **Delete Sheet…**, **Rename Sheet…** and **Hide Sheet** directly in
  the list's context menu, replacing **Sheet actions…** and its second, full Calc menu
  ([#101](https://github.com/viell-dev/slop-calc-sheet-manager/issues/101)). Insert and Rename
  act on one sheet; Delete and Hide act on every target. Show Sheet takes Hide's place for hidden
  targets, and the move actions and Help are unchanged. Each command checks its sheets and
  permissions again when it runs, and refuses renamed, replaced or hidden targets, and targets
  that became protected where the command does not allow that (Rename, Delete), without changing
  the view. Opening or closing the menu changes nothing in Calc. If Calc reports an error once a
  command has started, Calc stays on its targets and a message asks you to check them. Duplicate
  Sheet and Move or Copy Sheet stay on Calc's sheet tabs: LibreOffice 26.8.0 and 26.8.1 copy
  relative sheet references wrongly (tdf#173608), and the list moves sheets itself. Calc's sheet
  tabs keep their full menu for every other command.
- Replace the persistent selection-cleared infobar with a ten-second panel notice. Expiration
  keeps keyboard focus, current picks, and Calc's separate grouped-editing warning unchanged.
  Undo/Redo still clears picks conservatively; preserving verified move selections is tracked
  in [#91](https://github.com/viell-dev/slop-calc-sheet-manager/issues/91).
- Drop the guard that **Sheet actions…** placed on Calc's commands while its menu was open. In
  0.0.4 it could be left in place if the panel closed during the menu
  ([#63](https://github.com/viell-dev/slop-calc-sheet-manager/issues/63)); the list's menu now
  drops its pending command instead.
- Describe current development as alpha iteration, with no settled feature scope or scheduled
  stable release. Builds without an agreed stable target are titled with their own version and
  **alpha**, as this one is.

Install the OXT manually over 0.0.4, restart LibreOffice when asked, and check its SHA-256 asset.
LibreOffice's Extension Manager offers only published stable updates, and there is no stable
release yet, so later alpha builds remain manual downloads. Known limits, including conservative
selection clearing on Undo/Redo and LibreOffice's own defect in Duplicate Sheet and Move or Copy
Sheet, are in the
[known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues).

## Unpublished 0.1.0 preparation

This preparation was not published. Development continues in alpha; the earlier stable-release
plan is superseded. Its changes since 0.0.4 were first published in 0.0.5. Requires LibreOffice
26.2.1 or later with Python support.

- Find and select sheets in a vertical sidebar list, with full-width rows, keyboard navigation,
  and an indicator for the viewed sheet. List picks remain independent of Calc's grouped tabs.
- Drag one or more selected sheets any distance, or use Top, Up, Down and Bottom buttons,
  context actions or Alt shortcuts. Each extension move is one undo step, with permission and
  sheet-identity checks before acting and verified recovery if a move fails.
- Open Calc's customized sheet-tab menu through **Sheet actions…**. Wrong-target rename after
  the native dialog is under investigation in
  [#100](https://github.com/viell-dev/slop-calc-sheet-manager/issues/100).

Changes since the 0.0.4 test build:

- Keep new guide instructions marked **Unreleased** through release preparation and failed or
  abandoned publication. Published history controls their availability markers; documentation
  corrections still deploy independently of software versions and tags.
- Release the native sheet-menu dispatch guard even if its panel is disposed while the menu is
  open, so the surviving Calc window can still run ordinary commands after dismissal.
- Replace the persistent selection-cleared infobar with a ten-second panel notice. Expiration
  keeps keyboard focus, current picks, and Calc's separate grouped-editing warning unchanged.
  Undo/Redo still clears picks conservatively; preserving verified move selections is tracked
  in [#91](https://github.com/viell-dev/slop-calc-sheet-manager/issues/91).

Install alpha OXTs manually. LibreOffice's Extension Manager offers only published stable updates;
there is no stable release yet, and the unpublished 0.1.0 preparation will not be published as stable.
Restart LibreOffice when asked. Each release includes an OXT and SHA-256 checksum; test builds remain
manual downloads. See the [guide](https://viell-dev.github.io/slop-calc-sheet-manager/) for use,
compatibility, and known limits, including conservative selection clearing on Undo/Redo.
LibreOffice 26.8.0 and 26.8.1 still have a known formula-reference defect in their own Duplicate
Sheet and Move or Copy Sheet commands; see the guide before using those native copy commands.

## 0.0.4 - 2026-10-26

Third test build for 0.1.0, addressing feedback on 0.0.3.
Requires LibreOffice 26.2.1 or later with Python support.

- Opening the movement context menu keeps the viewed sheet and Calc tab selection unchanged.
  **Sheet actions…** opens Calc's customized menu when every target is visible; only that step
  temporarily targets its native tabs, with safe restoration after dismissal. Mixed visible
  and hidden targets instead offer safe Show/move actions without native grouping.
  Refused rapid repeats also leave the current view and list picks unchanged.
- Restore Top, Up, Down, and Bottom buttons above the list. They share the menu's permission,
  identity and undo checks, show refusal reasons, and support keyboard focus and activation.
  The grouped-editing warning remains a conditional footer.
- Keep row dividers aligned after scrolling and font/DPI changes by following actual native
  row geometry. Decorations stop at the content viewport instead of covering scrollbars, and
  fixed border pixels no longer get copied into rows by native scrolling. Horizontal scrolling
  of long names keeps decorations aligned across the whole viewport.

Install the OXT manually over 0.0.3, restart LibreOffice, and check its SHA-256 asset. Test builds
keep the stable update feed; later test builds remain manual downloads. Existing compatibility
and selection limits remain in the [known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues).

## 0.0.3 - 2026-10-25

Second test build for 0.1.0, focused on the sidebar's interaction and appearance.
Requires LibreOffice 26.2.1 or later with Python support.

- Click anywhere across a row to select it without switching sheets. Double-click or press
  Enter to activate it. Ctrl/Shift selection and keyboard navigation keep an independent range
  anchor through ordinary refreshes.
- Rows have full-width highlights, dividers, and more vertical space. The current-sheet arrow
  and tab-colour square sit separately to the left of the name. Dragging shows a stronger
  three-pixel insertion line with end markers.
- Move sheets from the context menu or with Alt+Home/Up/Down/End. The toolbar is removed, and the
  grouped-editing warning appears in a footer only while multiple Calc tabs are grouped.
- Right-click targets a row without selecting it. It uses the existing picked set when that row
  is already picked. Calc's customized menu is under **Sheet actions**; temporary native tab
  grouping is restored after dismissal where the original sheets can still be proved safe.
- **Sheet Manager Help** opens the project guide. The header's native `?` still opens
  LibreOffice's unavailable local help topic; this host limitation is documented in #81.

Install the OXT manually over 0.0.2 and check its SHA-256 asset. Test builds remain manual
downloads and keep stable updates enabled. Existing compatibility and conservative
selection-clearing limits still apply; see the [known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues).

## 0.0.2 - 2026-10-25

First test build for 0.1.0. This build is intended for testing with synthetic or backed-up
workbooks. It requires LibreOffice 26.2.1 or later with Python support.

- Find every sheet in a vertical sidebar list, with tab colours and active, hidden, protected,
  and scenario states identified.
- Click to activate a sheet, use Ctrl/Shift selection independently of Calc's grouped tabs, and
  navigate or search by typing with the keyboard.
- Move selected sheets by drag and drop or Top, Up, Down, and Bottom buttons, with Alt shortcuts,
  insertion feedback, and edge scrolling. Each extension move is one undo step.
- Follow changes from Calc tabs, menus, macros, other windows, undo and redo. A separate status
  identifies the Calc tabs affected by grouped cell editing.
- Use Calc's own sheet-tab menu for the picked sheets. Hidden-sheet Show and reorder operations
  check permissions, reject stale targets, and verify recovery after a failed operation.
- Install manually from the OXT asset and check its SHA-256 file. Test builds are marked
  **Pre-release**; installed copies keep stable updates enabled and later test builds are manual
  downloads.

Known limits include conservative selection clearing after uncertain structural changes,
full-tree property refresh costs on large workbooks, Ctrl+S moving focus to the sheet, and
native range/cursor limits after a rebuild or a refused held gesture. See
[Compatibility and known issues](https://viell-dev.github.io/slop-calc-sheet-manager/guide/known-issues)
and the [user guide](https://viell-dev.github.io/slop-calc-sheet-manager/) before use.

## Development history before 0.0.2

These notes record implementation and verification work before the first test build; they are
historical development notes, not earlier published releases.

- The list follows this window's selected Calc tabs even when the active sheet does not change.
  A status line identifies grouped Calc tabs separately from independent list picks. Observation
  pauses while the panel is hidden and resumes on reopening, preserving newer list input and
  stale-sheet safeguards ([#5](https://github.com/viell-dev/slop-calc-sheet-manager/issues/5)).
- Added a human release/download page with OXT and checksum links for stable and test builds,
  explained why LibreOffice's version ordering prevents direct SemVer prerelease suffixes, and
  removed the arbitrary `.90` patch reservation in favour of an explicit release flag. Corrected
  outdated feature status in the guide
  ([#73](https://github.com/viell-dev/slop-calc-sheet-manager/issues/73)).
- The release dry run waits for the native CI matrix's full time budget before refusing a build
  whose exact-commit checks have not finished
  ([#72](https://github.com/viell-dev/slop-calc-sheet-manager/issues/72)).
- Cursor restoration now follows the native tree's focused row rather than predicting its position
  from key callbacks. Ordinary rebuilds preserve navigation outside the selection; a refused held
  click restores its picks and, when any survive, returns the cursor to one of them
  ([#69](https://github.com/viell-dev/slop-calc-sheet-manager/issues/69)).
- Move-button enablement no longer consumes a pending ordinary edit notification, which could
  clear the list's picks at the next refresh
  ([#66](https://github.com/viell-dev/slop-calc-sheet-manager/issues/66)).
- Added Top, Up, Down, and Bottom buttons above the list, with Alt+Home/Up/Down/End
  shortcuts, disabled reasons in tooltips, and selection preserved for repeated moves. Each press
  uses the guarded reorder adapter and is one undo step
  ([#35](https://github.com/viell-dev/slop-calc-sheet-manager/issues/35)).
- The reorder adapter now refuses snapshots held across a sheet replacement, even when sheet names
  and retained handle names still match. Snapshots and list views share a document-owned structural
  monitor, and Undo or Redo requires a fresh snapshot
  ([#19](https://github.com/viell-dev/slop-calc-sheet-manager/issues/19)).
- Clean up partial list initialization and failed menu setup, consume owned keys after a handler
  error, and refuse Show Sheet while changes are being recorded. Type-ahead now cycles through
  sheets when their first letter is repeated. The guide and verification map cover the list,
  and optional desktop observations no longer act as a routine release gate.
- Added the sheet list to the panel: every sheet in document order with its tab colour and its
  active, hidden, protected, and scenario state. A click goes to a sheet; Ctrl+click and
  Shift+click select several without changing the active sheet. Selected sheets can be dragged,
  with an insertion line and auto-scroll, to a new place through the reorder layer, in one undo
  step; Esc cancels. Keys typed in the list stay out of the sheet while Calc's shortcuts keep
  working, and the sheet tab menu opens by right click, Menu key, or Shift+F10 for exactly the
  selected sheets ([#2](https://github.com/viell-dev/slop-calc-sheet-manager/issues/2)). A
  renamed sheet leaves the selection, and when sheets may have been added or removed, also by a
  macro that turns off undo or batches its changes, the list clears its selection and says so,
  rather than act on a sheet that was not selected
  ([#28](https://github.com/viell-dev/slop-calc-sheet-manager/issues/28)); a click ends any
  grouping of Calc's tabs ([#25](https://github.com/viell-dev/slop-calc-sheet-manager/issues/25));
  Calc no longer hangs when the list schedules a refresh during a change
  ([#55](https://github.com/viell-dev/slop-calc-sheet-manager/issues/55));
  showing hidden sheets needs undo and is undone on failure
  ([#27](https://github.com/viell-dev/slop-calc-sheet-manager/issues/27)); refreshing keeps the
  keyboard position ([#29](https://github.com/viell-dev/slop-calc-sheet-manager/issues/29)).
- Added real-input UI tests with gtk3 and gen, headless sheet list checks, and a manual checklist
  with a synthetic workbook for what automation cannot reach.
- Added checked release publication with versioned OXT/checksum assets, a read-only dry run, and
  stable/prerelease update feeds on GitHub Pages. Installed copies use the stable feed. No build
  has been published yet ([#6](https://github.com/viell-dev/slop-calc-sheet-manager/issues/6)).
- Added the reorder operation layer for drag/drop and Top, Up, Down, and Bottom: minimum-call
  planning, scenario blocks, permission checks, one undo step, and verified failure recovery.
  The sheet list's drag and drop uses it.
  Planning stays responsive in large workbooks; recovery preserves the user's previous action at a full
  undo stack, and view-restoration failures warn without undoing a verified move. Both success and
  rollback restore the view before unlocking controllers to avoid an intermediate repaint. Balanced groups
  work around Calc's undo-capacity defect
  ([#16](https://github.com/viell-dev/slop-calc-sheet-manager/issues/16)); embedded chart names
  retain Calc's native rename-on-move limitation
  ([#17](https://github.com/viell-dev/slop-calc-sheet-manager/issues/17)).
- Added an empty Sheet Manager deck to Calc's sidebar as the foundation for the sheet list.
- Fixed a crash when Shift, Ctrl, or Alt was pressed in Calc while the Sheet Manager deck was
  shown ([#18](https://github.com/viell-dev/slop-calc-sheet-manager/issues/18)).
- Added Windows development checks, durable LibreOffice download pins, and integration checks that
  reject crashes or fatal-error logs during shutdown.
- Avoided an intermittent LibreOffice crash in painted integration sessions by waiting a second
  before the tests close Writer ([#8](https://github.com/viell-dev/slop-calc-sheet-manager/issues/8),
  [#30](https://github.com/viell-dev/slop-calc-sheet-manager/issues/30)).
- Kept automatic dependency updates for the checks container on Python 3.12, the oldest supported
  version, and on the Node major version that CI uses.
- Added `.nvmrc`, so that nvm and fnm select the Node version CI uses for Pyright. The workflows
  install Node from it, and a unit test keeps it equal to the checks image's Node.
- Made the integration resize test use observed frame dimensions across gtk3 window layouts,
  retaining the exact 150-pixel frame and panel growth checks
  ([#9](https://github.com/viell-dev/slop-calc-sheet-manager/issues/9)).
- Split required Linux headless checks from non-required painted gtk3 jobs, added a manual soak
  with extension-free controls and crash backtraces, and extended the shutdown grace period to
  30 seconds. Image reuse now rebuilds for changed Dockerfiles or pins, and the checks image
  excludes unrelated build context ([#10](https://github.com/viell-dev/slop-calc-sheet-manager/issues/10)).
- Wait for two stable frame/panel measurements before the resize baseline, retaining exact
  150-pixel growth checks ([#9](https://github.com/viell-dev/slop-calc-sheet-manager/issues/9)).
- Keep diagnostic files separate for each integration session, clear stale runner artifacts, and
  continue soak measurements after missing or unreadable session results. Manual soaks use their
  own workflow, avoiding skipped checks with required job names.
- Asked contributors to say when an AI agent wrote or submitted an issue, pull request, or comment,
  and whether a person reviewed it.
- Required the painted gtk3 checks for merging again, after 180 painted sessions on `main` ran
  without a failure ([#32](https://github.com/viell-dev/slop-calc-sheet-manager/issues/32)).
- Added issue forms for bug reports, improvements, feature requests, and questions. The bug form
  asks for LibreOffice's copied version information, how LibreOffice was installed, and a workbook
  made for the report. The README now says which LibreOffice versions and environments are
  verified, expected to work, or unsupported
  ([#56](https://github.com/viell-dev/slop-calc-sheet-manager/issues/56)).
- Made the integration checks fail visibly instead of passing or hanging:
  - They keep LibreOffice's crash dumps, and fail a session whose office crashed even though it
    exited with status 0 on Windows
    ([#48](https://github.com/viell-dev/slop-calc-sheet-manager/issues/48)).
  - On Windows they close test workbooks on LibreOffice's main thread
    ([#47](https://github.com/viell-dev/slop-calc-sheet-manager/issues/47)).
  - They stop an office whose callback or terminate request stalls
    ([#50](https://github.com/viell-dev/slop-calc-sheet-manager/issues/50),
    [#40](https://github.com/viell-dev/slop-calc-sheet-manager/issues/40)).
  - They repeat the painted resize check's setup when the new window is maximized late
    ([#9](https://github.com/viell-dev/slop-calc-sheet-manager/issues/9)).
- Added a user guide at <https://viell-dev.github.io/slop-calc-sheet-manager/>, published with the
  update feeds. It covers installation, updates, removal, use, compatibility, troubleshooting, and
  reporting a problem, and says which version it describes. The page listing the feeds moved to
  `updates/`; the feed addresses are unchanged
  ([#56](https://github.com/viell-dev/slop-calc-sheet-manager/issues/56)).
- Checked that LibreOffice still converts files headlessly with the extension installed, and that
  removing the extension leaves no deck, panel, or installed copy behind. `docs/verification.md`
  maps each promise to the checks that verify it.

## 0.0.1 - Development baseline (unpublished)

- Initial development package for release-process dry runs. This is not a published release;
  the first feature release is planned as 0.1.0.

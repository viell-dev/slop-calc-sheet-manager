# Status and plans

The [release page](./releases.md) lists published builds and their stages; the notice above
identifies the build this guide describes. 0.1.0 is the first stable release, with the feature set
below, as agreed in its [release goal](https://github.com/viell-dev/slop-calc-sheet-manager/issues/120).
Requests for further capabilities are weighed one at a time in the
[issues](https://github.com/viell-dev/slop-calc-sheet-manager/issues). A person tries a candidate again before substantial changes to the
interface or main workflow are released as stable.

## What Sheet Manager includes

- **An installable extension.** It installs on LibreOffice 26.2.1 or later, and earlier versions
  refuse it. It can be removed cleanly. It uses the project's stable update feed for
  LibreOffice's Extension Manager updates.
- **A sheet list in Calc's sidebar.** It shows every sheet in tab order, with the
  viewed sheet, tab colours, hidden sheets, protection, and scenarios identified. Click a full-width
  row to select, double-click or Enter to switch, and Ctrl/Shift to select several. It refreshes
  after changes and follows this window's selected tabs even when its active sheet stays the same.
  A footer identifies grouped Calc tabs only while several are grouped; these can differ from picks.
- **Drag and drop.** It reaches a new order with the fewest moves and
  applies the whole change as one undo step. It checks permissions first, and recovers and
  verifies if a change fails part-way. It is tested against real LibreOffice on workbooks of up to
  1,000 sheets. Drag any selection to an insertion line; the list scrolls near its edges.
- **Move controls.** <Unreleased since="0.0.4" /> Use the top buttons or menu to move to top, up,
  down, or bottom in one undo step, with Alt+Home/Up/Down/End shortcuts and availability checks.
  Right-click targets the pointed row or existing picked set without changing picks or the viewed
  sheet.
  <Unreleased since="0.0.5" /> The menu also runs Calc's Insert, Delete, Rename and Hide sheet
  commands on exactly its targets. Insert, Delete and Rename leave Calc on the command's targets.
  <Unreleased since="0.0.10" /> After Hide, Sheet Manager restores the previous viewed sheet and
  the still-visible members of its tab group when it can verify them. If Hide hid the viewed
  sheet, Calc chooses another visible sheet. <Unreleased /> Tab Color sets the colour of the
  targeted sheets with Calc's dialog and, like Insert, Delete and Rename, leaves Calc on its
  targets, grouped when there are several. Calc's sheet tabs keep their full menu, and the list
  menu links to online help.
- **Batch rename.** <Unreleased since="0.0.6" /> Rename two or more picked sheets in one dialog:
  literal Find and Replace All across the new names, individual corrections, and every problem shown
  before anything changes. The renames are one undo step, and the sheets stay picked under their new
  names.
- **Manual-install downloads and update feeds.** Each published build includes an OXT and checksum.
  Installed copies use the stable feed; later test builds are downloaded manually.

## Releases

Check [Compatibility and known issues](./known-issues.md) before choosing a build. Each publication
follows the [release procedure](https://github.com/viell-dev/slop-calc-sheet-manager/blob/main/RELEASING.md).

- **Downloads.** Each release is an `.oxt` file with a checksum, published on
  [GitHub Releases](https://github.com/viell-dev/slop-calc-sheet-manager/releases).
- **Version numbers.** Releases have plain numbers such as `0.1.0`.
- **Test builds.** Every test build has a GitHub release marked **Pre-release**, with an OXT and
  checksum for manual installation. They are never offered automatically. Their numeric
  versions work around LibreOffice's incompatible prerelease ordering; see
  [Releases and test builds](./releases.md#version-numbers).

See [Install, update, and remove](./install.md).

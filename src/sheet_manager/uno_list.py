"""The sheet list: a flat TreeControl showing the document's sheets.

A single click selects a row; a double click or Enter goes to that sheet and leaves it as Calc's
only selected tab. Ctrl+click and Shift+click change the list's own selection. Picks can be dragged
to another place in the list through the reorder layer (``uno_reorder``). The list's selection
follows changes to this window's native tab selection, but the list groups Calc's tabs only to
run one of Calc's commands from its menu (see ``uno_menu``). A status line distinguishes that group
from list picks.

The list keeps the reorder layer's snapshot of the sheets it shows. A selected row survives a
refresh only while the sheet handle retained for it still has that row's name, so a sheet that
was deleted and recreated, or renamed and reused, drops out of the selection rather than passing
it to a different sheet. Drags, the menu, Show, and Rename Sheets check the same identity again
when they run. After its own verified batch rename, the list carries its picks, cursor, and
anchor to the new names through their retained handles (`selection.Selection.carry`); the
refresh counts only others' renames against its one-rename check.

Every listener only records state or posts work to the main thread: LibreOffice calls some
of them from other threads, without its solar mutex (#269), or in the middle of a change. The
exceptions here are the drag gesture's own checks (#264) and the mouse handlers, which read the
tree, the sheet handles and the document, and write a refused release's picks back, through
calls that lock for themselves, so that a gesture is decided and shown at once (`SheetList`,
#269). Both run without the solar mutex, so they read the structure monitor's generation but
never check the monitor, whose update needs that mutex (#284).

The tree. The list is a borderless `TreeControl`, so that it is a direct child of the panel
window, with a hidden root. With a hidden root, the tree peer mishandles every data-model change
event and re-parents all rows under the root, so nodes are never changed in place: a refresh
builds a new data model and restores the selection, scroll position, and keyboard cursor.
`uno_rows` paints the rows.

Colours (#141). `uno_theme` reads Calc's resolved document background and applies a readable
palette to the tree's native labels and row decorations. The tab observer's visible-view sample
(`uno_tabs`) updates it behind the same input, lock and replay barriers; no colour listener or
timer is added.

Refresh. Refreshing reads every sheet and rebuilds the tree on the main thread, so it is
rate-limited and retried after a failure (`refresh_schedule`); only a successful refresh marks the
list current. Rows can therefore be out of date when the user acts on them, so every action checks
its sheets when it runs, never against the cached rows. A drop plans against the snapshot of the
drag's start through `apply_order`, which refuses stale state, and is refused when the generation
moved during the drag.

Failed tree writes (#257, #265). Writing the picks takes several native calls, and one can fail
after others changed the tree, which then shows part of the write, or before any did, which
leaves the tree without the picks the user just chose. From a write's first call until the tree
shows the picks, `_shown` is None, and a failure leaves it so; a rebuild's new model, which
shows nothing selected, starts that state while there are picks to write. While it is None the
queued intake takes no native selection and commands act on no picks. The next intake settles
it (`_settle_shown`): if the tree shows exactly the picks, the record is known again. Anything
else may be part of a write or a selection made since, such as through accessibility, which the
list cannot tell apart, so it drops the picks, with the clearing notice, and queues a write that
clears the tree: restoring the picks could replace the user's latest selection, and taking the
rows could act on a sheet nobody picked. A refresh writes after its tab baseline, and a write
outside a refresh is retried as a failed refresh is (`RefreshSchedule.failed`). A write that can
leave only the picks or an empty tree, a repeated write of the one pick the tree shows or a
clear of a tree that shows nothing, keeps `_shown`, except at a refused release, where the tree
shows the native release's row (#315). The repeat keeps it only while no change the list did not
make has been counted since the tree last showed it (`_shown_at`): an accepted release's native
selection of another row, which a failure there left for the intake, is such a change (#316). A
refresh that loses the identity proof while the tree shows a native selection the intake has not
taken treats it the same way, with the clearing notice: it
was made against rows whose handles no longer prove their sheets. So does a refresh whose new model
replaced such a selection and that fails before showing it again in full: the picks it superseded
are dropped, and a queued write clears the rows the tree still shows, as settling does. Until a
write shows the picks again, toggles are held (below). Rows, their handles and their proof change
together once a new data model is shown, so a row of a refused model still maps to the handle it
was read with; and a rebuild does not need the cached nodes, which LibreOffice rejects after a
setter installed its model and then failed, for its scroll position. A failed `invalidate` after a
complete write is not retried: the tree and `_shown` agree, and the next write repaints. No native
trigger for these failures is known; LibreOffice's tree calls have failed only while the control
was being disposed.

Toggles (#288). A Ctrl+click toggles its row in the tree as soon as LibreOffice handles the
press, and the list's mouse listener, which VCL runs later from its queue (#269), toggles the
same row in the picks; Ctrl+Space toggles the cursor's row as the user sees it. Each is right
only while the tree shows the picks. Dropping picks, which a refresh does without any failure
when it loses the identity proof or finds a picked sheet renamed by another window, or a write
that leaves `_shown` None, breaks that for every press handled natively until the tree shows
the picks again, and its listener may still be queued: toggling then against the dropped picks
picked the row the user had just deselected. The list cannot see when a press was handled, but
the queue bounds it: a listener runs before any work posted after its press. It may also run
before work posted earlier, since VCL adds a window's listener call to that window's callback
event while one is queued (`VCLXWindowImpl::callBackAsync`). So each such change holds toggles
(`_hold_toggles`), and only work posted once the tree shows exactly the picks ends the hold
(`_toggles_shown`): a complete write, a rebuild's new model while nothing is picked, an
intake's take, an intake that finds the tree showing exactly the picks after a change it held
for (below), or a settled record. The listener of every press handled before then runs held,
and so may one that runs early, which costs a toggle but cannot invert one. While the hold
lasts, a Ctrl press without Shift, and Space unless the hold holds presses alone (below), pick
nothing and drop any picks left, with the notice: those a failed write left, or that a press
that does not toggle, or a key, picked after the drop. Keeping them could keep a row the user
saw selected and toggled off. They ask for the write, and a press moves the cursor and the
anchor to its row, as a toggle does. Each such refusal holds toggles again until that write
has shown the picks, also when it found no picks to drop: the tree then shows the refused
toggle, and another press handled before the write would toggle against picks that lack it
(#291). Rules on state cannot do this: a refresh between the
native toggle and its listener can drop the picks and write the empty tree, leaving the record
known before the listener runs, and settling over a tree the toggle emptied knows it at once. A
plain or Shift press sets the picks rather than toggling a row, so a drop cannot invert it.
Each hold is a new token, so that a release posted for an earlier one does not end it. A hold
adds no native call: it and its release are posted work, and the write a held toggle asks for
is the one any toggle asks for.

Waiting selections (#280, #291). The tree also shows other rows than the picks without a drop:
after a key changed the picks, until its queued write runs, and after a native selection that
no owned handler sees, such as one made through accessibility, until the queued intake takes
it. A key whose picks the tree does not show yet holds presses (`_hold_toggles`): a Ctrl+click
handled before the write toggled a row of the tree as it was. Keys typed ahead act on the picks
the keys changed, so the key's hold leaves Space free, unless a hold that holds Space is on: a
key after a refusal or a drop, before its write, leaves that hold as it is, since the tree still
shows rows the picks lack, and Ctrl+Space would toggle the cursor's row against them. The
intake that the tab sample or a refresh defers records the rows it found (`_deferred`) until it
runs; a drop or a refused toggle ends the record sooner, since the intake then takes nothing.
A refused toggle and a drop of picks or of a waiting selection hold toggles, Space included,
which covers what the record held; only a drop with nothing picked and no selection waiting
ends it without a hold, as such a drop held nothing before (#288). The press listener
and the key handler read the record once, before any UNO call, through which queued work,
that intake included, can run inside them. A Ctrl press's listener that runs before it was
pressed before it looked, so it toggles only if toggling its row against the picks gives
exactly those rows, as when the sample came between that press's own native toggle and its
listener (#85); otherwise the user toggled a row of a selection the list has not taken, and the
press is held (`_toggle_held`), with the notice if the intake found rows, which the press's
write clears. While such an intake waits, Space does not toggle, and a Ctrl+Up, Ctrl+Down or
other cursor key with Ctrl, which keeps the picks, or with Shift too adds a range to them, is
held as Space is: its write would show the older picks over the waiting selection. An intake
that finds the tree changed since it was deferred holds presses alone: a press handled in
between toggled a row of the tree it is about to take, and the listener, queued behind it,
would toggle that row again. A listener that VCL runs ahead of the intake although it was
pressed after the intake looked is judged as pressed before. A refresh that renames or reorders
the rows cannot show a waiting selection again, and the intake refuses it, so the refresh drops
the picks it superseded, with the notice, rather than write them over it (#280); the rebuild
then writes the empty picks with its own write. It cannot tell such a selection from a press's
own native effect whose listener is still queued, so it drops the picks then too, and holds
toggles: a Ctrl press's listener is then refused, while a plain or right press on a row that the
press hold keeps still acts (Rows under the pointer, #293). Before any intake has seen a waiting
selection, and for a Ctrl+Shift press, a right press or a listener that VCL runs early after one
has, the list counts the tree's changes it did not make (next section).

Unowned changes (#294). Before #294, the list did not count native selection changes it did not
make. A selection made through accessibility reaches no owned handler, so until the intake took
it, a Ctrl press toggled against the older picks, a Ctrl+Shift press added its range to them, and
a Ctrl key's or a right press's write showed them over the newer selection for a command to act
on. The tree's accessible context sends nothing for such a selection. A listener reading the
tree cannot tell it from a write that erased a press's toggle (both measured with 26.8.2.2 on
#294). The toolkit's selection listener on the tree's peer (`_Selections`) is notified once for
each row whose selection changes, inside the call that changes it, on that call's thread and
with the solar mutex held: an assistive call, VCL's handling of a press, or the list's own write.
The list marks its own writes (`_OwnWrites`) and counts every other change
(`tree_selection_changed`, `_unowned`). `_accounted` is the count when the tree last showed exactly
the picks, or when the list last set the whole selection, which its queued write then shows over
every change counted before. The difference is the changes the list has not taken. A complete
write accounts for those counted before it began, leaving changes from another thread during
the write unaccounted. It records how many of the earlier changes it overwrote
(`_account_write`); so does a rebuild's model while nothing is picked. The intake's take, a
deferred intake's finding the tree showing exactly the picks, a settled record, two tab samples
in a row that find the tree showing exactly the picks, a plain or Shift key or Ctrl+A, a refusal,
an accepted Ctrl press and a plain press's own share (below) account too, each with the count it
read before the tree or at the input, and clear that record (`_account`). Accounting never makes
input act on a different set of picks from the one it would have used before #294. A listener whose
press's change was counted before the point sees less than its own share and is refused, unless
changes counted after the point make up the difference. If they do, the listener acts as it would
have before #294. An accounting point must preserve a refusal when a listener is still queued and an
assistive change has undone its press's change. Otherwise a later change could pass for that press's
own. A write, a rebuild's model, a take, a settled record, a key, Ctrl+A, a refusal and a press
show, or queue a write that shows, the picks over every change they account for, and a deferred
intake's finding comes after the hold that intake made (#291). One tab sample that finds the tree
showing the picks proves nothing about a listener queued behind it. Only the tab observer's timer
marks and compares such samples (`pending_native_picks`): it posts its next tick only after one has
run, so when the next finds the same, with nothing counted and no input of the list's since,
every listener queued before the first has run, and a press handled in between was counted or
changed nothing. A refresh's intake or the observer's acknowledgement of input runs in no such
order, so it neither marks nor compares; the input count in the mark is a guard beyond the
timer's order. A held press (#293, #299) accounts for nothing; the write it asks for does. A
refresh that shows a waiting selection again restores the counts from before it
(`_show_native`). The press listener and the key handler read the count, with the record and what
the engine's add mode and the plain share need, once, before any UNO call.

VCL's selection engine handles a press of the left button alone before its listener runs
(`SelectionEngine::SelMouseButtonDown`, `SvImpLBox::MouseButtonDown`, read in 26.8.3.1; add mode,
the click counts and the middle button measured with real input on gtk3 and gen, #294, #328). It
changes nothing for a click count above 1, as for a double or triple click's later presses, with
Alt, or off a row, the gutter left of the rows' native hit area included (#342). A
Ctrl press toggles its row, except in add mode, which a Ctrl+Shift press starts and a plain or a
Shift press ends: there a Ctrl press on an unselected row only moves the cursor. A Ctrl+Shift press
adds the rows from the tree's own anchor that it did not show, and removes none, and a right or
middle press changes nothing. The listener follows add mode from the presses it handles, in the
order they came (`_follow_engine`), and judges a row unselected by the picks. So a Ctrl press whose
own share is one change toggles only when that is all that is unaccounted, and then accounts for it;
one whose share is none toggles only when nothing is, and holds toggles, Space included, until its
write, since the tree did not toggle the row. So does one whose share is one when nothing is
unaccounted and the last accounting point is a complete write or a rebuild's model that overwrote
exactly one change: that change was this press's own, which the write erased, as when VCL runs a
plain click's listener before it handles the next press and that listener's write lands between the
press and its listener (#44). Any other accounting point since, such as a take, a key that sets the
selection or a refusal, clears that record, and a write that overwrote more records more than one
change: the press is then refused, since a take includes its toggle, which the listener would toggle
again. A Ctrl+Shift press adds its range only when as many rows as the tree's range adds are
unaccounted, or none are, as after the list's own write, intake or refusal accounted since the
press; a range added twice is added once. A write of the list's leaves the tree no anchor when the
tree showed a selected row (`SvImpLBox::SelAllDestrAnch`), and the tree then makes one at its
cursor for its next range (`ImpLBSelEng::CreateAnchor`, read in 26.8.2.2): `_range_start`, the row
where the list's last write, or VCL's paint of a tree that had none, put the tree's cursor. The
list's own cursor does not say: the tree announces the press's move of its cursor to the pressed
row, before the listener runs, unless it is in add mode. The tree's range from there adds the rows
that it did not show and, without an earlier anchor, removes none. A second range press before the
write ranges from the first's anchor: when its range shrinks or replaces the first's, the tree
deselects rows too, so the count exceeds the rows it adds and the press is refused. When it
extends the first's, the count matches the rows it adds and the list adds the range without a
notice. The list's range adds the rows from its anchor. A plain or Ctrl press, Ctrl+Space and
a plain key set the list's anchor at the cursor; a Shift range keeps it at its start with every row
up to the cursor picked, which the tree's range from the cursor adds to alike; and a Ctrl key with
a cursor key moves the anchor to the cursor, as VCL's own handling of that key drops its anchor
(#313). A refresh that drops a pick, whose row a range from the older anchor may include, drops the
anchor too (#321), and a range press of a list without an anchor starts at `_range_start`. While the
picks are the record the write showed, every row between the list's anchor and the tree's cursor is
a pick, and the two ranges add the same rows, provided the anchor is a pick itself: a refusal that
finds no picks to drop leaves the anchor where it was, while its write shows the cursor at the
refused row (#392). A sheet that another window moved between them since the write, or out from
between them, is in one of the two ranges alone, so the tree adds other rows than the list: the list
adds its own range, which the write shows, and the press is unread (#352). Until its write, the
record is unknown, so that a command or a drag writes the picks and acts on nothing (`_picks_at`),
rather than act on a row the tree did not show. So the listener compares the count with the rows the
tree's range adds only for a press that the engine handled, whose listener starts from the record
that a write showed with the cursor, and from an anchor among the picks. A press the engine skipped,
as a double click's second, ranged nowhere in the tree. Other input since the write can leave the
picks or the list's anchor other than the tree showed when it ranged: a listener that changed the
picks without a write, as an earlier range press's; a key, which runs ahead of queued listeners, as
Space or Ctrl+Space after a Shift key, which moves the list's anchor and not the tree's cursor; or
an intake, which takes the tree's own selection for the record. Then, and before a write has put the
tree's cursor, as after a rebuild, also one run inside the press's listener, the count compares with
the rows the list adds. So it does from the listener of a plain or Ctrl press, which with its
release may have moved the tree's cursor natively, until a write shows the cursor again
(`_range_moved`, which keys and intakes set too), also when a held press on a pick leaves its write
for the release or the drag's end (#359): a click on Charlie and a Ctrl+Shift+click on Echo, both
handled before the first listener, range from Charlie in the tree, not from the cursor of the write
before them. That is not exact when an older write lands between a press and its listener: the write
puts the tree's cursor back at the list's, as `_range_start` then says, and a range press handled
after it ranges from there, while the listener still marks the cursor moved, so the count compares
with the list's range. Taking the pressed row as the tree's cursor would also be inexact. The
listener reads that mark, the record and `_range_start` before its native calls, and the anchor and
the picks after them, while a UNO call can let queued work run: a key, an intake, a plain or Ctrl
press's listener or a write run inside those calls sets or clears the mark, which advances
`_range_revision`, and the count then compares with the list's range too. A write sets the mark
before its first native call and clears it once `select` has put the tree's cursor, so a write that
fails after moving the list's anchor leaves it set. Following Calc's tabs there, for one, writes the
picks again with the anchor elsewhere and clears the mark; a range press's listener there changes
the picks. The anchors can still differ when the tree moves its cursor without the
list outside a press, as assistive technology might. A range from the other anchor that happens to
add as many rows is accepted, and otherwise the press is refused. When another window moved a
sheet as above, the list accepts the press if the count matches the tree's range and refuses it
if the count matches only the list's range. If accepted, the record stays unknown until the write
when the two ranges add different rows. A range press whose listener runs a refresh that rebuilds
the rows ranges from no row of them. Before #352, the tree's old cursor index could name another row
or raise `IndexError` if there was no row at that index. A Shift or Ctrl+Shift press that the tree
handles before the write of a key that moves the cursor or the anchor, or whose listener runs after
such a key although it was pressed before, ranges natively from the cursor the tree showed then,
while the list would range from the anchor the key moved: such a key, or one that is refused, holds
range presses until a write has shown the cursor (`_hold_ranges`), except Space and Ctrl+Space after
a Shift key, which move the anchor and hold nothing (#390); the listener of each that runs held
refuses its range as a held toggle is, holding toggles too, since the tree shows rows the press
selected that the picks lack. A refused range press moves the anchor to its row before the refusal's
write shows the cursor, unless it finds no picks to drop (#392), so it holds range presses too. A
plain cursor key and type-ahead's jump move the anchor with the cursor as well, and hold range
presses in the same way, also when they leave both on their row (#326). A plain press
on a row the record does not show leaves the tree showing that row alone, which takes at least one
change for each row of `_shown` and one for its own, counted from when the tree showed `_shown`
(`_shown_at`); its listener accounts for up to that many, so that a Ctrl press handled before that
listener ran, as when the user clicks ahead while LibreOffice is busy, still sees its own change
alone (#44). A write that lands between the press and its listener moves `_shown_at` past the press,
and the share then covers changes made after that write; a drag from a row the tree selected without
the record leaves the selection as it was, and the share can cover one change made after it. Either
way a listener queued behind it can take a later change for its own and act as it would have before
#294. The list cannot tell such a write from one before the press, as after a click on a selected
row, whose release deselects and selects it again natively: skipping the share after every write
that overwrote changes refused #44's real-input sequence on gtk3. Space, a cursor key with Ctrl and
a right press act only when nothing is unaccounted. Otherwise each is refused as a held toggle is
(`_toggle_held_off`): the picks go, with the notice, the cursor moves, and a right press's menu
targets its row alone. Plain and Shift presses and the other keys set the picks as before.

The list can refuse input that would otherwise give the intended result. These cases include the
list taking the tree's selection between a Ctrl press's native handling and its listener, or a write
or rebuild there that overwrote other changes too; two presses other than a plain one, or a press
and an assistive change, handled natively before the first listener, and a plain press and a Ctrl
press so handled when a write of the list's lands between the plain press and its listener, which
then accounts for the Ctrl press's change; a key that sets the selection, or Ctrl+A, between a Ctrl
press and its listener, also when it leaves the picks as they were; Space, a Ctrl key or a right
press after a press's or release's native change and before the list's write that follows it, or
after a write that failed partway; an assistive deselection and reselection that cancel out, until
two tab samples have found the tree showing the picks; and a Shift or Ctrl+Shift press that the
range hold refuses (#313, #326): one handled before the write of a Ctrl key with a cursor key that
moved the cursor or the anchor or was refused, of a plain cursor key or type-ahead's jump, also one
that moved nothing, or of a refused range press, or whose listener runs after such a key; one
handled after that write whose listener VCL runs ahead of the hold's posted end; and, once, one made
after a cursor write failed before it showed the cursor and left the hold on until a later write, or
after an intake took a selection that a write left in the tree (#307). The only native calls added
are the listener's registration and removal, beside the other listeners', and the press's hit test
(#342). The counts are Python state. Each notification crosses into Python, which makes a write
that changes many rows take about 1.6 times as long. Writing 1,000 picks took about 80 ms instead
of 50 on an idle machine (#294).

Newer changes (#307). The count tells a queued write when the tree may show a change newer than the
input whose picks it shows: an assistive selection made after a key or a press's native handling and
before that write, which the write overwrote, and a command then acted on the input's picks. A key
accounts for every change at once, and a press listener, or a plain press's release listener, reads
the count before any UNO call (`_input_seen`), so a change counted later came after that input; a
release that selects nothing natively reads none as its own (#329). An input also marks changes
it saw and did not claim (`_unclaimed`), since they may have come between its native handling and
its listener: a plain or Shift press's beyond its share, a release's that narrows the picks to the
pressed row, and a refusal's besides its input's own or a deferred intake's rows. A plain press's
share is a change for each row of `_shown` and one for its own, a Shift press's one for each row of
`_shown` and of the range that the tree selected, each counted from `_shown_at`. That range starts
at the tree's cursor (`_range_start`), since the list's write left the tree no anchor: after a
range, at the range's end, so a Shift press that shrinks or crosses the range changes more rows in
the tree than it picks. Counting the picks alone refused every such click (#349). Each claims what
its share covers, also what an earlier input left unclaimed, since its native press deselected every
row; so does a Ctrl toggle whose own change is all that is unaccounted. Only then the write reads
the tree (one `getSelection` in posted work, `_overtaken`). If the tree shows exactly the picks, it
goes ahead.

Otherwise it writes nothing, and one state says what the intake may then make of the tree
(`_Intake`). It takes the tree only after inputs that left it showing what the list read: keys
other than Space and Ctrl+Space, which change nothing natively; plain presses that the engine
handled, and a Ctrl+Shift one whose range in the tree adds the rows the list's adds; a Shift press
whose changes fit its share and whose range in the tree is the picks; a Ctrl press whose toggle the
tree shows; a release that narrows the picks, or that nothing was counted with since the press's
listener. Then the intake takes whatever the tree shows, also the record itself, which an intake
that takes changes alone would not see as one. Every other input since the tree last showed the
record left the tree showing otherwise than the list reads it (`_unread`): Space and Ctrl+Space,
whose toggle the tree shows only at their write; a refused toggle's native change, a held
press's, a Ctrl press's that the tree does not show, as a Ctrl+double-click's second, a
Shift press's beyond its share, which may be a range from another cursor than the list's, as before
a key's write (#326), or whose range in the tree is not the picks (#349), a Ctrl+Shift press's
whose range in the tree adds other rows than the list's (#352), the native release of a
click released over another row, also one handled before the listener of a plain press that kept the
picks, which then finds changes unaccounted; a change counted between a Shift or Ctrl press's
listener and its release's (#329); a right press, whose record may still match the picks for its
menu; and a middle press, which changes nothing in the tree but queues a write that holds back the
intake of a newer change (#352). Then the record is unknown, and the intake settles it, dropping the
picks with the notice, and a right press's menu targets the pressed row alone (`_open_menu`). The
intake is posted behind every listener queued before the write, so that a queued press's listener
acts on its own change first and its write then shows its picks. The intake takes at once, as a
command does. A press handled since the write is judged by the count against what it took. A
complete write, a take and a settled record end the mark and that state, and a plain or Shift key or
Ctrl+A, each newer than every change it read, ends the mark; a write of no picks only clears and is
not checked; an open menu is left to the menu; a held press's write is checked, and the intake waits
for its release. An overtaken write shows no cursor, and the list's cursor and anchor stay where the
input put them, while the tree's stayed, also when the intake takes the tree: range presses are held
from that intake, whether it takes or finds another write queued, until a write shows the cursor
(#313), and the next key moves from the list's cursor.

These rules have costs in cases where the list acted correctly before #294. An assistive change can
replace the input's picks even when they already agree with it, as when accessibility adds a row
after Ctrl+A. An overtaken write leaves changes it would have overwritten before #307 unaccounted.
The count can then cause Space, a Ctrl key or a press other than a plain one to be refused, as when
a second press is handled natively after a key and before its write. An overtaken write after an
input that the list does not read as the tree shows it drops the picks. This can follow a
Shift+click handled before a key's write, Space or Ctrl+Space, so an assistive selection made right
after Space is dropped too. It can also follow a click on a pick whose listener found changes
unaccounted, as after its release was handled first, or as a double click's second press after an
assistive selection made before its listeners. The list also refuses one range press after an
overtaken write or a take.

These cases still act as the list did before #294 (#323). A refresh that runs while a queued write
waits reads no waiting selection and writes the picks. A type-ahead chooses and writes its picks in
the same queued work. A write that lands between a press and its listener, including a refusal's
clearing write, overwrites an assistive change made after the press. The listener then acts on its
press. A command run before the input's write, or while a press is held after it, acts on the
input's picks. A press or plain release listener that picks nothing still reads the count, so a
later key write shows the key's picks over a change counted before that listener. A write of no
picks, as after Ctrl+Space unpicks the last pick, clears a newer change with no notice. A change
counted between a held click's native release and its listener can also be overwritten. A Shift
press's share can cover a later change that fits within it.

Pointer input. A left press picks at once and keeps the pressed sheet's handle. A plain press
on a picked row keeps the other picks, so that they can be dragged together, unless toggles are
held, and its gesture starts no drag if its listener found a change of the tree unaccounted and
it kept other picks (Drags before the press's listener, below); its release in the
same row narrows the picks to that sheet, and only the release of a double click's second press
activates it. Both act only on the pressed sheet, still in that row (#28). If a refresh during
the press moved the sheet or showed another under its name, the release has no effect at all:
the list writes its own refs back, whatever the tree selected on release, so a newer pick made
meanwhile, by following Calc or by keyboard, stays.
While a press is held, a refresh does not take the tree's selection as the user's; the press and
release handlers do. A selected row's native release moves the tree's cursor to the row under
the pointer before the queued mouse listener runs (measured with 26.2.1.2 and 26.8.2.2, gtk3 and
gen), and the supported toolkit and controller interfaces offer no sidebar pre-release hook. The
list never takes that late row: native cursor events are ignored while a press is held, and
owned keys move the list's own cursor. Never let a native cursor event during a held press reach
the cursor: #70's first observer did, and the late release then moved the cursor and the next
toggle onto the wrong row. Refusing the gesture therefore keeps the list's cursor while it is
still its sheet, also outside the picks, and keeps newer picks (#71). A refresh during the press
keeps it on the row of a sheet renamed since (#327). Only when that sheet is gone does a surviving
pick take the cursor: one lost after the last refresh goes to the pick under the pressed name,
unless a refresh that dropped every pick voided the press, after which that pick may be a
replacement, or else to the first; the listener reads no handle for it. A release names only the
button released, so only the left button's ends the press. The listener writes the picks back with
the tree's cursor on a pick, making the native calls it made before; the write it queues shows an
unpicked cursor, whose clear the listener does not make, and that write's failure leaves the
record unknown (#257). The listener marks the record unknown before it writes, because the native
release has selected the row under the pointer, which the record does not say (#315). It puts
back only the cursor it set for its write: work that its calls let run may have moved it since.

Rows under the pointer (#293). The tree handles a press on the rows it shows then, but the mouse
listener, which VCL runs later from its queue (#269), maps the event's position to a row as the
list shows it when the listener runs. A rebuild in between can put another sheet there, after a
sheet was moved, inserted, deleted or renamed, or when the scroll position may differ: the
listener then picked, toggled, activated or targeted a menu at a sheet the user never pressed. By
the queue order that toggles rely on (above), such a rebuild holds presses (`_hold_presses`) from
before it shows its model, and posts the end of the hold as it returns (`_release_presses`):
every listener whose press was handled before then runs held, and so may one that VCL runs early.
The hold keeps a row's name if every row list shown since the hold began had it there. It keeps
no name when the restored scroll position can differ: the restore shows the old top row at the
top where it can, so the top row must keep its name and its index, and the position must be
read. It cannot where that would leave lines empty below the last row, as on a list that got
shorter near its end, or that shows more rows once a long name and its horizontal scrollbar went:
the last rows then fill the view, and the rows end further up (`SvImpLBox::MakeVisible`,
`FillView`). So once the new model is shown, also when the restore or a later call fails, the
rebuild reads the position again and holds every row if it moved or cannot be read.
A held press without Shift on a row whose name the hold keeps acts as usual: on whichever of
those lists the user pressed, the row showed that name. A Shift press extends a range through
rows that may have changed. Any other held press counts as one outside the rows: a left press
picks nothing and drops the picks, which its native effect superseded in the tree, with the
notice, so its release does nothing, and a right press opens no menu. Names compared row by row
cannot tell a rename in place from another sheet moved into the row, so a press on a renamed row
is refused too. A refresh that keeps every row's name holds nothing new, even when it loses the
identity proof: the press acts on the sheet under that name, as a press after the refresh would,
and a drop of picks there holds toggles (above). A refresh that keeps the rows also posts the end
of a hold whose post failed.

Scrolling under the pointer (#299). The tree also scrolls between a press and its listener
without a rebuild: a key's queued write shows the cursor, and the wheel, the scrollbar or a resize
scroll it with no list code running. So the list keeps the position that presses map through, the
first row's offset and the row height as it last saw them, and changes it only together with a
hold of every row whose end it posts at once (`_saw_position`). It sees the position where it
reads it anyway: in a rebuild's second read, now taken whenever the new rows show; in each paint,
which shows the rows where the user sees them; and in the press listener's own read. A write that
shows the cursor, a key's, type-ahead's or the keyboard menu's, reads it before and after it
scrolls (`_show_row`), so that its scroll cannot bring back rows that the wheel moved unseen. A
listener whose press was handled before such a change runs held. One that finds the rows at
another position than the list saw last holds every row itself, its own press included, since it
cannot tell whether the press came before the scroll; it decides its press before it posts the
hold's end. Each is a refusal, never a press on another sheet, and a press made once the list has
painted the scrolled rows acts. By reading the 26.8.2.2 sources, the wheel and the scroll bar
paint within their own handling (`ScrollBar::DoScroll`, `SvImpLBox::ScrollUpDownHdl`, then
`PaintImmediately`), so the paint notes their scroll before any listener runs; `MakeVisible`,
`FillView` and a resize only invalidate, and the listener's comparison covers them until VCL
paints. The listener and the paint compare the reads they map and draw with, so neither makes a
native call for this; each can post the end of a hold. The write's reads are two `getNodeRect`
calls in posted work, and a failed read holds every row and keeps the old position. A drag's
autoscroll needs nothing: no press is made while the button is held. A press made between two
scrolls that VCL paints only later, such as two resizes, that leave the rows where the list last
saw them is not seen: the list cannot tell that the rows moved and came back (#305).

Drags before the press's listener (#295, #304, #318). VCL recognizes a drag gesture within its
handling of the pointer's motion (#264), so the gesture can come before its press's listener.
After a rebuild, the tree no longer shows the row the press selected, and the gesture carried the
picks the rebuild wrote instead. So no drag starts while presses are held: the press's listener
decides the press, held, and the user drags again. A refresh that drops the picks a waiting
selection superseded (#280) refuses many of these drags too, but it cannot see the press's
selection while an earlier click's press is still held, and its rebuild then writes that click's
pick. A selection key's or type-ahead's pick made before the press was carried the same way: its
queued write showed it over the press's row, or, before that write, the intake took nothing and
the record held it (#304). So no drag starts while a toggle or range hold waits for its write or
for its posted end either: a key or type-ahead that changes the picks or moves the cursor holds
one until work posted once a write has shown them has run (`tree_key`, `type_ahead`). A write
left undone for a newer change of the tree (#307) leaves the press's selection to the intake.
Nor does a drag start while a selection write is queued, when the intake takes nothing, unless
every change of the tree counted so far is accounted for, as by this press's own listener
(#294): an earlier click's listener that ran between the press and the gesture left its pick in
the record. Nor does one start inside a mouse listener with a change unaccounted: the intake takes
nothing there either, and that listener may not yet have decided or marked its press (#334). Its
UNO calls may let other work run (`_Mouse._handle`), the gesture included, though no gesture is
known to have run there natively. A plain press handled while toggles are held picks its row alone,
rather than keep other picks for a drag that the tree may not have shown when it handled the press.
One whose listener finds a change of the tree unaccounted keeps them, but its gesture starts no drag
(`_Press.unshown`): the tree may have selected the pressed row alone, as after a selection made
through accessibility replaced the picks, and the press's write then showed the others again for
the drag to carry (#334). The listener cannot tell such a change from the click's own release,
handled before it, after which a release over another row keeps the picks, as at human speed; a
gesture comes before any release. A press whose
listener fails, wherever the failure falls, is left undecided by the mouse listener's guard,
outside the rows and voided (`press_failed`): its gesture starts nothing, rather than carry the
picks that the guard's write shows over the press, and its release does nothing (#318). Neither
does the gesture of a press during which the list dropped every pick. A key typed while the
button is held, after the press's listener ran, holds the gesture as any key does. The gesture reads
only Python state for these rules. It can refuse a drag from the intended sheet in the moment after
a key or type-ahead, also from a press whose listener ran before the key's write; one after a
refusal or a drop of picks, until its write's posted end; one after a Shift+click's listener and
before its write, which leaves the Shift press's change unaccounted; and one from the second of two
presses handled before the first one's listener ran, whose own change neither listener's share
covers. A press on a picked row whose listener found a change unaccounted that left the picks shown,
such as a row selected through accessibility elsewhere, or a Shift+click's change when VCL ran that
listener ahead of the Shift+click's write, starts no drag. A write that holds nothing and lands
between the press and the gesture, of a key that leaves the picks as the tree shows them, such as
Ctrl+Home on the first row, Shift+End on the last or Shift+Up inside the picks, or of an earlier
click, finds the press's change counted after the input it writes for, and leaves the tree as it is
(Newer changes, #307): the drag carries the pressed sheet, or nothing after Space or Ctrl+Space,
whose toggle the tree shows only at its write. Toggle and range holds outlast such a write until a
later write or take shows the picks and the cursor: until then a drag between a later press's
listener and its write is refused, and a plain press while toggles are held picks its row alone.

Last, a drag carries the picks only if the sheet the user pressed for it is one of them (#335). VCL
reports the press's own position as the gesture's origin, in the tree's pixels, the point the
press's mouse event has (`ImplHandleMouseEvent`). The origin maps through `_position`, as presses
map, to the sheet that a press made there since the rows last moved has pressed: a scroll or rebuild
the list has seen since a press holds presses until after that press's listeners. A press whose
listener has run keeps its record, with its sheet and point, until its release's listener runs. A
gesture from that point may be that press's own, made after the rows moved under the held button, as
by the wheel, a taller view or a refresh, once the hold their change began has ended. Or it may be a
later press's at the same pixel, made after the release and before the release's listener ran, which
VCL counts as a new click once the double-click time has passed. Nothing the gesture has tells them
apart, so both sheets must be picks (`_pressed_sheets`, #386's review). The cost is that a drag from
a held press after the rows moved under it starts nothing unless the sheet now under the press is a
pick too. The same check prevents a later press on an unpicked sheet from dragging the held press's
sheet. The gesture reads only Python state. If it refuses the drag, the press's listener still
decides the press. This can happen when a write of an earlier input's picks lands over a press that
changed nothing in the tree, so the drag cannot carry picks from a row the user did not pick. For
example, a refresh can keep the rows and write the picks between an earlier click's listener and the
gesture (#323). An earlier click's write can also land after a press on a row a write had just shown
selected. A press in the gutter also changes nothing natively (#342), so its gesture can be refused
before the press's listener runs. The gesture also refuses a drag from a pick that a Ctrl+press
has just deselected, and a drag from below the last row, even after the press's listener.
A drag from any pick, in its label or its gutter, carries every pick. The drag still carries all
picks if a write shows them between the press and gesture, as when the release of an escaped drag
(below) has narrowed the tree to the pressed row and its write shows the picks again. The drag
carries what it would have carried without the race, because the gesture cannot tell it apart from
an ordinary drag that comes before its press's listener. One exception remains (#391): a
Ctrl+press in the gutter of a pick changes nothing natively, and the list toggles that pick off only
in the press's listener. A gesture before that listener still finds the pressed sheet among the
picks, and the drag carries them all, that sheet included. The gesture's event has the modifiers
of the motion, not of the press, and a plain press in a pick's gutter must still drag the picks.
Refusing a gesture whose event still has Ctrl held would miss a Ctrl released before that motion,
and would refuse drags that the press's listener allows: a Ctrl+press on the label of a row that is
not picked, which adds that row, a Ctrl+Shift+press that adds a range, and a plain press with Ctrl
pressed before the motion. In the gutter of a row that is not picked, the gesture already refuses
the drag before the listener. The event's modifiers are also VCL's key codes (`KEY_MOD1`), not
`KeyModifier`'s. So the exception stays a known limit.

The release after a drag (#356). A plain press on a selected row leaves VCL's selection engine
waiting for the button's release, which then selects that row alone (`WAIT_UPEVT`). A drag takes the
button: after a drop VCL sees no release, and the engine goes on waiting, through any further
presses, until the next release of any button, on which it then acts with the latest press's
position and modifiers (`SelectionEngine::SelMouseButtonUp`, read in 26.8.3.1; measured on gtk3 and
gen): it deselects a Ctrl+click's row again, selects a Shift+click's row alone, and leaves nothing
after a Ctrl+Shift+click. A press that the engine skips, as in the gutter, leaves it the drag's
position: the release selects the row there. After Esc the release comes, and selects the pressed
row alone. So a gesture, whether it starts a drag or not, marks the next release (`_drag_release`),
whose listener reads every change counted so far as the release's own, rather than as one made since
its press (#329) or as a row the tree shows and the list does not (#307), and its write shows the
picks over it. A change made by someone else between that click's press and release is shown over
too. When VCL handles both before the press's listener runs, as while LibreOffice is busy, the press
finds the release's change besides its own, and a Ctrl or Ctrl+Shift press is refused.

Drop actions (#398). The drag offers a copy and a link as well as a move, and the list accepts a
drag and its drop as a move whatever the action: it only ever moves sheets. Ctrl asks for a copy and
Ctrl+Shift for a link. gen intersects that action with the drag source's and, when nothing is left,
ends the drop at the button's release without calling the list's `drop`, while showing the move
cursor that the list's acceptance chose (`SelectionManager::updateDragAction` and `handleDragEvent`,
read in 26.8.3.1; measured on gen). With every action offered, gen delivers that drop as a copy or
a link. gtk3 delivers it whatever the drag offers, as the move that the list accepted (measured),
and Windows as a copy (`dndOleKeysToAction`, read only). The private flavor keeps every other
target from accepting the drag, whatever action it offers (`MIME`).

A held press's write (#359). A plain press on a picked row keeps the picks, and the engine leaves
the tree as it was until the release (`WAIT_UPEVT`): the tree already shows every pick, and only
its cursor is elsewhere. Writing the picks and the cursor then takes a selection call for each
pick, about 0.1 s for 850 picks, and on gtk3 a quick drag from the press is lost while it runs.
LibreOffice asks GDK for motion hints there: GDK delivers one motion event per hint and drops the
rest, and LibreOffice reads that event's own position and only then asks for the next one
(`GtkSalFrame::signalMotion`; read in 26.8.3.1 and GTK 3.24.49, measured on gtk3 with Xvfb). A
pointer that passes VCL's 8-pixel drag threshold while the main thread is busy, then stops or comes
back within it, makes no gesture, and the release selects the pressed row alone. So while such a
press is held, its queued write waits, as long as the tree shows exactly the picks and every change
counted is accounted for (`_write_can_wait`): its release's write, the end of its drag
(`end_drag`) or any other write of the picks shows the cursor, as VCL's own tree moves it only at
the release. Until then the tree's cursor stays on its row, where `_range_start` still has it.
Any other write made while the button is held, a refresh's or a key's, is made at once, and so is
the write of a press whose listener runs only during its drag, after the gesture: no release of
it comes, and the drag's end may come first. A drag made while LibreOffice is busy with other work
can still be lost on gtk3 (#381).

Activation. A double click or Enter makes the sheet Calc's only selected tab and reads that back,
because `setActiveSheet` keeps an existing group when the sheet belongs to it. Activation reads
the handle's current name and visibility first, because Calc sends the activation of a hidden
sheet to another sheet (#43); if Calc goes elsewhere anyway, the list restores the previous sheet
and tabs and reads both back before saying that the view is unchanged (#46). The mouse handlers
and the notice of a sheet switch both run after input already queued, so a switch is matched to
the list's input count when Calc reports it: newer clicks or keys in the list win over following
Calc's selection, and a switch the list made itself is not followed (#44).

Keyboard cursor. The list observes native cursor changes it did not make through
`ACTIVE_DESCENDANT_CHANGED` on the peer's accessible tree context. The event's row context has a
cached sibling index that maps directly to the flat rows; the callback reads only that index and
records a ref from the shown handles. Delivery is synchronous in the supported LibreOffice
versions. Intermediate focus events during model replacement and restoration are ignored, and
the listener is removed on failed setup and on disposal. A disposed event row supplies no new
position: catch only `DisposedException` from its getters and keep the last valid cursor; report
other errors. Selection keys are consumed before native handling, because forwarding a key can
deliver it more than once; never return a key unconsumed after updating the owned cursor.
Consumed key intent is recorded synchronously and the UI write coalesced, and native focus and
selection are ignored while that write or a pointer gesture is pending. Until the next refresh,
the cursor and the range anchor keep their rows also when another window renamed their sheets:
the key handler, the write it queues and a command's check of its picks revalidate the picks
alone (`Selection.revalidate`'s `keep_rows`). Keys move from the row the user saw the cursor on, a
range starts at the row of its anchor, and the write shows the cursor there, while the renamed
sheet itself is not picked. Dropping the cursor at the key made it move from the first row and
pick a sheet the user never moved to (#314). A refresh that still proves the sheets keeps both on
the row of the one sheet that others renamed (`Selection.carry`): the cursor left it for the first
pick, or the first row in view, as if the user had moved (#327). The renamed pick itself goes, as
before. A refresh that cannot prove the sheets drops both, and the tree then puts its cursor on
its first row in view when it paints (`SvImpLBox::Paint`, measured on gtk3 and gen), which the
list follows. A refused release gives a cursor whose sheet is gone to a pick, which its write
shows (Pointer input).

Accessibility (#83). The tree's accessible name names the sheet Calc shows (`list_name`), from the
refreshed rows that paint the arrow and never from the picks. It is set through the toolkit's
`AccessibleName` window property only when it changes, which raises `NAME_CHANGED`. Rows keep
the plain name and textual states: measured with 26.8.1.1 and 26.8.2.2, UNO offers no per-row
description, state or relation setter, toolkit has no `AccessibleDescription`, and `HelpText` is
only a tooltip. Native selection made without an owned handler, such as through
`XAccessibleSelection`, waits for the queued intake; a refresh that rebuilds the rows first shows
that selection again (`_show_native`) under the proof, drop count and order the intake checks,
so the intake still decides, and one that keeps the rows does not write the picks over it. A
refresh that renames or reorders the rows drops the picks it superseded instead, and toggles
while it waits follow Waiting selections and Unowned changes (#280, #291, #294, above). A
refresh that loses the proof
clears it (#265, above), and one that fails before showing it again drops the picks it replaced
(#257, above). The panel window lists the move buttons, the tree
and the shown footer labels as its accessible children in creation order, which is their visual
order, so create them in that order (#133, `uno_panel`).

Following Calc's tabs and sidebar visibility (`uno_tabs`). The tab observer samples Calc's tab
selection, which has no reliable change notification, and the list follows a change only when no
newer list input or pending native pick exists. Owned input raises the list's input count and
calls `TabObserver.note_input`, which only posts the acknowledgement of Calc's preceding state.

Notices and focus. Clearing a pick the user made shows a panel notice for `NOTICE_SECONDS`
(`uno_status`); invalidating only the cursor, the anchor, or a press is silent. Never time out a
native infobar instead: its removal can move focus to the sheet. The notice uses the existing
main-thread timer, with a token rejecting a stale queued timeout after renewal or disposal. The
list moves Tab and Shift+Tab focus itself, between its controls and, past either end, to the
frame's component window: native sidebar traversal alone neither reaches these child peers nor
leaves them reliably. Posted focus requests are refused when focus or the active frame moved.

Window activation (#211). Calc's undo of the list's changes needs this window's view as its
current one (#108), which follows LibreOffice's frame activation. LibreOffice can leave the frame
of the focused window inactive: then real clicks in the list and Calc's own dialogs, such as Tab
Color, left it so (26.8.2.2 gtk3), and moves refused while their controls stayed disabled. Every
press, owned key and move request in the panel therefore posts one `claim_window`, which runs
ahead of the input's own posted work and activates the frame if it is inactive, as a window
activation does. Enablement does not depend on activation; the moves' preflight does.

Saving from the list (#23). With gtk3, a save moves the focus from every sidebar control to the
sheet while it stores, Calc's own panels included (measured with 26.8.1.1 and 26.8.2.2; gen keeps
it). A save or Save As forwarded from the list therefore runs synchronously, returning after any
dialog it opened has closed, and a posted request then focuses the panel's own window and the
control that had the focus. A focus request to the control alone has no effect after the save. The
request is dropped after newer list input, and while another window or a dialog is active; no
window is reported active until the document window has the focus again after a native gtk3 dialog,
and the request takes effect then.
`uno_moves` states the move buttons' rules, which `_update_moves` and `travel_focus` here, and
`uno_keys` and `keys.move_action`, carry out.
"""

import _thread
import contextlib
import enum
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any, cast

import uno
import unohelper
from com.sun.star.accessibility import XAccessibleEventListener
from com.sun.star.awt import XFocusListener, XMouseListener, XPaintListener
from com.sun.star.datatransfer import DataFlavor, UnsupportedFlavorException, XTransferable
from com.sun.star.datatransfer.dnd import (
    XDragGestureListener,
    XDragSourceListener,
    XDropTargetListener,
)
from com.sun.star.lang import DisposedException
from com.sun.star.sheet import XActivationEventListener
from com.sun.star.util import XModifyListener
from com.sun.star.view import XSelectionChangeListener

from sheet_manager.i18n import tr
from sheet_manager.keys import (
    DOWN,
    END,
    HOME,
    PAGEDOWN,
    PAGEUP,
    SPACE,
    UP,
    A,
    TypeAhead,
    find_prefix,
    keeps_focus,
)
from sheet_manager.refresh_schedule import RefreshSchedule
from sheet_manager.rename import Batch
from sheet_manager.reorder import Action, plan_move
from sheet_manager.selection import Ref, Selection, structure_kept
from sheet_manager.sheet_list import RowGeometry, SheetRow, list_name, ordered, row_label
from sheet_manager.uno_calc import (
    Later,
    MainThread,
    dispatch,
    prop,
    query_command,
    read_rows,
    report,
    select_tabs,
    selected_tabs,
    selected_tabs_method,
    show_error,
    start_thread,
)
from sheet_manager.uno_keys import ListKeyHandler, Shortcuts
from sheet_manager.uno_menu import (
    ACTIONS,
    COMMANDS,
    HELP,
    MOVE_IDS,
    RENAME_SHEETS,
    SHOW,
    SheetMenu,
)
from sheet_manager.uno_moves import MoveButtons
from sheet_manager.uno_rename import apply_renames, preflight
from sheet_manager.uno_rename_dialog import RenameDialog
from sheet_manager.uno_reorder import (
    REPLAY_WAIT,
    REPLAY_WAITS,
    Availability,
    Snapshot,
    apply_order,
    is_current,
    is_current_as_reported,
    move_availability,
    plan_availability,
    snapshot,
)
from sheet_manager.uno_rows import RowPaint
from sheet_manager.uno_show import show_sheets
from sheet_manager.uno_status import CalcStatus
from sheet_manager.uno_structure import monitor_for
from sheet_manager.uno_tabs import TabObserver
from sheet_manager.uno_theme import ListTheme

MULTI = uno.Enum("com.sun.star.view.SelectionType", "MULTI")
SINGLE = uno.Enum("com.sun.star.view.SelectionType", "SINGLE")
LEFT = cast(int, uno.getConstantByName("com.sun.star.awt.MouseButton.LEFT"))
RIGHT = cast(int, uno.getConstantByName("com.sun.star.awt.MouseButton.RIGHT"))
SHIFT = cast(int, uno.getConstantByName("com.sun.star.awt.KeyModifier.SHIFT"))
MOD1 = cast(int, uno.getConstantByName("com.sun.star.awt.KeyModifier.MOD1"))
MOD2 = cast(int, uno.getConstantByName("com.sun.star.awt.KeyModifier.MOD2"))
POSSIZE = cast(int, uno.getConstantByName("com.sun.star.awt.PosSize.POSSIZE"))
ACTION_MOVE = cast(
    int, uno.getConstantByName("com.sun.star.datatransfer.dnd.DNDConstants.ACTION_MOVE")
)
# Every action a drag can ask for; a drop on the list moves the sheets whatever the action (#398).
DRAG_ACTIONS = cast(
    int, uno.getConstantByName("com.sun.star.datatransfer.dnd.DNDConstants.ACTION_COPY_OR_MOVE")
) | cast(int, uno.getConstantByName("com.sun.star.datatransfer.dnd.DNDConstants.ACTION_LINK"))

# A private type: nothing outside this list accepts a sheet drag that leaves the panel.
MIME = "application/x-sheet-manager-sheets"
SCROLL_INTERVAL = 0.1
CURSOR_CHANGED = cast(
    int,
    uno.getConstantByName("com.sun.star.accessibility.AccessibleEventId.ACTIVE_DESCENDANT_CHANGED"),
)


NOTICE_SECONDS = 10.0


def _name_or_none(handle: Any) -> str | None:
    try:
        return handle.getName()
    except Exception:
        return None


def _current(ref: Ref) -> bool:
    """Whether the ref's retained handle still reports the ref's name (see selection.py)."""
    try:
        return ref.token is not None and ref.token.getName() == ref.name
    except Exception:
        return False


def _guarded(where, function, *arguments) -> bool:
    """Run a listener's work: a failure is reported and ends that work alone. Returns whether the
    work completed."""
    try:
        function(*arguments)
    except Exception:
        report(where)
        return False
    return True


@dataclass(frozen=True)
class _Press:
    """A left button press on the list, kept until its release."""

    row: int | None
    modifiers: int
    name: str | None  # The sheet the pressed row showed,
    handle: Any  # and its handle at that moment: a refresh may put another sheet there.
    generation: int  # The structure generation when the button went down.
    # The list dropped its picks while it was held, or its listener failed (`undecided`).
    voided: bool = False
    # It kept other picks that the tree may not have shown when it handled the press: its gesture
    # starts no drag (#334).
    unshown: bool = False
    clicks: int = 1  # Native double-click count belongs to the press on some backends.
    # Its listener began during a drag, whose gesture came first and took its release (#359). The
    # listener was queued at the press, ahead of the drag's posted end (`_Source.dragDropEnd`).
    in_drag: bool = False
    # Where it was made, in the tree's pixels: VCL reports the same point as the origin of a drag
    # gesture from it (`_pressed_sheets`, #335).
    at: tuple[int, int] | None = None

    @classmethod
    def undecided(cls, event, generation: int) -> "_Press":
        """The press of a listener that failed: outside the rows and voided, so that its gesture
        starts no drag and its release does nothing (#318)."""
        modifiers, clicks = event.Modifiers, event.ClickCount
        return cls(None, modifiers, None, None, generation, voided=True, clicks=clicks)


class _Intake(enum.Enum):
    """What the intake may make of the tree's selection since the tree last showed the record
    (#307; the module docstring's Newer changes section)."""

    # Every change since then is a native one that the list read as the tree shows it, or one
    # made without the list, such as through accessibility: the intake takes what differs from
    # the record, as always.
    CHANGES = enum.auto()
    # A queued write left the tree as it is, over picks that it does not show (`_overtaken`):
    # the intake takes whatever the tree shows, the record itself included.
    ANY = enum.auto()
    # An input left the tree showing otherwise than the list reads it, such as a refused
    # toggle's native change or Space's toggle before its write: a queued write that leaves the
    # tree as it is leaves the record unknown, and the intake settles it (`_unread`).
    NONE = enum.auto()


@dataclass(frozen=True, eq=False)
class _PressHold:
    """Presses held after rebuilds that may have moved sheets under the pointer (#293).

    `names` has, for each row index, the name that every row list shown there since the hold
    began had, or None where they differed or the scroll position may have changed. Each hold is
    its own token: compare holds by identity.
    """

    names: tuple[str | None, ...]


@dataclass(frozen=True)
class _Drag:
    names: list[str]  # The dragged sheets, in document order.
    observed: Snapshot  # The sheets the list showed when the drag started.
    transferable: object
    generation: int  # The structure generation when the drag started.


class _Transferable(unohelper.Base, XTransferable):
    def __init__(self, token: str):
        self.token = token
        self._flavor = DataFlavor(MIME, "Sheet Manager sheets", uno.getTypeByName("[]byte"))

    def getTransferData(self, flavor):
        if flavor.MimeType != MIME:
            raise UnsupportedFlavorException(flavor.MimeType, self)
        return uno.ByteSequence(self.token.encode("ascii"))

    def getTransferDataFlavors(self):
        return (self._flavor,)

    def isDataFlavorSupported(self, flavor):
        return flavor.MimeType == MIME


def _carries(transferable, drag: _Drag) -> bool:
    """Whether a dropped transferable is this list's current drag."""
    if transferable is drag.transferable:
        return True
    try:
        flavor = DataFlavor(MIME, "Sheet Manager sheets", uno.getTypeByName("[]byte"))
        data = transferable.getTransferData(flavor)
        token = getattr(drag.transferable, "token", None)
        return token is not None and bytes(data.value) == token.encode("ascii")
    except Exception:
        return False


class _Mouse(unohelper.Base, XMouseListener):
    def __init__(self, owner):
        self._owner = owner

    def mousePressed(self, event):
        if not self._handle("a mouse press", self._owner.mouse_pressed, event):
            # The tree may show the press's selection, of which the failure, wherever it fell,
            # left the list no record (#318).
            _guarded("a mouse press", self._owner.press_failed, event)

    def mouseReleased(self, event):
        self._handle("a mouse release", self._owner.mouse_released, event)

    def _handle(self, where, function, event) -> bool:
        # Posting or reading UNO can let queued observation run before the handler returns.
        self._owner._pointer_depth += 1
        try:
            return _guarded(where, function, event)
        finally:
            self._owner._pointer_depth -= 1
            if not self._owner._pointer_depth:
                self._owner._queue_selection()

    def mouseEntered(self, event):
        pass

    def mouseExited(self, event):
        pass

    def disposing(self, event):
        pass


class _Focus(unohelper.Base, XFocusListener):
    def __init__(self, owner):
        self._owner = owner

    def focusGained(self, event):
        _guarded("gaining focus", self._owner.focus_changed, True)

    def focusLost(self, event):
        _guarded("losing focus", self._owner.focus_changed, False)

    def disposing(self, event):
        pass


class _Cursor(unohelper.Base, XAccessibleEventListener):
    def __init__(self, owner):
        self._owner = owner

    def notifyEvent(self, event):
        if event.EventId == CURSOR_CHANGED and event.NewValue is not None:
            _guarded("following the native tree cursor", self._owner.cursor_changed, event.NewValue)

    def disposing(self, event):
        pass


class _Selections(unohelper.Base, XSelectionChangeListener):
    """Counts the tree's selection changes that the list's own writes did not make (#294).

    The toolkit notifies once per changed row, inside the call that changes it, on that call's
    thread and with the solar mutex held: an assistive call, VCL's handling of a press, or the
    list's own write. This only counts, in Python state, and never raises into that call.
    """

    def __init__(self, owner):
        self._owner = owner

    def selectionChanged(self, event):
        _guarded("counting a change of the tree's selection", self._owner.tree_selection_changed)

    def disposing(self, event):
        pass


class _OwnWrites:
    """Marks the list's own writes of the tree's selection while they run (#294).

    Not a generator-based context manager, which would give a PyUNO exception a new traceback
    (#41). Entering returns `_unowned` as it was when the outermost write began: a write that
    shows the picks accounts for the changes counted before it, and only those, since a change
    another thread makes during the write may survive it.
    """

    def __init__(self, owner):
        self._owner = owner

    def __enter__(self) -> int:
        owner = self._owner
        if not owner._writing:
            owner._writer = _thread.get_ident()
            owner._write_start = owner._unowned
        owner._writing += 1
        return owner._write_start

    def __exit__(self, *failure: object) -> None:
        self._owner._writing -= 1


class _Paint(unohelper.Base, XPaintListener):
    def __init__(self, owner):
        self._owner = owner

    def windowPaint(self, event):
        _guarded("drawing sheet rows", self._owner.paint_rows)

    def disposing(self, event):
        pass


class _Gesture(unohelper.Base, XDragGestureListener):
    def __init__(self, owner):
        self._owner = owner

    def dragGestureRecognized(self, event):
        _guarded("starting a drag", self._owner.start_drag, event)

    def disposing(self, event):
        pass


class _Source(unohelper.Base, XDragSourceListener):
    def __init__(self, owner):
        self._owner = owner

    def dragEnter(self, event):
        pass

    def dragOver(self, event):
        pass

    def dragExit(self, event):
        pass

    def dropActionChanged(self, event):
        pass

    def dragDropEnd(self, event):
        # On Windows this arrives on the drag thread.
        self._owner.post(self._owner.end_drag, "ending a drag")

    def disposing(self, event):
        pass


class _Target(unohelper.Base, XDropTargetListener):
    def __init__(self, owner):
        self._owner = owner

    def dragEnter(self, event):
        flavors = event.SupportedDataFlavors
        _guarded(
            "a drag entering the list",
            self._owner.drag_over,
            event,
            any(flavor.MimeType == MIME for flavor in flavors),
        )

    def dragOver(self, event):
        _guarded("a drag over the list", self._owner.drag_over, event, True)

    def dragExit(self, event):
        _guarded("a drag leaving the list", self._owner.clear_drag_feedback)

    def dropActionChanged(self, event):
        _guarded("a drag action change", self._owner.drag_over, event, True)

    def drop(self, event):
        _guarded("a drop", self._owner.drop, event)

    def disposing(self, event):
        pass


class _Document(unohelper.Base, XModifyListener, XActivationEventListener):
    def __init__(self, owner):
        self._owner = owner

    def modified(self, event):
        _guarded("noticing a change", self._owner.document_modified)

    def activeSpreadsheetChanged(self, event):
        _guarded("noticing a sheet switch", self._owner.active_sheet_event)

    def disposing(self, event):
        pass


class SheetList:
    """The coordinator of one panel's sheet list: its controls, picks, input and actions.

    Threads. Listener callbacks only record state or post work through `MainThread`, with the
    two exceptions below; everything else runs on LibreOffice's main thread, and posted work
    re-checks what it relies on. The modify listener reaches the refresh schedule on the
    notifying thread (`document_modified`, `RefreshSchedule.changed`), and toolkit listeners
    reach the tab observer only through `TabObserver.note_input`.

    VCL runs the mouse listeners on the main thread, from one user event it posts after its own
    input handling, but releases the solar mutex around them (`VCLXWindow`'s callback queue;
    measured with gtk3 and gen in 26.2.1.2 and 26.8.2.2). The mouse handlers still read the
    tree's geometry, the retained handles and the document, so that a release decides at once
    whether its gesture stands, and a refused release writes the picks back to the tree and
    buttons before later work reads them. Each of these calls locks for itself (checked in the
    26.8.2.2 sources). The tree's and buttons' toolkit methods, the handles' `getName` and, on a
    refused release, the permission getters in `uno_reorder.move_availability` take the mutex;
    the undo-steps setting that `move_availability` also reads is configuration, which has its
    own lock. Calc's tab getter takes no lock, so a double click posts its activation, as Enter
    does, with the generation its release verified (`_activate_pressed`, #269). Each call locks
    only itself, so another thread can change the document between them. The release therefore
    compares the press's generation with the structure monitor's `generation`, which every
    change's report moves, and never calls its `check()`, whose update relies on the mutex
    (`uno_structure`, #284). The work it posts, the selection flush and `_activate_pressed`,
    checks the monitor before anything acts on a handle.

    The drag gesture is the other exception: VCL calls its listener within its own mouse-move
    handling, rather than queued as the mouse listeners are, but also with the solar mutex
    released (`ImplHandleMouseEvent`'s `SolarMutexReleaser`, in the 26.2.1.2 and 26.8.2.2
    sources). `start_drag` starts the drag there, with the gesture's event as `startDrag`'s
    trigger. Before that it checks the picks (`_picks_at`), which can write the list's own tree
    and buttons as the mouse handlers do, the document's read-only and protection flags, and
    `uno_reorder.is_current_as_reported`, which reads the sheets and the retained handles. None
    of these reads Calc's view or tabs, and none checks the structure monitor: they compare its
    `generation` with the list's proof, as the release does (#284). What only a check finds,
    such as a lock held at that moment, the drop's posted `_move` finds before anything moves:
    it checks the monitor, and `apply_order` repeats the whole preflight. A drag on stale rows
    is refused and posts its refresh, whose tab sample must not run in the listener (#264). No
    drag starts while presses are held, while a toggle or range hold waits for its write or its
    posted end, while a write is queued over a change of the tree that no listener took, or for a
    press its listener has not decided (#295, #304, #318, below), and none unless every sheet the
    user may have pressed for it is among the picks (`_pressed_sheets`, #335).

    Collaborators, each owning its own state: `_refreshes` decides when to refresh
    (`refresh_schedule`), `_tabs` follows Calc's tabs and the sidebar (`uno_tabs`, for which this
    class is the `TabHost`), `_selection` holds the picks, cursor and anchor as identities
    (`selection`), and `_monitor` is the document's shared structure monitor (`uno_structure`).
    The menu, keys, move buttons, status line, palette and row painting have their own modules.

    Identity. `rows` and `_nodes` are the rows the tree shows and their nodes; `_handles` maps
    those rows' names to the handles they were read with, from the snapshot `_observed`. A
    rebuild changes them together once its data model is shown (`_prove`): a refused model leaves
    the old rows with the old handles and, after a lost proof, the old snapshot and proof, so that
    input on an old row never reaches the sheet that took its name since (#257). Actions check
    sheets again when they run. `_proven` is the structure generation the handles and picks were
    proved at; work that sees the monitor's generation elsewhere refreshes before trusting a
    handle. `_generation` counts the times the list dropped every pick, so that a drag or menu
    begun before a drop can tell.

    Input watermarks. `_input` counts owned input as the handlers see it; posted work captures it
    and yields to newer input. `_follow_input` is the count at which Calc reported a switch to
    follow, and `_activation_input` counts successful activations, which revoke older menu
    restoration.

    Barriers keep the list's own transient state from being taken as the user's. Each guards
    only the operations named here:

    - Native tree-selection intake (`_take_tree_selection`, also when a refresh or a tab sample
      defers it) waits while `_pointer_depth` (inside a mouse listener), `_press` (a held left
      press, voided by a drop of all picks), `_selection_write_pending` (a coalesced tree write
      is queued), `_context_target` (a right-click target) or `_menu_context` (an open or
      completing menu) holds. While `_shown` is None (the tree may show another selection than
      the picks: a write stopped partway, or a native selection outlived the identity proof it
      was made against), it takes nothing and settles the record instead (`_settle_shown`), at
      once even when deferring. Native cursor intake (`cursor_changed`) waits for the same, and
      also while `_restoring_cursor` (the list is writing the tree).
    - While `_shown` is still None after the intake, `_current_picks` returns no picks after
      writing them, and `queue_move` refuses: the user saw another selection. A refresh then
      writes the picks after its tab baseline, and `_write_outside_refresh` retries a write
      outside a refresh (#257). The pointer menu (`_open_menu` without refs) settles nothing:
      the right press queues a write of the picks, which runs before the release opens the
      menu, so the menu targets the picks that write showed, or the pressed row. If that write
      failed partway, or left a newer change in the tree (`_overtaken`, #307), `_shown` is
      None, and the menu targets the pressed row alone.
    - The queued write of an input (`_flush_selection`) shows the picks over changes the tree
      shows that it cannot attribute to that input only if the tree already shows exactly the
      picks (`_overtaken`, #307): those counted after the latest press or plain release listener
      read the count (`_input_seen`) or after a key, and those an input saw without claiming them
      (`_unclaimed`). Otherwise it writes nothing, and the intake posted behind queued listeners
      takes whatever the tree shows only if every input since the tree last showed the record
      left it showing what the list read (`_Intake`); else `_shown` is None, and is settled.
    - Toggles (`_toggles_held`, #288): from a drop of picks, or a failed write that leaves
      `_shown` None, until work posted once the tree shows exactly the picks has run, a Ctrl
      press's listener (`mouse_pressed`) and Ctrl+Space (`tree_key`) pick nothing, drop any
      picks left (`_toggle_held_off`), hold toggles until that write, and ask for it. A key
      whose picks the tree does not show yet, and an intake that finds the tree changed since
      it was deferred, hold the listener alone (`_toggles_keys` False), except that a key
      leaves a hold that holds Space as it is. While a deferred intake waits
      (`_deferred`, #291, read once per listener or key), the listener is held unless its
      toggle accounts for the rows that intake found (`_toggle_held`), and Ctrl+Space and the
      cursor keys with Ctrl are held. While a hold's write is queued or its end posted,
      `start_drag` starts no drag, as for range presses (`_hold_ranges`, #304); while any hold
      lasts, a plain press's listener does not keep the other picks for a drag.
    - Unowned changes (`_unowned` against `_accounted`, #294, read with `_deferred`): while the
      tree has changed in ways the list did not make and has not taken, beyond a press's own
      native share (none for a Ctrl press that VCL's selection engine skipped, which holds
      toggles until its write, as one that takes a change the list's last write overwrote does),
      a Ctrl or Ctrl+Shift press, Space, a cursor key with Ctrl and a right press are refused as
      held toggles are.
    - Presses (`_presses_held`, #293): from a rebuild that may show another sheet in a shown row
      until work posted as it returns, or by a later refresh if that post failed, has run,
      `mouse_pressed` maps an event without Shift only to a row whose name every row list since
      the hold began had, and to none once the rebuild found its rows at another position. Any
      other left press picks nothing and drops the picks, so its release does nothing, and a
      right press targets no menu. A change of `_position`, the scroll position presses map
      through, holds every row until work posted then has run (#299): seen by a rebuild, a write
      that shows the cursor, a paint, or a press listener that finds the rows elsewhere. While
      any hold lasts, `start_drag` starts no drag (#295).
    - Tab observation (`observation_paused`) waits while `_busy` (a move or rename runs),
      `_pointer_depth`, `_restoring_cursor`, `_press`, `_drag`, the menu's popup or
      `_menu_context` holds; the observer adds the document's locks and an own replay's view. A
      pending tree write alone does not pause it. Stamped input (input that raised `_input` and
      posted an acknowledgement through `TabObserver.note_input`) keeps a sample from following
      Calc state older than that input; a write queued without it, such as one after a mouse
      release with no retained press, has no such protection, so a changed tab selection can be
      followed while that write is pending.
    - `_activating` (the list's own `setActiveSheet`) makes Calc's report of that switch the
      list's own, so it is not followed. `_busy` also defers timed refreshes and refuses moves
      and drags.
    - `_move_queued` drops a move request from a button or a shortcut while an earlier one waits
      to run. Keys typed during a move are delivered together after it, and the second captured
      the proof that the first was about to change, so a held shortcut opened a refusal message
      for each such key (#340). The posted work clears it before it moves or refuses.

    Disposal. `dispose` closes the posting queue, the refresh schedule and the tab observer
    first, then `_cleanup` releases the listeners and controls in reverse creation order.
    Closing the queue does not revoke work already queued, which runs after `dispose` or, if a
    native release dispatches events, during it; so each part checks its own disposal when such
    work runs. The list's own work then returns before it touches the document or a control, a
    menu command chosen before the close included (#282, #285). A shortcut forwarded from the
    list is the user's input to the window rather than the list's work: it still runs while the
    frame shows the list's view, and is dropped once the document has closed or reloaded
    (`_forward`). A failed construction disposes what it had created.
    """

    def __init__(self, context, frame, parent_window):
        self._disposed = False
        self._main = MainThread(context)
        self._refreshes = RefreshSchedule(self._main.later, self._timed_refresh)
        self._notice_timer: Later | None = None
        self._notice_token: object | None = None
        self._scroll = 0
        self._keys_registered = False
        self._restoring_cursor = False
        self._cleanup = contextlib.ExitStack()
        self._status: CalcStatus | None = None
        self._moves: MoveButtons | None = None
        self._theme: ListTheme | None = None
        self._bounds = (0, 0)
        try:
            self._initialize(context, frame, parent_window)
        except BaseException:
            self.dispose()
            raise

    def _release_with(self, work) -> None:
        self._cleanup.callback(_guarded, "disposing the sheet list", work)

    def _initialize(self, context, frame, parent_window):
        self.context = context
        self.frame = frame
        self.controller = frame.getController()
        self.document = self.controller.getModel()
        # Attached before the first snapshot, so that no structural change goes unnoticed.
        self._monitor = monitor_for(self.document)
        self._proven = self._monitor.generation  # The generation the picks were proved at.
        self.toolkit = parent_window.getToolkit()
        self._panel_window = parent_window
        self.rows: list[SheetRow] = []
        self._observed: Snapshot | None = None
        self._handles: dict[str, Any] = {}
        self._nodes: list[object] = []
        # The list's own picks and keyboard cursor, as sheet identities (selection.py).
        # `_shown` is the selection last written to the tree or adopted from accessibility, or
        # None while the tree may show another (#257, #265; see Barriers in the class docstring).
        # Owned pointer and keyboard gestures share a retained range anchor.
        self._selection = Selection(_current)
        self._shown: tuple[str, ...] | None = ()
        # While set, toggles pick nothing: the tree may not have shown the picks when the user
        # toggled a row (#288; `_hold_toggles`). `_toggles_release` is the hold whose end is
        # posted, and `_toggles_keys` whether the current hold also holds Space.
        self._toggles_held: object | None = None
        self._toggles_release: object | None = None
        self._toggles_keys = True
        # While set, a Shift or Ctrl+Shift press picks nothing: a key or type-ahead moved the
        # range anchor with the cursor, and the press may have been handled before the tree
        # showed that cursor (#313, #326; `_hold_ranges`). `_ranges_release` is the hold whose
        # end is posted.
        self._ranges_held: object | None = None
        self._ranges_release: object | None = None
        # The row that the tree's next Shift or Ctrl+Shift range starts at, once the writes have
        # run: its cursor, where the list's last write, or VCL's paint of a tree without one, put
        # it. None from a rebuild until then (#349).
        self._range_start: int | None = None
        # A plain or Ctrl press, or its release, may have moved the tree's cursor since then, so
        # that its next range starts elsewhere; or a key or an intake changed the list's anchor or
        # picks without a write, so that the rows between them may differ (#352).
        self._range_moved = False
        # Advances whenever that flag is set or cleared, so that a range press's listener can tell
        # whether a key, an intake, a plain or Ctrl press's listener or a write ran inside its
        # native calls (#352).
        self._range_revision = 0
        # A drag took the button of its press: VCL's engine may act on the next release of a
        # button, which is a later press's after a drop, as on that one's (#356).
        self._drag_release = False
        # The tree's selected rows and the rows' order when the queued intake last deferred a
        # native selection, until that intake runs, or a drop or a refused toggle, after which
        # it takes nothing, ends the record (#291; `_take_tree_selection`, `_toggle_held_off`).
        self._deferred: tuple[tuple[str, ...], tuple[str, ...]] | None = None
        # Selection changes of the tree that the list's own writes did not make, counted as the
        # toolkit reports them (`tree_selection_changed`, #294), and the count when the tree
        # last showed exactly the picks: the difference is the changes the list has not taken.
        # `_writing` is the depth of the list's own writes, on the thread `_writer`, which
        # began when the count was `_write_start` (`_OwnWrites`).
        self._unowned = 0
        self._accounted = 0
        self._writing = 0
        self._writer: int | None = None
        self._write_start = 0
        # The count when the tree last showed exactly `_shown`, so that the tree is `_shown` with
        # the changes counted since then (a plain press's share); the count and input count of
        # the last tab sample that found the tree showing exactly the picks
        # (`_take_tree_selection`); and whether VCL's selection engine is in add mode after the
        # presses the list has handled (`mouse_pressed`).
        self._shown_at = 0
        self._quiet: tuple[int, int] | None = None
        self._add_mode = False
        # The count a complete write or a rebuild's model last accounted from, and how many
        # changes it overwrote that were unaccounted until then, while no other point has
        # accounted since (`_account_write`, `mouse_pressed`).
        self._erased: tuple[int, int] | None = None
        # The count when the latest press listener, or a plain press's release listener, read it:
        # a change counted later came after that input. And whether an input since the tree last
        # showed the picks found changes it did not claim, which may have come after its own
        # native handling: a plain or Shift press's beyond its share, a narrowing release's, or a
        # refusal's besides its input's own. A queued write then shows the picks only if the tree
        # already shows them, and `_intake` says what the intake may then take (`_overtaken`,
        # #307).
        self._input_seen = 0
        self._unclaimed = False
        self._intake = _Intake.CHANGES
        # While set, a mouse listener maps its event only to a row that showed the same name in
        # every row list since the hold began: a rebuild may have put another sheet under the
        # pointer since the tree handled the press (#293; `_hold_presses`). `_presses_release` is
        # the hold whose end is posted.
        self._presses_held: _PressHold | None = None
        self._presses_release: _PressHold | None = None
        # The scroll position that presses map through, as the list last saw its rows: the first
        # row's offset and the row height. It changes only together with a hold of every row, as
        # the tree can scroll between a press and its listener (#299; `_saw_position`).
        self._position: tuple[int, int] | None = None
        # A sheet that may have been inserted or deleted since the picks were proved makes
        # every retained handle suspect (selection.py, structure.py), and the list then drops
        # its picks; `_generation` counts the drops, so that a drag or an open menu started
        # before one can tell.
        self._generation = 0
        self._user_picks = False  # Whether the picks came from the user rather than from Calc.
        self._busy = False
        self._move_queued = False  # A move request posted and not yet run (`queue_move`).
        self._claim_pending = False  # A posted activation of this window (`claim_window`).
        self._menu = SheetMenu(context, frame, self.document, self.controller)
        self._keys = ListKeyHandler(self, Shortcuts(context, self.document))
        # Counts the user's own input in the list, as the list's mouse and key handlers see
        # it. A request to follow Calc's selection remembers the count when Calc reported the
        # switch; newer input in the list wins over it.
        self._input = 0
        self._activation_input = 0  # A newer successful activation revokes old menu restoration.
        # Before any control or listener, so that all input finds it; `dispose` disposes it
        # before releasing them.
        self._tabs = TabObserver(
            self._main,
            frame,
            self.controller,
            self.document,
            self._monitor,
            selected_tabs_method(context),
            self,
            self._proven,
        )
        self._follow_input: int | None = None
        self._activating = False  # The list's own setActiveSheet call is running.
        self._press: _Press | None = None
        self._write_waits = False  # A held press left its write for its release or drag (#359).
        self._pointer_depth = 0
        self._selection_write_pending = False
        self._selection_scroll = False
        self._context_target: Ref | None = None
        self._context_generation = self._proven
        self._context_input = 0
        self._menu_context = False
        self._page_rows = 10
        self._decoration_pending = False
        self._viewed_name: str | None = None  # The tree's accessible name, once set.
        self._drag: _Drag | None = None
        self._gap: int | None = None
        self._pointer_y = 0
        self._scroll = 0
        self._scrolling = False  # Whether the auto-scroll thread runs.
        self._scroll_pending = False
        self._type_ahead = TypeAhead()

        self._listeners = {
            "mouse": _Mouse(self),
            "focus": _Focus(self),
            "cursor": _Cursor(self),
            "selections": _Selections(self),
            "paint": _Paint(self),
            "gesture": _Gesture(self),
            "source": _Source(self),
            "target": _Target(self),
            "document": _Document(self),
        }
        # The panel lists its children in creation order, which assistive technology follows:
        # the buttons above the list come first, the footer below it last (#133).
        self._moves = MoveButtons(
            context, parent_window, self.queue_move, self._listeners["focus"], self.note_input
        )
        self._release_with(self._moves.dispose)
        manager = context.ServiceManager
        model = manager.createInstanceWithContext("com.sun.star.awt.tree.TreeControlModel", context)
        model.SelectionType = MULTI
        model.RootDisplayed = False
        model.ShowsHandles = False
        model.ShowsRootHandles = False
        model.Editable = False
        model.HideInactiveSelection = False  # The list's selection stays visible in the sheet.
        model.Border = 0  # The sidebar draws the frame; this also makes the tree a direct child.
        self.tree = manager.createInstanceWithContext("com.sun.star.awt.tree.TreeControl", context)
        self._release_with(self.tree.dispose)
        self.tree.setModel(model)
        self.tree.createPeer(self.toolkit, parent_window)
        self.peer = self.tree.getPeer()
        self._theme = ListTheme(context, frame, self.tree)
        self._row_paint = RowPaint(self.peer, self.tree)
        self._row_height = self._row_paint.row_height()
        model.RowHeight = self._row_height

        self._status = CalcStatus(context, parent_window)
        self._release_with(self._status.dispose)
        self.tree.addMouseListener(self._listeners["mouse"])
        self.tree.addFocusListener(self._listeners["focus"])
        self.tree.addPaintListener(self._listeners["paint"])
        self._cursor_context = self.peer.getProperty("XAccessible").getAccessibleContext()
        self._cursor_context.addAccessibleEventListener(self._listeners["cursor"])
        self._release_with(
            lambda: self._cursor_context.removeAccessibleEventListener(self._listeners["cursor"])
        )
        self.peer.addSelectionChangeListener(self._listeners["selections"])
        self._release_with(
            lambda: self.peer.removeSelectionChangeListener(self._listeners["selections"])
        )
        self._gestures = self.toolkit.getDragGestureRecognizer(self.peer)
        self._gestures.addDragGestureListener(self._listeners["gesture"])
        self._release_with(
            lambda: self._gestures.removeDragGestureListener(self._listeners["gesture"])
        )
        self._drag_source = self.toolkit.getDragSource(self.peer)
        self._drop_target = self.toolkit.getDropTarget(self.peer)
        self._drop_target.addDropTargetListener(self._listeners["target"])
        self._release_with(
            lambda: self._drop_target.removeDropTargetListener(self._listeners["target"])
        )
        self._drop_target.setActive(True)
        self._release_with(lambda: self._drop_target.setActive(False))
        self.document.addModifyListener(self._listeners["document"])
        self._release_with(lambda: self.document.removeModifyListener(self._listeners["document"]))
        self.controller.addActivationEventListener(self._listeners["document"])
        self._release_with(
            lambda: self.controller.removeActivationEventListener(self._listeners["document"])
        )
        self._release_with(lambda: self.focus_changed(False))
        self.refresh()
        self.follow_calc_selection()
        self._tabs.start()

    # Life cycle and layout

    def post(self, function, where: str) -> None:
        if not self._disposed:
            self._main.post(function, where)

    def set_bounds(self, width: int, height: int) -> None:
        self._bounds = width, height
        if not self._disposed:
            toolbar = self._moves.height if self._moves is not None else 0
            if self._status is not None:
                self._status.set_bounds(width, height)
            footer = self._status.height if self._status is not None else 0
            if self._moves is not None:
                self._moves.set_bounds(width)
            self.tree.setPosSize(
                4, toolbar + 4, max(width - 8, 0), max(height - footer - toolbar - 8, 0), POSSIZE
            )
            row_height = self.geometry().row_height if self._nodes else self._row_height
            self._page_rows = max(1, (height - footer - toolbar - 8) // row_height - 1)

    @property
    def minimal_width(self) -> int:
        return max(150, self._moves.minimum_width if self._moves is not None else 0)

    def panel_hidden(self) -> None:
        self.focus_changed(False)

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self._main.closed = True
        self._scroll = 0
        self._refreshes.close()
        # Before the native release below: if that dispatches events, a tick or acknowledgement
        # already queued runs, and closing the queue does not revoke it. A failed construction
        # may not have created the observer yet.
        if hasattr(self, "_tabs"):
            self._tabs.dispose()
        self._notice_token = None
        if self._notice_timer is not None:
            self._notice_timer.cancel()
        self._cleanup.close()
        self._theme = None

    # Rows and identity

    def names(self) -> list[str]:
        return [row.name for row in self.rows]

    @property
    def _cursor(self) -> str | None:
        cursor = self._selection.cursor
        return cursor.name if cursor is not None else None

    @_cursor.setter
    def _cursor(self, name: str | None) -> None:
        self._selection.cursor = self._ref(name)

    def _ref(self, name: str | None) -> Ref | None:
        """The sheet the row `name` shows now, reusing the list's ref for it if still current."""
        if name is None:
            return None
        return self._selection.ref(name, self._handles, self.names())

    def refresh(self, renamed: Mapping[str, str] | None = None) -> None:
        """Read the sheets again; keep only selected rows whose sheets are still the same.

        `renamed` is the list's own verified batch rename, old names to new, just made at the
        proven generation: refs of those sheets are carried to their new names (`_rename`).
        """
        if self._disposed:
            return
        # A failed refresh leaves its changes pending and retries (`refresh_schedule`, #186).
        self._refreshes.measure(lambda: self._refresh(renamed or {}))

    def _refresh(self, renamed: Mapping[str, str]) -> None:
        """Read the sheets, drop every pick that is no longer its sheet, and show the rest.

        Picks, cursor, and anchor are revalidated on every refresh, whether or not the rows
        change: a refresh that only renews the handles behind unchanged rows must still drop a
        pick whose sheet was replaced under the same name (#28).
        """
        # Let queued owned input run first. A native selection still waiting for that intake,
        # such as one made through accessibility, is shown again after a rebuild (`_show_native`),
        # and so are the changes the list has not taken that made it (#294).
        accounted, shown_at = self._accounted, self._shown_at
        pending = (
            tuple(self.selected_names())
            if self._press is None and self._take_tree_selection(defer=True)
            else None
        )
        order, drops, proof = tuple(self.names()), self._generation, self._proven
        previous = self._observed
        observed = snapshot(self.document)
        rows = read_rows(self.controller, observed)
        generation = self._monitor.check()
        elsewhere = (
            {}
            if previous is None
            else self._renames_elsewhere(previous, observed, generation, renamed)
        )
        if elsewhere is not None:
            had = len(self._selection.picked)
            dropped = self._selection.carry(renamed, elsewhere)
            if len(self._selection.picked) != had:
                # A pick whose sheet no longer has its name went, as after another window
                # renamed it: toggles are held, as at every drop (#288). Its row may lie in the
                # range between the anchor and the cursor, where the tree ranges from the cursor:
                # the next range starts there in the list too (#321).
                self._hold_toggles()
                self._selection.anchor = None
            # The same sheets as before: a retry after a failed rebuild starts from these names.
            self._observed = observed
            if pending is not None and [row.name for row in rows] != list(order):
                # A native selection made against rows that are now renamed or reordered: the
                # rebuild does not show it again, and the intake refuses it. Writing the picks
                # it superseded would make them what commands act on (#280), so they are
                # dropped, with the notice, and the rebuild writes none.
                self._drop_picks(native=bool(pending))
        else:
            dropped = self._drop_all_picks(pending)
            if pending is not None or self._press is not None:
                # The tree's native selection was made against rows whose handles no longer
                # prove their sheets: no one's pick now, though the rows may read the same (#265).
                self._shown = None
        changed = rows != self.rows or not self._nodes
        reshowing = False
        try:
            if changed:
                self._rebuild(rows, observed, generation)
            else:
                self._prove(observed, generation)
                # If a rebuild could not post the end of its press hold, this posts it: the
                # retry after that failure finds the rows the rebuild showed (#293).
                self._release_presses()
            self._name_viewed()
            self._update_moves()
            self._tabs.refreshed(generation)
            # The queued intake checks the same proof, drops and order before taking a native
            # selection that waits for it.
            waiting = (
                pending is not None
                and self._generation == drops
                and generation == proof
                and tuple(self.names()) == order
            )
            # Writes that change only the selection come after the tab baseline, so that one
            # failing, such as the clear a stale native selection needs, costs the refresh
            # nothing else (#257). Kept rows still show a waiting selection: writing the picks
            # over it, as a pick order that differs from the rows' asks for, would replace the
            # user's latest selection with older picks.
            if (
                not changed
                and not waiting
                and (dropped or tuple(self._selection.names()) != self._shown)
            ):
                self._apply_selection()
            # Only a rebuild replaced it. `waiting` already implies `pending is not None`; that
            # clause only narrows the type.
            if changed and waiting and pending is not None:
                reshowing = True
                self._show_native(pending, accounted, shown_at)
        except BaseException:
            if (
                pending is not None
                and self.rows is rows  # The new model is shown: the native selection is gone,
                and self._generation == drops
                and (not reshowing or self._shown is None)  # and not shown again in full.
            ):
                # The user's latest selection superseded the picks, which must not return (#257).
                # Rows the tree may still show are cleared by a queued write, as settling does
                # (`_settle_shown`): a toggle on one would otherwise pick a dropped pick again.
                self._drop_picks(native=bool(pending))
                self._shown = None
                self._queue_selection()
            if self._shown is None:
                self._hold_toggles()  # The tree may show part of a write (#288).
            raise

    def _renames_elsewhere(
        self,
        previous: Snapshot,
        observed: Snapshot,
        generation: int,
        renamed: Mapping[str, str],
    ) -> dict[str, str] | None:
        """The renames made by others since the last refresh, at most one, if its handles still
        prove which sheet each one is; otherwise None.

        They do not if a sheet may have been inserted or deleted since (the structure generation
        moved), nor if the handles no longer map one to one onto the sheets with at most one
        rename (`structure_kept`): a deleted sheet's handle turns to another sheet. The list's
        own verified batch rename counts as recorded under the new names, so only renames
        made by others count against that one.
        """
        if generation != self._proven:
            return None
        reported = [_name_or_none(handle) for handle in previous.handles]
        recorded = [renamed.get(sheet.name, sheet.name) for sheet in previous.sheets]
        if not structure_kept(recorded, reported, [sheet.name for sheet in observed.sheets]):
            return None
        return {
            old: new
            for old, new in zip(recorded, reported, strict=True)
            if new is not None and new != old
        }

    def _prove(self, observed: Snapshot, generation: int) -> None:
        """Make `observed` the snapshot of the rows the tree shows, proved at `generation`.

        Only then do those rows' names look up its handles: a row must map to the handle it was
        read with, not to the sheet that took its name since (#257).
        """
        self._proven = generation
        self._observed = observed
        self._handles = dict(
            zip((sheet.name for sheet in observed.sheets), observed.handles, strict=True)
        )

    def _drop_all_picks(self, pending: tuple[str, ...] | None = None) -> bool:
        """Drop every pick, the cursor, the anchor, and a held press: none can be proved now.

        `pending` is the tree's selection when it differed from the record and the intake had
        not taken it yet: one the user made in the tree, such as through accessibility, or a
        press's native toggle whose listener is still queued. Rows it shows are cleared too, so
        the notice tells of them. Toggles are held while picks or such a selection go (#288).
        """
        if self._selection.picked or pending is not None:
            self._hold_toggles()
        self._tell_dropped(bool(pending))
        self._deferred = None  # Its intake takes nothing after a drop (`_take_tree_selection`).
        had = self._selection.clear()
        self._user_picks = False
        self._generation += 1
        if self._press is not None:
            self._press = replace(self._press, voided=True)
        return had

    def _drop_picks(self, native: bool) -> None:
        """Drop the picks when the tree may show a newer selection than them (#257, #280).

        The cursor stays, as an intake leaves it, and a range now starts there; between refreshes
        it can be the row of a sheet renamed since, which it marks but never picks (#314).
        `native` is a selection the tree shows that the next write clears; the notice tells of
        it, as of dropped picks the user made. Toggles are held (#288).
        """
        self._hold_toggles()
        self._tell_dropped(native)
        self._deferred = None  # Its intake takes nothing after a drop (`_take_tree_selection`).
        self._selection.picked = []
        self._selection.anchor = self._selection.cursor
        self._user_picks = False
        self._generation += 1

    def _tell_dropped(self, native: bool) -> None:
        """Show the selection notice for the picks about to be dropped, if the user sees them go.

        That is when the user made them, rather than the list following Calc's tabs, or when
        `native` is a selection the user made in the tree that goes with them.
        """
        if (self._user_picks and self._selection.picked) or native:
            self.post(self._show_cleared_notice, "telling that the selection was cleared")

    def _hold_toggles(self, keys: bool = True) -> None:
        """Hold toggles until work posted once the tree shows the picks again has run (#288).

        The module docstring's Toggles section gives the rule and the queue order it rests on.
        Until the release that `_toggles_shown` posts has run, `mouse_pressed` and `tree_key`
        pick nothing for a toggle, drop any picks left (`_toggle_held_off`) and ask for the
        write. Each hold is a new token: a release posted for an earlier one does not end it.
        With `keys` False, Space is not held: after a key's own change, keys typed ahead act on
        the picks that change made, and after an intake's take the tree shows the picks (#291).
        A key passes False only while no hold that holds Space is on: after a refusal or a drop,
        Space stays held until the write (`tree_key`).
        """
        self._toggles_keys = keys
        self._toggles_held = object()

    def _toggle_held(
        self, name: str, deferred: tuple[tuple[str, ...], tuple[str, ...]] | None
    ) -> bool:
        """Whether a Ctrl+click's listener must not toggle the row `name` (#288, #291).

        While toggles are held, the tree may not have shown the picks when the press was
        handled. While an intake deferred by the tab sample or a refresh is queued, the tree
        showed another selection than the picks when the intake looked (`deferred`, the
        listener's one read of `_deferred`), unless this press's own toggle made all of the
        difference, as when the sample runs between a native toggle and its listener (#85). The
        listener runs before that intake, so its press was handled before the intake looked;
        toggling the row against the picks then gives exactly the tree the intake saw, and the
        listener toggles. Otherwise the tree showed a selection the list has not taken, such as
        one made through accessibility, and the user toggled a row of it.
        """
        if self._toggles_held is not None:
            return True
        if deferred is None:
            return False
        tree, order = deferred
        return tuple(self.names()) != order or set(tree) != set(self._selection.names()) ^ {name}

    def _toggles_shown(self) -> None:
        """The tree shows exactly the picks, as the list just wrote or confirmed them: post the
        end of a toggle hold, to run after every listener already queued (`_hold_toggles`)."""
        held = self._toggles_held
        if held is None or self._toggles_release is held:
            return
        self._toggles_release = held

        def release() -> None:
            if self._toggles_held is held:
                self._toggles_held = None

        self.post(release, "accepting toggles again")

    def _mark_range(self, *, moved: bool) -> None:
        """Set or clear `_range_moved`, which advances `_range_revision` either way (#352)."""
        self._range_moved = moved
        self._range_revision += 1

    def _hold_ranges(self) -> None:
        """Hold range presses until work posted once a write has shown the cursor has run (#313).

        A Ctrl key moves the list's range anchor with the cursor, and so do a plain cursor key,
        type-ahead's jump (#326) and a refused range press. The tree makes its next anchor at its
        own cursor, which shows the list's only once the following write has run: a Shift or
        Ctrl+Shift press handled before then, also one made before the key whose listener runs
        after it, ranges natively from the older cursor, and the list from the newer. By the
        queue order that toggles rely on (`_hold_toggles`), every such listener runs held, and
        `mouse_pressed` refuses its range as a held toggle is (`_toggle_held_off`): the tree shows
        rows the press selected that the picks lack, so toggles are held too. A Ctrl key that
        leaves the cursor and the anchor on their row holds nothing unless it is refused
        (`tree_key`). A write that fails before it shows the cursor leaves the hold on until a
        later one does. A write that left the tree as it was, and so showed no cursor, holds range
        presses from its intake, whether that takes the tree or finds another write queued
        (`_take_overtaken`), and so does an intake that takes such a selection itself
        (`_take_tree_selection`, #307). While the hold waits for a write or for its posted end,
        `start_drag` starts no drag: the write shows the key's picks over any press made since the
        key (#304). Each hold is a new token.
        """
        self._ranges_held = object()

    def _ranges_shown(self) -> None:
        """The tree shows the list's cursor, as the list just wrote it: post the end of a range
        hold, to run after every listener already queued (`_hold_ranges`)."""
        held = self._ranges_held
        if held is None or self._ranges_release is held:
            return

        def release() -> None:
            if self._ranges_held is held:
                self._ranges_held = None

        self.post(release, "accepting ranges again")
        self._ranges_release = held  # Once posted: the next write that shows the cursor retries.

    def _hold_presses(self, names: tuple[str | None, ...]) -> None:
        """Hold presses: a rebuild or a scroll may show another sheet in a row the user pressed.

        The module docstring's Rows under the pointer (#293) and Scrolling under the pointer
        (#299) sections give the rules. Until the release that `_release_presses` posts has run,
        `mouse_pressed` maps an event only to a row whose name `names` keeps, and `start_drag`
        starts no drag (#295). Each hold is a new token, so that the release of an earlier one
        does not end it.
        """
        self._presses_held = _PressHold(names)

    def _release_presses(self) -> None:
        """Post the end of the press hold, to run after every listener whose press LibreOffice
        handled before now (`_hold_presses`): when a rebuild or a refresh that keeps the rows is
        done, and when a paint, a press listener or a cursor write noted the position. Nothing is
        posted for a hold whose end already is."""
        held = self._presses_held
        if held is None or self._presses_release is held:
            return

        def release() -> None:
            if self._presses_held is held:
                self._presses_held = None

        self.post(release, "accepting presses again")
        self._presses_release = held  # Once posted: the next refresh or position note retries.

    def _hold_every_row(self) -> None:
        """Hold presses on every row: the rows may show at another position (#293, #299)."""
        self._hold_presses((None,) * len(self.rows))

    def _saw_position(self, geometry: RowGeometry) -> bool:
        """Note where the rows show; if not where the list last saw them, hold every row (#299).

        The tree can scroll between a press and its listener: a key's queued write shows the
        cursor, and the wheel, the scrollbar or a resize scroll it without the list. A press made
        on the rows as they showed before then maps to another row afterwards. So the position
        that presses map through changes only together with a hold of every row, which the
        caller ends by posting its release (`_release_presses`): every listener whose press was
        handled before the change runs held. Returns whether the position changed.
        """
        position = (geometry.first_top, geometry.row_height)
        if position == self._position:
            return False
        self._position = position
        self._hold_every_row()
        return True

    def _note_position(self, geometry: RowGeometry | None = None) -> None:
        """`_saw_position` for `geometry`, or for the position read now, and post the release.

        A failed read holds every row and keeps the position the list saw last, so that the next
        listener compares its own read with that. The release is also posted for a hold whose
        post failed before (`_release_presses`).
        """
        if geometry is None:
            try:
                geometry = self.geometry()
            except Exception:
                report("reading the sheet list's scroll position")
                self._hold_every_row()
        if geometry is not None:
            self._saw_position(geometry)
        self._release_presses()

    def _show_row(self, index: int) -> None:
        """Scroll the tree so that the row at `index` shows, holding presses if the rows moved.

        A press made before this scroll would map to another row (#299). The position is read
        before the scroll, since the wheel may have scrolled the tree since the list last saw it
        and this scroll could bring the rows back there, and again once the tree has scrolled,
        also after a failed scroll: two `getNodeRect` calls.
        """
        self._note_position()
        try:
            self.tree.makeNodeVisible(self._nodes[index])
        finally:
            self._note_position()

    def _account_write(self, start: int) -> None:
        """Account for the changes counted before a complete write, or a rebuild's model, that
        began at `start` and showed the picks over them, and record how many it overwrote (#294).

        A write nested in another ends with the outer one's `start`, which the inner end has
        already accounted for, so the record is made once. The tree shows the record, so it
        ends the record that an input left changes unclaimed, and the intake reads the tree as
        always again: a write of picks showed them over those changes only if the tree already
        showed them, and a write of none cleared them (`_overtaken`, #307).
        """
        if self._accounted < start:
            self._erased = (start, start - self._accounted)
        self._accounted = self._shown_at = start
        self._unclaimed = False
        self._intake = _Intake.CHANGES

    def _account(self, seen: int, *, shown: bool = False, partial: bool = False) -> None:
        """Account for the changes counted up to `seen` at a point that is not a write: the list
        set the whole selection, or, with `shown`, found the tree showing exactly the picks
        (#294). A write's record of the changes it overwrote goes: this point came after it.
        With `shown`, the intake reads the tree as always again (`_Intake`, #307).

        With `partial`, the point accounts for an input's own share, or for changes that a
        refusal's write will show over, but does not set the selection after all of them: a
        Ctrl+Shift press, a Ctrl press that takes an overwritten change or none, a refusal. A
        change an earlier input left unclaimed may then still be in the tree, and the record of
        it stays (#307). A Ctrl press whose own change is all that is unaccounted is not
        partial: it claims every change counted. Nor is a plain press's share: its native press
        deselected every row the tree showed, so no change from before it is left there.
        """
        self._accounted = seen
        if shown:
            self._shown_at = seen
            self._intake = _Intake.CHANGES
        self._erased = None
        if not partial:
            self._unclaimed = False

    def _unread(self) -> None:
        """An input left the tree showing otherwise than the list reads it (#307): a native
        change that the list reads otherwise, or a toggle that the tree shows only at its write.

        The tree then shows what no intake may take as the user's selection: a queued write that
        finds a newer change there leaves the record unknown, and the intake settles it
        (`_Intake.NONE`). If a write already left the tree as it was, for the intake to take
        what it shows (`_Intake.ANY`), that intake can no longer: the record is unknown at once,
        as after a failed write, and the next intake settles it. Python state only, so that a
        listener can say it.
        """
        if self._intake is _Intake.ANY:
            self._shown = None
        self._intake = _Intake.NONE

    def _follow_engine(self, event, hit: bool, add_mode: bool) -> bool:
        """Whether VCL's selection engine changed the selection for this press, which it handled
        before the listener ran, and the engine's add mode after it, as the list follows it.

        `SvImpLBox::MouseButtonDown` passes a left press that lands on a row to
        `SelectionEngine::SelMouseButtonDown`, which returns at once for a click count above 1
        or with Alt; a middle press it ignores, and a right one changes nothing. A Ctrl+Shift
        press starts add mode, and a plain or a Shift press ends it (read in 26.8.3.1; add mode
        and the middle button measured on gtk3 and gen, #294, #328). `add_mode` is the mode the
        listener read before its UNO calls: a listener run inside them, for a later press, may
        have changed it since, and its change stands.
        """
        if (
            not event.Buttons & LEFT
            or event.Buttons & RIGHT
            or event.ClickCount != 1
            or event.Modifiers & MOD2
            or not hit
        ):
            return False
        if self._add_mode == add_mode:
            keys = event.Modifiers & (SHIFT | MOD1)
            if keys == SHIFT | MOD1:
                self._add_mode = True
            elif not keys & MOD1:
                self._add_mode = False
        return True

    def _toggle_held_off(
        self,
        deferred: tuple[tuple[str, ...], tuple[str, ...]] | None,
        seen: int,
        waiting: bool = False,
    ) -> None:
        """A toggle while toggles are held: drop the picks, if any, and hold (#288, #291).

        The user toggled a row of a tree that may not have shown the picks. Toggling the row
        could pick one the user saw selected and deselected; keeping the picks could keep one
        the user saw and deselected. Picks are left after a failed write, and after a drop when
        the listener of a press that does not toggle, or a key, picked rows before this toggle's
        listener ran. The list drops them, as settling does for a tree it cannot read
        (`_settle_shown`), so that a command refuses rather than acting on a set the user may
        not have seen.

        It holds toggles whether or not there were picks to drop: until the write it asks for
        shows the picks, the tree shows this toggle, which the list did not take, and another
        press handled before then would toggle against picks that lack it. A deferred intake
        that finds input since its deferral takes nothing, so without the hold such a press's
        listener, run after that intake, picked a row the user had deselected last (#291).
        `deferred` is the record the toggle was judged against: rows it found are a selection
        the tree showed that the list has not taken, which that write clears, so the notice
        tells of them, as a refresh's drop of a waiting selection does. The record then ends,
        as at a drop: its intake takes nothing after this input, and the hold covers what the
        record would have held.

        `seen` is the count of the tree's changes that the list did not make, as the input read
        it (#294). The refusal sets the whole selection, which its write shows over every one
        of them, so they are accounted for, as by a key that sets it; one counted since stays
        unaccounted. `waiting` says that some of them were not the input's own, such as a
        selection made through accessibility: the tree may show rows of it, which that write
        clears too, so the notice tells of it, also before any intake has looked. Such rows,
        and those a deferred intake found, may have come after a press still queued behind this
        one, and its listener may add picks before that write: the write then shows them only
        if the tree already does (`_unclaimed`, `_overtaken`, #307). Whatever the tree shows
        then includes the change the refusal could not read, a refused press's own native one or
        a press's still queued behind a refused key, as one the user toggled off with Ctrl+Space,
        so no intake takes it (`_unread`).

        A right press over such changes is refused here too, though it toggles nothing: its
        write would show the older picks over them for the menu to act on, and the refusal's
        drop, hold and notice are what it needs (#294).
        """
        shown = (deferred is not None and bool(deferred[0])) or waiting
        self._account(seen, partial=True)
        self._unread()
        if shown:
            self._unclaimed = True
        if self._selection.picked:
            self._drop_picks(native=shown)
        else:
            self._hold_toggles()
            self._tell_dropped(shown)
            self._deferred = None

    def _show_cleared_notice(self) -> None:
        """Explain clearing briefly in the panel, without Calc's focus-changing infobar."""
        if self._disposed or self._status is None:
            return
        self._status.show_notice(True)
        self.set_bounds(*self._bounds)
        if self._notice_timer is not None:
            self._notice_timer.cancel()
        token = self._notice_token = object()
        self._notice_timer = self._main.later(
            NOTICE_SECONDS,
            lambda: self._expire_cleared_notice(token),
            "clearing the selection notice",
        )

    def _expire_cleared_notice(self, token: object) -> None:
        # A cancelled timer can already be in the UI queue. It cannot hide a newer notice.
        if self._disposed or token is not self._notice_token:
            return
        self._notice_token = self._notice_timer = None
        if self._status is not None:
            self._status.show_notice(False)
            self.set_bounds(*self._bounds)

    def _rebuild(self, rows: list[SheetRow], observed: Snapshot, generation: int) -> None:
        """Replace the whole data model with `rows`, read from `observed` at `generation`.

        With a hidden root, the tree control mishandles every change event of the data model:
        changing one node's text re-parents all rows under a newly shown root. So the list
        never changes nodes in place; it builds a new model and restores the selection, the
        scroll position, and keyboard cursor. The range anchor belongs to the selection model
        and survives while its sheet identity remains valid.

        The rows, their handles and their proof change together when the new model is shown: a
        refused model leaves the old rows with what they were read with (#257). A setter can
        also show the new model and then fail, leaving cached nodes that LibreOffice's
        `getNodeRect` rejects; the retry then rebuilds without keeping the scroll position.

        Unless every row keeps its name and the scroll position is kept, presses are held from
        before the new model is shown until work posted when this returns has run, for the rows
        whose name changed, or for every row if the scroll position may have changed (#293).
        Whether it changed is read again once the new model is shown, which also notes the
        position that presses map through (`_note_rebuilt_position`, #299).
        """
        try:
            before = self.geometry() if self._nodes else None
            top = self.rows[before.first_visible()].name if before is not None else None
        except Exception:
            report("reading the sheet list's scroll position")
            before = top = None
        # Each row's name if every row list shown since presses were held had it there (#293).
        # None elsewhere, and everywhere if the restore below may scroll: it keeps the scroll
        # position only if the top row keeps its index, and not always then.
        old, new = self.names(), tuple(row.name for row in rows)
        scrolled = top is None or top not in new or old.index(top) != new.index(top)
        held = self._presses_held
        shown = held.names if held is not None else tuple(old)
        kept = tuple(
            None if scrolled or index >= len(shown) or shown[index] != name else name
            for index, name in enumerate(new)
        )
        remapped = bool(self._nodes) and (held is not None or kept != new)
        model = self.context.ServiceManager.createInstanceWithContext(
            "com.sun.star.awt.tree.MutableTreeDataModel", self.context
        )
        root = model.createNode("", False)
        model.setRoot(root)
        nodes: list[object] = []
        for row in rows:
            node = model.createNode(row_label(row), False)
            node.DataValue = row.name
            root.appendChild(node)
            nodes.append(node)
        restoring = self._restoring_cursor
        self._restoring_cursor = True
        try:
            if remapped:
                self._hold_presses(kept)  # Before any row the user could press shows its sheet.
            # Replacing the model focuses intermediate rows before the old cursor comes back.
            with _OwnWrites(self) as start:
                self.tree.getModel().DataModel = model
            self._nodes, self.rows = nodes, rows
            self._range_start = None  # The new model has no cursor until a write or a paint.
            self._prove(observed, generation)
            # The new model shows nothing selected, so the record is unknown until the picks
            # are written: a failed first call must not leave picks the tree does not show.
            # Without picks it shows exactly them already, which ends a toggle hold (#288) and
            # accounts for the changes counted before the model (#294).
            if self._selection.picked:
                self._shown = None
            else:
                self._shown = ()
                self._account_write(start)
                self._toggles_shown()
            names = self.names()
            if top in names and nodes:
                # Scroll to the end first, so that showing the old top row puts it at the top.
                self.tree.makeNodeVisible(nodes[-1])
                self.tree.makeNodeVisible(nodes[names.index(top)])
            self._apply_selection()
        finally:
            self._restoring_cursor = restoring
            if self._nodes is nodes:
                # Also when a call failed once the new rows showed, the restore's included. A
                # moved top row already holds every row: the read only notes the position (#299).
                self._note_rebuilt_position(None if scrolled else before)
            self._release_presses()

    def _note_rebuilt_position(self, before: RowGeometry | None) -> None:
        """Note where the new model shows its rows, holding every row if not at `before`.

        The restore cannot always show the old top row at the top (#293). Showing a row makes
        it the first in view, but the last rows then fill the view (`SvImpLBox::MakeVisible`,
        `FillView`, read in 26.8.2.2), so the rows end further up on a list that got shorter
        near its end, or that shows more rows because a long name and its horizontal scrollbar
        went. This read, one more `getNodeRect`, finds where the rows ended, also when the restore
        failed partway; a failed read holds them all. A press's listener maps a position to a row
        through the same two values. The read also notes the position the rows show at, so that
        presses map through it (`_saw_position`, #299): it holds every row if that differs from
        the position the list saw last, as after a scroll the list did not see.
        """
        try:
            after = self.geometry()
        except Exception:
            report("reading the sheet list's restored scroll position")
            self._hold_every_row()
            return
        moved = before is not None and (after.first_top, after.row_height) != (
            before.first_top,
            before.row_height,
        )
        changed = self._saw_position(after)  # Holds every row if the list saw them elsewhere.
        if moved and not changed:
            self._hold_every_row()

    def _show_native(self, names: tuple[str, ...], accounted: int, shown_at: int) -> None:
        """Show a native selection that awaits intake again over rebuilt rows, keeping the cursor.

        Only the queued intake adopts it, after its own checks (`_take_tree_selection`). From
        the first call until that selection is shown, `_shown` is None, so a failure, even of
        the first read, leaves the record unknown: the tree then shows the list's picks or part
        of that selection, neither of them what the user selected last (`_refresh`).

        The tree then shows again the changes the list has not taken, which the rebuild's write
        of the picks accounted for: `accounted` and `shown_at` are the counts from before the
        refresh, when the tree showed `_shown` with those changes, as it does again (#294).
        """
        restoring, shown, written = self._restoring_cursor, self._shown, False
        self._restoring_cursor, self._shown = True, None
        self._accounted = min(self._accounted, accounted)
        self._shown_at = min(self._shown_at, shown_at)
        self._erased = None  # The rebuild's writes overwrote what this shows again.
        try:
            with _OwnWrites(self):
                written = tuple(self.selected_names()) != names
                if written:
                    self.tree.clearSelection()  # Keeps the cursor where it is.
                    for index, name in enumerate(self.names()):
                        if name in names:
                            self.tree.addSelection(self._nodes[index])
            self._shown = shown
        finally:
            self._restoring_cursor = restoring
        if written:
            self.peer.invalidate(0)

    def _name_viewed(self) -> None:
        """Name the tree after the sheet Calc shows, which the painted arrow marks (#83)."""
        name = list_name(next((row.name for row in self.rows if row.active), None))
        if name != self._viewed_name:
            self._viewed_name = name
            self.peer.setProperty("AccessibleName", name)

    def _select(self, names: list[str], cursor: str | None = None) -> None:
        """Pick these rows as they show now and put the keyboard cursor on `cursor`."""
        self._selection.take(names, self._handles, self.names())
        self._selection.cursor = self._ref(cursor)
        self._selection.anchor = self._selection.cursor
        self._show_selection()

    def _show_selection(self) -> None:
        """Write the list's selection outside a refresh (`_apply_selection`)."""
        self._write_outside_refresh(self._apply_selection)

    def _write_outside_refresh(self, write: Callable[[], None]) -> None:
        """Run a selection write outside a refresh, retrying one that may have stopped partway.

        A failed write that left `_shown` None is retried as a failed refresh is, so that the
        tree does not wait for the next input to be written again (#257), and holds toggles
        until a write shows the picks (#288).
        """
        try:
            write()
        except BaseException:
            if self._shown is None:
                self._hold_toggles()
                self._refreshes.failed()
            raise

    def _apply_selection(self) -> None:
        """Write the list's own picks and cursor to the tree; the cursor falls back to a pick.

        The write takes several native calls, and one can fail after others changed the tree.
        From the first call to the last selection call `_shown` is None, so a failure leaves it
        None: the tree may show part of the write, or none of it, which the intake must not take
        (#257). A repeated write of the one pick the tree shows, and a clear of a tree that
        shows nothing, keep it: a failure there can leave only that pick or nothing. The repeat
        keeps it only while no change the list did not make has been counted since the tree
        last showed it (`_shown_at`): after an accepted release, whose native release selected a
        row itself, the tree shows something else, which a failure left for the intake to take
        (`_move_tree_cursor`, #316). A refused release marks the record unknown itself before it
        writes, which also covers the clear (#315).

        Its own selection changes are not counted, and a complete write accounts for the changes
        counted before it began (`_OwnWrites`, #294). It makes a write a held press left waiting
        (`_write_can_wait`, #359).
        """
        self._write_waits = False
        # Before its first native call, as `_move_tree_cursor` (#352).
        self._mark_range(moved=True)
        names = self.names()
        cursor = self._selection.cursor
        if cursor is None or cursor.name not in names:
            picked = self._selection.picked
            cursor = self._selection.cursor = picked[0] if picked else None
        wanted = {ref.name for ref in self._selection.picked}
        indices = [index for index, name in enumerate(names) if name in wanted]
        shown = tuple(names[index] for index in indices)
        self._update_moves()
        with _OwnWrites(self) as start:
            if cursor is None:
                if self._shown != ():
                    self._shown = None  # A failed clear can leave rows that are no picks now.
                self.tree.clearSelection()
                self._shown = ()
                self._account_write(start)
                self._toggles_shown()
                self._ranges_shown()  # The list has no cursor left for the tree to show (#313).
                return
            only = shown == (cursor.name,)  # Selecting the cursor's row then shows every pick.
            self._move_tree_cursor(
                names.index(cursor.name), scroll=False, shown=shown if only else None
            )
            if cursor.name not in wanted:
                self.tree.clearSelection()  # Keeps the cursor where it is.
            for index in indices:
                if names[index] != cursor.name:
                    self.tree.addSelection(self._nodes[index])
            self._shown = shown
            self._account_write(start)
        self._toggles_shown()
        self.peer.invalidate(0)  # A failed repaint leaves a complete write: the next one paints.

    def _take_tree_selection(
        self,
        paint: bool = True,
        *,
        defer: bool = False,
        deferred: tuple[str, ...] | None = None,
        tick: bool = False,
    ) -> bool:
        """Take native picks, deferring observations until queued owned input has run.

        Nothing is taken while `_shown` is None: the list cannot tell which of the tree's
        selected rows the user chose, so it settles the record instead (#257, #265). A deferral
        records the rows it found in `_deferred` until its intake runs, which passes them as
        `deferred`: if the tree changed since, a press handled in between has toggled a row of
        the tree as the intake saw it, and its listener, queued behind this intake, would
        toggle that row again against what this intake takes. So toggles are held, and the
        release this take posts once the tree shows the picks runs after that listener (#291).
        Keys typed in between raise the input count, so the intake does not run after one.
        """
        if (
            self._pointer_depth
            or self._selection_write_pending
            or self._press is not None
            or self._context_target is not None
            or self._menu_context
        ):
            return False
        # Read before the tree: a change counted after it may not be in `names` (#294).
        seen = self._unowned
        names = self.selected_names()
        if self._shown is None:
            self._settle_shown(names, seen)
            return False
        if deferred is not None and tuple(names) != deferred:
            self._hold_toggles(keys=False)
        # After a write that left the tree as it was, the tree may show the record again, which
        # the picks are not (`_Intake.ANY`, #307).
        if tuple(names) != self._shown or self._intake is _Intake.ANY:
            if defer:
                seen, proof, generation = self._input, self._proven, self._generation
                order = tuple(self.names())
                record = self._deferred = (tuple(names), order)

                def take() -> None:
                    if self._deferred is record:
                        self._deferred = None
                    if (
                        not self._disposed
                        and self._input == seen
                        and self._proven == self._monitor.generation == proof
                        and self._generation == generation
                        and tuple(self.names()) == order
                    ):
                        self._take_tree_selection(deferred=record[0])

                # Native selection can change before its queued mouse listener arrives.
                # Taking it now would apply the same Ctrl toggle again in that listener.
                self.post(take, "taking native list selection after queued input")
                return True
            if self._intake is _Intake.ANY:
                # The write this take replaces showed no cursor: the list's cursor and anchor
                # stay where its input put them, and the tree's where they were, so a range press
                # handled from now on may range from another row than the list's. Range presses
                # are held until a write shows the cursor (#313). Every listener queued before
                # that write has run, the listener of a range press that overtook it included.
                self._hold_ranges()
            self._selection.take(names, self._handles, self.names())
            self._selection.anchor = self._selection.cursor
            self._shown = tuple(names)
            # The record is the tree's own selection now, which no write showed with the
            # cursor: a press handled before this intake ranged against what the tree showed
            # then (#352).
            self._mark_range(moved=True)
            # The tree shows exactly the picks it just gave (#288), with every change counted
            # before it read them (#294).
            self._account(seen, shown=True)
            self._toggles_shown()
            self._user_picks = True
            if paint:
                self.peer.invalidate(0)
                self._update_moves()
            return True
        if set(names) != set(self._selection.names()):
            return False
        if deferred is not None:
            # The waiting selection was withdrawn, or toggled away, before this intake ran: the
            # tree shows exactly the picks, so a hold this intake made can end (#291), and the
            # changes counted before it read the tree are accounted for (#294). The tree changed
            # since the deferral, so that hold was made above: a press's listener still queued,
            # whose own change this accounts for, is held, and cannot take a change counted
            # later for its own.
            self._account(seen, shown=True)
            self._toggles_shown()
        elif tick:
            # The tab observer's timer finds the tree showing exactly the picks. A press's
            # listener may still be queued behind this sample, whose own change the tree no
            # longer shows, as after a selection through accessibility that the press undid, so
            # it accounts for nothing at once. The timer posts its next tick only after this one
            # ran, so when the next finds the same, with nothing counted and no input of the
            # list's since, every listener queued before this one has run, and a press handled
            # in between was counted or changed nothing. Changes that cancelled out, such as a
            # row deselected and selected again through accessibility, are then accounted for,
            # rather than refusing the next input however long after it comes. A refresh's
            # intake or the observer's acknowledgement of input runs in no such order, so it
            # neither marks nor compares (#310's reviews).
            mark = (seen, self._input)
            if self._quiet == mark:
                self._account(seen, shown=True)
            self._quiet = mark
        return False

    def _settle_shown(self, names: list[str], seen: int) -> None:
        """Settle an unknown record (`_shown` is None) from the tree's selected rows `names`,
        read when the count of changes the list did not make was `seen` (#294).

        If they are exactly the picks, the tree shows them and the record is known again.
        Anything else can be part of a write or a selection made since, such as through
        accessibility, and the list cannot tell the two apart: restoring the picks could replace
        the user's latest selection, and taking the rows could pick a sheet the user never
        chose. So the picks are dropped, with the notice (#257). A tree that then shows nothing
        shows exactly the picks. Rows it still shows are cleared by a queued write, as a key's
        is, rather than left until a later one: a Ctrl+click on such a row would otherwise pick
        the sheet the user saw selected and meant to deselect. The record stays unknown until
        that write. With no picks left, as after an earlier drop, only the write is due.
        """
        wanted = {ref.name for ref in self._selection.picked}
        if tuple(names) != tuple(name for name in self.names() if name in wanted):
            if self._selection.picked:
                self._drop_picks(native=bool(names))
            if names:
                self._queue_selection()
                return
        self._shown = tuple(names)
        self._account(seen, shown=True)
        self._toggles_shown()

    def _current_picks(self) -> list[Ref]:
        """The list's picks as they stand now, each still the sheet it was picked as.

        None while a sheet insertion or deletion has not been through a refresh yet: the
        refresh this asks for decides what can still be proved. None, too, while the tree may
        show another selection than the picks after the intake (`_shown` is None, as while a
        press is held): the user saw that, so this writes the picks and leaves them to the next
        command (#257).
        """
        return self._picks_at(self._monitor.check())

    def _picks_at(self, generation: int) -> list[Ref]:
        """`_current_picks`, with the structure generation its caller read.

        Posted work passes the monitor's `check()`. The drag gesture runs without the solar
        mutex that the check needs, so it passes the reported `generation` (#284).
        """
        if generation != self._proven:
            self.post(self.refresh, "refreshing the sheet list")
            return []
        if self._press is None:
            self._take_tree_selection()
        unknown = self._shown is None
        revalidated = self._selection.revalidate(keep_rows=True)  # The cursor keeps its row (#314).
        if revalidated or tuple(self._selection.names()) != self._shown:
            self._show_selection()
        return [] if unknown else list(self._selection.picked)

    def geometry(self) -> RowGeometry:
        if not self._nodes:
            return RowGeometry(0, 0, 0)
        rect = self.tree.getNodeRect(self._nodes[0])
        # VCL can enlarge the requested RowHeight to fit its eventual font/DPI. Both hit
        # testing and painting must follow the actual entry bounds, including after scrolling.
        return RowGeometry(rect.Y, rect.Height, len(self._nodes))

    def _height(self) -> int:
        return self.peer.getOutputSize().Height

    # Selection, keyboard cursor, and activation

    def selected_names(self) -> list[str]:
        selection = self.tree.getSelection()
        if selection is None:
            return []
        nodes = selection if isinstance(selection, tuple) else (selection,)
        return ordered(self.names(), {node.DataValue for node in nodes})

    def _focus_row(self, index: int, scroll: bool = True) -> None:
        """Pick only this row, as it shows now, and move the keyboard cursor to it."""
        name = self.rows[index].name
        ref = self._ref(name)
        self._selection.picked = [ref] if ref is not None else []
        self._selection.cursor = ref
        self._selection.anchor = ref
        self._user_picks = True
        self._write_outside_refresh(lambda: self._move_tree_cursor(index, scroll, shown=(name,)))

    def _move_tree_cursor(
        self, index: int, scroll: bool = True, shown: tuple[str, ...] | None = None
    ) -> None:
        """Select only this row in the tree, which moves its keyboard cursor there too.

        The tree control has no cursor setter, but in single selection mode selecting a row also
        moves the cursor, so arrow keys continue from the row selected here. From its first call
        on, `_shown` is None until the caller's write is complete (`_apply_selection`): even a
        failure that changed nothing leaves the tree without the picks the user just chose.
        `shown`, given when this row is the only pick, completes the write as soon as `select`
        returns (#257). If the tree already shows exactly `shown`, a failed call can leave only
        that row or none, neither of them another sheet, so `_shown` stays. The tree shows the
        record only while no change the list did not make has been counted since it last
        showed it (`_shown_at`): an accepted release's native selection of another row, or an
        assistive change, would otherwise be left for the intake by a failure here (#316).
        """
        if shown is None or shown != self._shown or self._unowned != self._shown_at:
            self._shown = None
        # The caller may have moved the list's anchor, and a failure here can leave the tree's
        # cursor anywhere: until `select` has put it at `_range_start`, a range press's listener
        # that this runs inside compares its count with the list's range (#352).
        self._mark_range(moved=True)
        with _OwnWrites(self) as start:
            model = self.tree.getModel()
            model.SelectionType = SINGLE
            try:
                self.tree.select(self._nodes[index])
                self._range_start = index  # The tree's cursor, where its next range starts,
                self._mark_range(moved=False)
                self._ranges_shown()  # which is the list's again (#313).
                if shown is not None:
                    self._shown = shown
                    self._account_write(start)  # The write is complete (#294).
                    self._toggles_shown()
            finally:
                model.SelectionType = MULTI
        if scroll:
            self._show_row(index)  # As a key's write does, which holds presses if it scrolls.

    def tree_key(self, code: int, modifiers: int) -> None:
        """Record owned selection keys synchronously, so held keys accumulate before painting."""
        # Read once, before posting, as `mouse_pressed` does. Keys are consumed before native
        # handling, so every change counted that the list has not taken is someone else's (#294).
        deferred = self._deferred
        seen = self._unowned
        waiting = seen != self._accounted
        self._input += 1
        self._tabs.note_input()
        names = self.names()
        if not names or self._monitor.generation != self._proven:
            return
        # The key runs ahead of queued listeners and may move the list's anchor without the
        # tree's cursor, as Space and Ctrl+Space after a Shift key do: a range press's listener
        # that runs before the key's write compares its count with the list's range (#352).
        self._mark_range(moved=True)
        # Picks that another window renamed since the refresh go. The cursor and the anchor stay
        # on the rows the user saw them on, which the rows still show until that refresh: a key
        # after another window renamed the cursor's sheet otherwise moved from the first row and
        # picked a sheet the user never moved to (#314). The renamed sheet is not picked.
        self._selection.revalidate(keep_rows=True)
        cursor = self._selection.cursor
        current = names.index(cursor.name) if cursor is not None and cursor.name in names else 0
        if code == A and modifiers == MOD1:
            self._selection.take(names, self._handles, names)
            self._selection.cursor = cursor or self._ref(names[0])
            self._account(seen)  # The key sets the whole selection, as plain keys do below.
        elif code == SPACE:
            if (
                (self._toggles_held is not None and self._toggles_keys)
                or deferred is not None
                or waiting
            ):
                # The tree may not show the picks, as after a drop until its write, or after a
                # failed write, or it showed a selection a queued intake has not taken yet, or
                # changed in a way the list has not taken before any intake looked, as through
                # accessibility. The user toggles what the tree shows, which the list cannot
                # tell: toggling the cursor's row on could pick a row the user saw selected and
                # meant to deselect, and keeping it could keep one (#257, #288, #291, #294).
                # The key drops any picks, holds toggles and asks for the write; a toggle after
                # it acts on the tree it leaves.
                self._toggle_held_off(deferred, seen, waiting=waiting)
                self._queue_selection(scroll=True)
                return
            self._selection.choose(names[current], self._handles, names, toggle=True)
            # The tree does not show this toggle until the write: a row the user toggled off
            # still shows selected, and one toggled on does not. If a newer change overtakes
            # that write, the intake must not take the tree, which would pick the row toggled off
            # or lose the one toggled on, as for a Ctrl press the tree does not show (#307).
            self._unread()
        else:
            target = {
                UP: current - 1,
                DOWN: current + 1,
                HOME: 0,
                END: len(names) - 1,
                PAGEUP: current - self._page_rows,
                PAGEDOWN: current + self._page_rows,
            }.get(code)
            if target is None:
                return
            name = names[max(0, min(len(names) - 1, target))]
            # A Ctrl key that leaves the cursor and the anchor on their row, as Ctrl+Home on the
            # first row does, leaves the tree's next range where the list's is: no range hold.
            # With nothing untaken, a press handled since the last write changed nothing, and its
            # listener, which runs before any later press's, moves the anchor where the tree's
            # went.
            anchor = self._selection.anchor
            stays = cursor is not None and anchor is not None and cursor.name == anchor.name == name
            if modifiers & MOD1 and (deferred is not None or waiting):
                # With Ctrl the key keeps the picks, and with Shift too it adds a range to
                # them, while the tree showed a selection a queued intake has not taken, or a
                # change the list has not taken before any intake looked: its write would show
                # the older picks over that selection, or add to them, for a command to act on
                # (#291, #294). As Ctrl+Space does, it drops any picks, holds toggles and asks
                # for the write; the cursor moves, and the anchor with it, as at a refused press:
                # the write leaves the tree no anchor, so its next range starts there. Range
                # presses are held until the write shows the cursor (#313).
                # A refused key holds also when the cursor and the anchor stay: the changes it
                # found untaken may include a press's, which moved the tree's cursor (#325).
                self._toggle_held_off(deferred, seen, waiting=waiting)
                self._selection.cursor = self._selection.anchor = self._ref(name)
                self._hold_ranges()
                self._queue_selection(scroll=True)
                return
            if modifiers & MOD1 and not modifiers & SHIFT:
                # The cursor moves and the range anchor with it, as VCL's own Ctrl with a cursor
                # key drops its anchor (`SelectionEngine::CursorPosChanging`), so that the next
                # range starts at the cursor. So does the tree's next range: the write this key
                # queues leaves the tree no anchor, and the tree makes one at its cursor for the
                # next Shift or Ctrl+Shift press (`SvImpLBox::SelAllDestrAnch`,
                # `ImpLBSelEng::CreateAnchor`, read in 26.8.2.2). With the anchor left behind, a
                # Ctrl+Shift+click added another range to the picks than the tree showed (#313).
                # Until the write shows the cursor, the tree still ranges from the older one, so
                # range presses handled before it are held (`_hold_ranges`).
                self._selection.cursor = self._selection.anchor = self._ref(name)
                if not stays:
                    self._hold_ranges()
            else:
                self._selection.choose(
                    name,
                    self._handles,
                    names,
                    extend=bool(modifiers & SHIFT),
                    toggle=bool(modifiers & MOD1),
                )
                if not modifiers & MOD1:
                    # A plain or Shift key sets the whole selection, and its write shows it over
                    # every change of the tree counted so far: keys typed before that write act
                    # on these picks, as after any key (#294).
                    self._account(seen)
                if not modifiers & (MOD1 | SHIFT):
                    # A plain key moves the anchor with the cursor, which the tree shows only
                    # once the write runs, so range presses are held until then, as after a Ctrl
                    # key (#326). A Shift range keeps the anchor at its start with every row up
                    # to the cursor picked, which the tree's range adds to alike. Unlike a Ctrl
                    # key, a plain key holds also when it leaves the cursor and the anchor on
                    # their row: it took every change counted so far as superseded rather than
                    # refusing over it, a press's that moved the tree's cursor included.
                    self._hold_ranges()
        if self._shown is not None and set(self._selection.names()) != set(self._shown):
            # The tree does not show the picks until the queued write has run: this key changed
            # them, or a refusal or drop before it emptied them. A Ctrl+click handled natively
            # before then toggles a row of the tree as it was, and its listener runs after the
            # write: it would toggle that row against these picks (#291). So presses are held
            # until then. A hold that holds Space too stays so: after a refusal or a drop the
            # tree shows rows the picks lack, and Ctrl+Space typed ahead would toggle the
            # cursor's row against them (#288). Otherwise keys typed ahead act on these picks.
            # An unknown record keeps the hold its failure made, which holds Space too.
            self._hold_toggles(keys=self._toggles_held is not None and self._toggles_keys)
        self._user_picks = True
        self._queue_selection(scroll=True)

    def _queue_selection(self, scroll: bool = False) -> None:
        self._selection_scroll = self._selection_scroll or scroll
        if not self._selection_write_pending:
            self._selection_write_pending = True
            self.post(self._flush_selection, "showing the selection")

    def _flush_selection(self) -> None:
        """The queued write of a click's, key's or refusal's picks (`_queue_selection`).

        It does not show the picks over a change the tree shows that is newer than the input
        (`_overtaken`, #307), and leaves a held press's write for its release or drag
        (`_write_can_wait`, #359).
        """
        if self._disposed:
            return  # Queued by a click or key; the tree is closed, the monitor maybe too (#285).
        if self._pointer_depth:
            self._selection_write_pending = False  # The listener posts again after its work.
            return
        try:
            if self._monitor.check() != self._proven:
                self.refresh()
            elif self._write_can_wait():
                self._write_waits = True
            else:
                # The cursor keeps its row until the refresh, also when its sheet was renamed:
                # the tree shows it where the next key moves from (#314).
                self._selection.revalidate(keep_rows=True)
                if self._overtaken():
                    return
                self._show_selection()
                cursor = self._selection.cursor
                if self._selection_scroll and cursor is not None and cursor.name in self.names():
                    # A key's write: a press made since the key maps to another row if this
                    # scrolls, so it holds presses then (#299).
                    self._show_row(self.names().index(cursor.name))
        finally:
            self._selection_write_pending = False
            self._selection_scroll = False

    def _write_can_wait(self) -> bool:
        """Whether the queued write is a held plain press's on a pick that the tree shows with
        every other pick already, and can wait for the press's release or drag (#359).

        The press kept the picks and moved the list's cursor to its row, and VCL's engine left
        the tree as it was until the release (`WAIT_UPEVT`). The tree shows the record while no
        change the list did not make has been counted since it last showed it (`_shown_at`), and
        the record is the picks. Nothing else waits for this write: no hold, no scroll, no change
        that an input left unclaimed or that the list reads otherwise (`_Intake.CHANGES`). The
        release writes in any case, also after a gesture that started no drag (`_drag_release`),
        and so does the end of a drag, which takes the release (`end_drag`). A press whose
        listener ran only during its drag, after the gesture, as while LibreOffice is busy (#295),
        has no release to come, and the drag's end may already have run: its write is made at once
        (`in_drag`). Only Python state is read, so that the main thread is free at once for the
        gesture.
        """
        press, cursor = self._press, self._selection.cursor
        if (
            press is None
            or press.voided
            or press.in_drag
            or press.name is None
            or press.modifiers & (SHIFT | MOD1)
            or cursor is None
            or cursor.name != press.name
            or self._selection_scroll
            or self._toggles_held is not None
            or self._ranges_held is not None
            or self._unclaimed
            or self._intake is not _Intake.CHANGES
            or not self._accounted == self._shown_at == self._unowned
        ):
            return False
        wanted = {ref.name for ref in self._selection.picked}
        shown = tuple(name for name in self.names() if name in wanted)
        return press.name in wanted and self._shown == shown

    def _overtaken(self) -> bool:
        """Whether the queued write must leave the tree as it is, because it may show a change
        newer than the input whose picks the write would show (#307).

        A selection made through accessibility after a key or a press's native handling, and
        before the input's queued write, was overwritten by that write, and a command acted on
        the input's picks. The write cannot attribute changes counted after the latest input
        read the count (`_input_seen`, or `_accounted`, since a key accounts at once), nor
        changes an input saw and did not claim (`_unclaimed`). They may be the user's latest
        selection, or the native part of a press whose listener is still queued, which the
        count cannot tell apart. Only for them does the write read the tree (`_read_tree`). If
        it shows exactly the picks, nothing is overwritten and the write goes ahead.

        Otherwise it writes nothing. Where every input since the tree last showed the record
        left it showing what the list read (`_Intake.CHANGES`), the tree's selection is one the
        user made: the record stays, and the intake takes whatever the tree shows, also the
        record itself if a later change brought it back (`_Intake.ANY`). Elsewhere, and while
        the record is unknown, the record is unknown, and the intake settles it, dropping the
        picks with the notice. The intake is posted behind every listener already queued, so
        that a queued press's listener acts on its own change first and its
        write then shows its picks; one handled since is judged by the count against what the
        intake took. The menu decides while it is open, and a write of no picks only clears. An
        overtaken write shows no cursor, which the intake's take leaves to a later write
        (`_take_tree_selection`, #313).
        """
        if not self._selection.picked or self._menu_context:
            return False
        if not self._unclaimed and self._unowned <= max(self._input_seen, self._accounted):
            return False
        shown, self._shown = self._shown, None
        tree = self._read_tree()
        wanted = {ref.name for ref in self._selection.picked}
        if tree == [name for name in self.names() if name in wanted]:
            self._shown = shown
            return False
        if shown is not None and self._intake is not _Intake.NONE:
            self._shown = shown
            self._intake = _Intake.ANY
        self.post(self._take_overtaken, "taking the sheet list's newer selection")
        return True

    def _read_tree(self) -> list[str]:
        """The tree's selected rows, read in posted work for a queued write (`_overtaken`).

        The caller has made the record unknown, which a failed read leaves so: toggles are held
        and the refresh's retry is asked for, as after a failed write (`_write_outside_refresh`).
        """
        try:
            return self.selected_names()
        except BaseException:
            self._hold_toggles()
            self._refreshes.failed()
            raise

    def _take_overtaken(self) -> None:
        """The intake after an overtaken write (`_overtaken`): it takes the tree's selection, or
        settles a record left unknown, unless a held press, a queued write or a menu is still to
        decide (`_take_tree_selection`). It takes at once, as a command does: no take runs inside
        a mouse listener, and a press handled since that write is judged by the count against
        what it took. The write showed no cursor, so range presses are held until a later one
        does, also when another write is queued and nothing is taken here: a range press handled
        before that write ranges natively from the tree's older cursor (#313)."""
        if not self._disposed:
            self._hold_ranges()
            self._take_tree_selection()

    def tree_selection_changed(self) -> None:
        """Count a change of one row's selection, unless the list's own write on this thread made
        it (#294; the module docstring's Unowned changes section).

        The toolkit calls this inside the call that changed the row, with the solar mutex held,
        on that call's thread, so the counts never race. A change another thread makes during
        one of the list's writes, such as an assistive client's, is counted.
        """
        if not self._writing or self._writer != _thread.get_ident():
            self._unowned += 1

    def cursor_changed(self, accessible: Any) -> None:
        """Record the row the native tree focused, even when it is outside the selection.

        These events are synchronous. The two getters return the entry's context and cached
        sibling index, without changing UI state (verified in LibreOffice 26.2.1 and 26.8).
        The hidden root is omitted, so the index maps directly onto the currently shown rows.
        """
        if (
            self._disposed
            or self._pointer_depth
            or self._restoring_cursor
            or self._selection_write_pending
            or self._press is not None
            or self._context_target is not None
            or self._menu_context
        ):
            return
        try:
            index = accessible.getAccessibleContext().getAccessibleIndexInParent()
        except DisposedException:
            # A cached event row may already belong to a discarded model. It supplies no
            # new position; preserve the last cursor proved against the displayed rows.
            return
        if 0 <= index < len(self.rows):
            name = self.rows[index].name
            self._selection.cursor = Ref(name, self._handles[name], index)
            if self._range_start is None:
                self._range_start = index  # VCL's paint gave a tree without a cursor one (#327).
                self._mark_range(moved=False)

    def follow_calc_selection(self) -> None:
        try:
            indices = selected_tabs(self.context, self.controller)
            active = self.controller.getActiveSheet().getName()
        except Exception:
            report("reading Calc's selected sheets")
            return
        names = self.names()
        self._select([names[index] for index in indices if 0 <= index < len(names)], active)
        self._user_picks = False
        self._tabs.remember(
            active, tuple(names[index] for index in indices if 0 <= index < len(names))
        )

    def activate(self, name: str, handle: Any = None) -> None:
        """Go to the sheet and make it Calc's only selected tab, as a click on its tab does.

        `handle` is the sheet the user pointed at, by default the one the list shows as `name`.
        The sheet must still be that one, under that name, and visible at this moment: the
        list may not have been refreshed yet, and Calc would send the activation of a hidden
        sheet to another sheet (#43). Otherwise nothing changes except the list, which shows
        the sheets as they are. Calc keeps an existing group when the sheet is already part of
        it, which would make a cell edit change every grouped sheet, so the single selection
        is established and read back.

        It reads Calc's tabs, so it runs only in posted work, which Enter and a double click
        queue, and does nothing once the list is disposed (#269).
        """
        if self._disposed:
            return
        if self._monitor.check() != self._proven:  # The handle may prove nothing now.
            self.post(self.refresh, "refreshing the sheet list")
            return
        if handle is None:
            handle = self._handles.get(name)
        try:
            current = handle is not None and handle.getName() == name and bool(handle.IsVisible)
        except Exception:
            current = False
        if not current:
            self.post(self.refresh, "refreshing the sheet list")
            return
        controller = self.controller
        previous = controller.getActiveSheet()
        previous_name = previous.getName()
        previous_tabs = selected_tabs(self.context, controller)
        self._activating = True  # Calc reports the switch during the call.
        try:
            controller.setActiveSheet(handle)
        finally:
            self._activating = False
        if controller.getActiveSheet().getName() != name:
            # Calc went to another sheet after all: put the view back, and say whether it is.
            restored = self.restore_view(previous, previous_name, previous_tabs)
            self.post(self.refresh, "refreshing the sheet list")
            show_error(
                self.peer,
                tr("Sheet Manager"),
                tr("Calc could not go to this sheet. The view was left as it was.")
                if restored
                else tr(
                    "Calc could not go to this sheet, and the previous view could not be "
                    "restored. Check which sheets are active and selected before editing cells."
                ),
            )
            return
        self._activation_input += 1
        index = list(self.document.getSheets().getElementNames()).index(name)
        if selected_tabs(self.context, controller) != [index]:
            dispatch(
                self.context, self.frame, ".uno:TableDeselectAll", (prop("SynchronMode", True),)
            )
        if (
            selected_tabs(self.context, controller) != [index]
            or controller.getActiveSheet().getName() != name
        ):
            show_error(
                self.peer,
                tr("Sheet Manager"),
                tr("Calc kept other sheets selected. Click the sheet's tab before editing cells."),
            )
        self._tabs.note_input()

    def restore_view(self, previous: Any, name: str, tabs: list[int]) -> bool:
        """Make `previous` active and `tabs` Calc's selection again; read back both (#46).

        Calc may send this activation elsewhere too, for example when the previous sheet was
        hidden meanwhile; then the view stays as Calc left it, and the caller says so.
        """
        controller = self.controller
        try:
            controller.setActiveSheet(previous)
            if selected_tabs(self.context, controller) != tabs:
                select_tabs(self.context, self.frame, tabs)
            return (
                controller.getActiveSheet().getName() == name
                and selected_tabs(self.context, controller) == tabs
            )
        except Exception:
            return False

    def activate_selection(self) -> None:
        """Activate the single pick: Enter's work, which `queue_input` posts (`uno_keys`)."""
        if self._disposed:
            return  # The picks' checks read the disposed tree and maybe a detached monitor (#282).
        picked = self._current_picks()
        if len(picked) == 1:
            self.activate(picked[0].name, picked[0].token)

    def type_ahead(self, char: str) -> None:
        if self._disposed:
            return  # Queued by a key; it writes the tree, which is closed now (#282).
        prefix = self._type_ahead.feed(char, time.monotonic())
        names = self.names()
        current = names.index(self._cursor) if self._cursor in names else None
        match = find_prefix(names, prefix, current)
        if match is not None:
            # The jump moves the cursor and the anchor, as a plain key does, and its write in this
            # work shows them over a press made since the character was typed (#304, #326).
            self._hold_ranges()
            self._focus_row(match)

    # Events from Calc
    #
    # Reading the sheets and rebuilding the tree costs main-thread time that grows with the
    # number of sheets. Bulk changes, such as a macro or a 500-call move, send a change and
    # often an activation event for every step, so refreshes are rate-limited: one runs at once
    # when the list has been idle for several times its cost; otherwise the next waits until
    # changes pause, or at most a bounded time. Until then the rows may be out of date, so
    # every action checks the sheets it acts on when it runs.

    def document_modified(self) -> None:
        """Refresh once changes pause, or at the latest after a bounded wait.

        The structure monitor notes insertions and deletions itself, as they happen.
        """
        if not self._disposed:
            self._refreshes.changed()

    def active_sheet_event(self) -> None:
        """Calc reports a sheet switch; the list handles it after the events already queued.

        Whether the list made the switch itself, and how much input the list had seen, are
        noted now, without calling back into Calc. The list's mouse handlers also run after
        the tree has handled the input, so a click's switch can be handled after a later click
        has reached the list; counting the input now keeps that click newer (#44).
        """
        seen = self._input
        own = self._activating
        # Calc activates the sheets an Undo or Redo moves back; during an own move's replay and
        # the restoration after it, the switch belongs to the replay (`structure`, #91).
        replay = self._monitor.events.viewing_replay()
        self.post(lambda: self.active_sheet_changed(own, seen, replay), "following a sheet switch")

    def active_sheet_changed(
        self, own: bool, seen: int, replay: int | None = None, waits: int = 0
    ) -> None:
        """Show the new active sheet, at once unless refreshes are being rate-limited.

        A switch the list made itself needs no following: the list already shows the sheet
        the user clicked or chose. Neither does one made by a proved replay of an own move or
        by the restoration of the view after it, which puts back the sheet the user had. Other
        switches make the list follow Calc's selection, unless the user has used the list since
        the switch (`seen`).
        """
        if self._disposed:
            return
        events = self._monitor.events
        if replay is not None and not events.replay_settled(replay) and waits < REPLAY_WAITS:
            # Posted work can run before the replay's undo notification (`uno_reorder`).
            self._main.later(
                REPLAY_WAIT,
                lambda: self.active_sheet_changed(own, seen, replay, waits + 1),
                "following a sheet switch",
            )
            return
        if not own and not events.replay_proven(replay):
            self._follow_input = seen
        if self._refreshes.activated(self._busy):
            self._run_refresh()

    def _timed_refresh(self) -> None:
        """A scheduled refresh is due while changes are unshown (`RefreshSchedule`)."""
        if self._disposed:
            return
        if self._monitor.events.replay is not None:
            # The main loop can run during Calc's replay of an Undo; a check now would end an
            # own move's proof (#91). Refresh after it.
            self._refreshes.schedule(REPLAY_WAIT)
            return
        wait = self._refreshes.wait()
        if wait > 0:
            self._refreshes.schedule(wait)
            return
        if not self._busy:  # A move refreshes the list itself when it ends.
            self._run_refresh()

    def _run_refresh(self) -> None:
        """Refresh, and follow Calc's tab selection if the user went to another sheet.

        Calc also reports activation when sheets move or the same sheet is selected again;
        then the list keeps its own selection. So does it when the user has changed the list's
        selection since the activation: a delayed refresh must not undo newer input (#44).
        """
        follow = self._follow_input is not None and self._follow_input == self._input
        self._follow_input = None
        before = next((row.name for row in self.rows if row.active), None)
        self.refresh()
        if follow and next((row.name for row in self.rows if row.active), None) != before:
            self.follow_calc_selection()

    # Input stamps and the window claim

    def note_input(self) -> None:
        """Stamp native control input before its queued action can use the picks."""
        self._input += 1
        self._tabs.note_input()
        self.claim_window()

    def claim_window(self) -> None:
        """Post making this window Calc's active one, ahead of the input's own posted work.

        Input in the panel is the user working in this window. LibreOffice activates a frame
        when its window is activated, but after some window sequences it leaves the frame of a
        focused window inactive, and neither clicks in it nor Calc's own dialogs changed that
        (26.8.2.2 gtk3, #211). Calc's undo of the list's changes needs this frame's view
        (#108), so moves refuse an inactive frame; a drop already activates it.
        """
        if not self._claim_pending and not self._disposed:
            self._claim_pending = True
            self.post(self._activate_window, "activating the document's window")

    def _activate_window(self) -> None:
        self._claim_pending = False
        if self._disposed or self.frame.getController() != self.controller:
            return  # Reload replaced this controller; its panel owns the new one.
        if not self.frame.isActive():
            self.frame.activate()

    def queue_input(self, function, where: str) -> None:
        """Stamp a key's intent before an older observation can precede its queued action."""
        self.note_input()
        self.post(function, where)

    # Following Calc's tabs: the host side of `uno_tabs.TabHost`

    @property
    def input_count(self) -> int:
        return self._input

    @property
    def proven(self) -> int:
        return self._proven

    def observation_paused(self) -> bool:
        return (
            self._busy
            or bool(self._pointer_depth)
            or self._restoring_cursor
            or self._press is not None
            or self._drag is not None
            or self._menu.is_open
            or self._menu_context
        )

    def sheets_changed(self) -> None:
        if not self._refreshes.stale:
            self.document_modified()

    def pending_native_picks(self, tick: bool = False) -> bool:
        return self._take_tree_selection(paint=False, defer=True, tick=tick)

    def follow_tabs(self, tabs: list[str], active: str) -> None:
        self._select(tabs, active)
        self._user_picks = False

    def show_tabs(self, tabs: tuple[str, ...]) -> None:
        if self._status is not None and self._status.show_tabs(tabs):
            self.set_bounds(*self._bounds)

    def apply_palette(self) -> None:
        if self._theme is not None:
            self._theme.apply()

    # Keyboard

    def focus_changed(self, gained: bool) -> None:
        if gained and not self._keys_registered and not self._disposed:
            self.toolkit.addKeyHandler(self._keys)
            self._keys_registered = True
        elif not gained and self._keys_registered:
            self._keys_registered = False
            self.toolkit.removeKeyHandler(self._keys)

    def owns_keys(self) -> bool:
        return (
            not self._disposed
            and not self._menu.is_open
            and (self.owns_tree_keys() or self._moves is not None and self._moves.has_focus())
        )

    def owns_tree_keys(self) -> bool:
        return not self._disposed and bool(self.peer.hasFocus())

    def travel_focus(self, backwards: bool) -> bool:
        if not self.owns_keys():
            return False
        controls = [*(self._moves.buttons.values() if self._moves is not None else ()), self.tree]
        current = next(
            (index for index, control in enumerate(controls) if control.getPeer().hasFocus()), None
        )
        if current is None:
            return False
        seen = self._input
        step = -1 if backwards else 1
        for index in range(current + step, -1 if backwards else len(controls), step):
            control = controls[index]
            if control is self.tree or control.getModel().Enabled:
                self.post(
                    lambda target=control: self._focus_control(target, seen),
                    "moving focus within Sheet Manager",
                )
                return True
        self.post(lambda: self._focus_control(None, seen), "leaving Sheet Manager")
        return True

    def _focus_control(self, control, seen: int) -> None:
        if (
            self._disposed
            or self._input != seen
            or not self.frame.isActive()
            or not self.owns_keys()
        ):
            return
        if control is None:
            self.frame.getComponentWindow().setFocus()
        elif control is self.tree or control.getModel().Enabled:
            control.setFocus()
        else:
            self.tree.setFocus()

    # Movement commands

    def _update_moves(self) -> None:
        if self._moves is None or self._disposed:
            return
        reason = ""
        states = {}
        if self._busy:
            reason = tr("Wait for the current move to finish.")
        elif self._observed is None or not self._selection.picked:
            reason = tr("Select sheets to move.")
        else:
            permission = move_availability(self.context, self.document)
            if not permission.allowed:
                reason = permission.reason
            elif self._monitor.generation != self._proven:
                # Enablement must not consume pending undo/modify identity evidence (#66).
                reason = tr("The sheet list has changed. Check it and try again.")
            else:
                for action in ACTIONS:
                    try:
                        plan = plan_move(
                            self._observed.sheets, self._selection.names(), cast(Action, action)
                        )
                        states[action] = plan_availability(permission, plan)
                    except ValueError as error:
                        states[action] = Availability(False, str(error))
        if reason:
            states = {action: Availability(False, reason) for action in ACTIONS}
        self._moves.update(states)

    def queue_move(self, action: str) -> None:
        """Capture the shown selection now; queued work never adopts later picks or proof.

        A request made while another waits is dropped, as one made during a move is (#340).
        """
        if self._disposed or self._busy or self._move_queued or action not in ACTIONS:
            return
        if self._press is None:
            # Native navigation may already have changed the tree while its posted selection
            # callback is still queued. Read that selection without doing UI work here.
            self._take_tree_selection(paint=False)
        self._input += 1
        self._tabs.note_input()
        self.claim_window()  # Also for activation without a press or key, such as through AT.
        # While the tree may show another selection than the picks (`_shown` is None), the user
        # saw that one: refuse, and let the refresh this asks for show the picks (#257).
        observed = self._observed if self._shown is not None else None
        picks, proof = tuple(self._selection.picked), self._proven

        def move() -> None:
            self._move_queued = False
            self._move_selection(action, observed, picks, proof)

        self._move_queued = True  # Before posting: the work may run before `post` returns.
        try:
            self.post(move, "moving sheets")
        except BaseException:
            self._move_queued = False
            raise

    def _move_selection(self, action, observed, picks, proof) -> None:
        if self._disposed or self._busy:
            return
        reason = ""
        if (
            observed is None
            or proof != self._monitor.check()
            or any(not _current(p) for p in picks)
        ):
            reason = tr("The sheet list has changed. Check it and try again.")
        elif not picks:
            reason = tr("Select sheets to move.")
        if reason or observed is None:
            self.refresh()
            show_error(self.peer, tr("Sheet Manager"), reason)
            return
        try:
            plan = plan_move(observed.sheets, [p.name for p in picks], action)
        except ValueError as error:
            show_error(self.peer, tr("Sheet Manager"), str(error))
            return
        self._busy = True
        try:
            self._update_moves()
            result = apply_order(self.context, self.document, observed, plan)
        finally:
            self._busy = False
            self.refresh()
        self.tree.setFocus()
        if result.status == "unchanged":
            return  # As when a held shortcut reaches the end of the list (#353).
        if result.status != "done" or result.message != tr("Sheets moved."):
            show_error(self.peer, tr("Sheet Manager"), result.message)

    def run_command(self, command: str) -> None:
        if not keeps_focus(command):
            self.post(lambda: self._forward(command), "a shortcut")
            return
        # Called from the key handler: only note which control has the focus now.
        control = self.tree if self.owns_tree_keys() else self._focused_button()
        seen = self._input
        self.post(lambda: self._save_keeping_focus(command, control, seen), "a save shortcut")

    def _forward(self, command: str, arguments: tuple[Any, ...] = ()) -> bool:
        """Dispatch a shortcut typed in the list to the view it was typed in; True if it ran.

        The list may have closed since the key, and the shortcut still runs: it is the user's
        input to this window, which the list consumed. Once the frame shows another view or
        none, after the document closed or reloaded, it is dropped, as LibreOffice drops a
        shortcut it queued for a frame that closed meanwhile (`svt::AcceleratorExecute`,
        26.8.2.2). A closed frame has no controller and its `queryDispatch` raises
        `DisposedException`; a reloaded one resolves the command against the new document
        (measured with 26.8.1.1, #285).
        """
        try:
            if self.frame.getController() != self.controller:
                return False
            url, dispatcher = query_command(self.context, self.frame, command)
        except DisposedException:
            return False  # The frame is closing.
        if dispatcher is None:
            return False
        dispatcher.dispatch(url, arguments)
        return True

    def _focused_button(self):
        if self._moves is None:
            return None
        return next(
            (b for b in self._moves.buttons.values() if b.getPeer().hasFocus()),
            None,
        )

    def _save_keeping_focus(self, command: str, control, seen: int) -> None:
        """Save, then give the focus back to the control that had it (#23).

        Synchronous mode returns only when the save has finished, after any Save As, file
        format, or error dialog has closed. With the gtk3 interface, the save moves the focus
        from the panel to the sheet while it stores, as it does from Calc's own panels. The save
        runs as other forwarded shortcuts do, also after the list closed (`_forward`, #285);
        giving the focus back is the list's own work, which `post` refuses then.
        """
        if not self._forward(command, (prop("SynchronMode", True),)):
            return
        if control is not None:
            self.post(lambda: self._restore_focus(control, seen), "restoring focus after a save")

    def _restore_focus(self, control, seen: int) -> None:
        if self._disposed or self._input != seen or control.getPeer().hasFocus():
            return  # Newer list input decides where the focus goes.
        # After a native gtk3 dialog closes, no window is reported active until the document
        # window has the focus again; a focus request made meanwhile takes effect then.
        active = self.toolkit.getActiveTopWindow()
        if not self.frame.isActive() or active not in (None, self.frame.getContainerWindow()):
            return  # Another window or a dialog is active: leave it the focus.
        # With gtk3, the panel is a window of its own inside the sidebar: a control's focus
        # request alone has no effect after the save until that window has the focus again.
        self._panel_window.setFocus()
        if control is self.tree or control.getModel().Enabled:
            control.setFocus()
        else:
            self.tree.setFocus()

    # Mouse and menu

    def mouse_pressed(self, event) -> None:
        # Read once, before any UNO call: posting or reading UNO can let queued work run inside
        # this listener (`_Mouse._handle`), and a deferred intake that runs there clears its
        # record and, finding this press's input, takes nothing (#291). So are the tree's
        # changes the list did not make and has not taken, this press's own included (#294).
        deferred = self._deferred
        seen, accounted, erased = self._unowned, self._accounted, self._erased
        unaccounted = seen - accounted
        add_mode, shown, shown_at = self._add_mode, self._shown, self._shown_at
        ranges = self._ranges_held  # So is a range hold, whose end can run inside (#313),
        start, rows = self._range_start, self.rows  # and where the tree ranged from (#349).
        # Whether that is still where the tree's next range starts, with the list's anchor and
        # picks as that write left them: a plain or Ctrl press handled since the write that put it
        # there may have moved the tree's cursor, and its listener says so before any UNO call; a
        # key or an intake since then changed the anchor or the picks without the tree (#352). Its
        # release's listener runs after it. A release that moves the cursor after the press's
        # write selects the row under the pointer, which is counted.
        current = not self._range_moved
        if event.Buttons & LEFT and not event.Buttons & RIGHT and not event.Modifiers & SHIFT:
            self._mark_range(moved=True)
        # And whether a key, an intake, a plain or Ctrl press's listener or a write ran inside this
        # listener's native calls, after which it reads the anchor and the picks: the tree ranged
        # against those before.
        revision = self._range_revision
        # A change counted after this read came after this press (#307). One run inside a later
        # UNO call of this listener, for a later press, read a larger count.
        self._input_seen = max(self._input_seen, seen)
        toggles = self._toggles_held  # And a toggle hold, for a plain press (#304).
        # And whether a drag runs, which took this press if it does: its posted end can run inside
        # this listener too (#359).
        in_drag = self._drag is not None
        self._input += 1
        self._tabs.note_input()
        self.claim_window()
        geometry = self.geometry()
        row = geometry.row_at(event.Y)
        # Whether the tree handled this press on a row. Its hit test starts right of the gutter,
        # where the arrow and the tab colour are painted; it changes nothing for a press there
        # (#342), though `row_at`, which goes by the height alone, finds the row.
        hit = row is not None and (
            self.tree.getClosestNodeForLocation(event.X, event.Y) is not None
        )
        # The engine handled this press, also one held below, before this listener ran (#294).
        engine = self._follow_engine(event, hit, add_mode)
        # The tree handled this press before this listener runs (#269). While presses are held,
        # a rebuild since then may show another sheet in the pressed row. Unless every row list
        # since the hold began showed the same name there, the press counts as one outside the
        # rows, which picks nothing and targets no menu (#293). So does a Shift press: its range
        # runs through rows that may have changed. The tree may also have scrolled since then
        # without the list seeing it, by the wheel or the scrollbar: if the rows show at another
        # position than the list saw last, every row is held, this press's included (#299). The
        # press is decided before the hold's end is posted: posting can let queued work run here.
        moved = self._saw_position(geometry)
        hold = self._presses_held
        held = moved or (
            hold is not None
            and (
                bool(event.Modifiers & SHIFT)
                or row is None
                or row >= len(hold.names)
                or hold.names[row] != self.rows[row].name
            )
        )
        if held:
            row = None
        self._release_presses()  # Also a hold whose post failed before.
        # Whether the tree shows this press's native handling as the list read it: only then may
        # the intake take a selection made after it (`_unread`, #307). No other press is known to.
        # A middle press changes nothing in the tree, but the write its listener queues holds the
        # intake while a newer selection waits: marking it unread makes a command refuse then,
        # rather than act on picks the tree never showed (#352).
        read = False
        if event.Buttons & RIGHT:
            self._press = None
            if unaccounted:
                # A right press changes no selection natively, so the tree shows a change that
                # the list did not make and has not taken, such as a selection made through
                # accessibility: the write below would show the older picks over it, for the
                # menu and the move buttons to act on (#294). They go, with the notice, as at
                # a refused toggle, and the menu targets the pressed row alone.
                self._toggle_held_off(deferred, seen, waiting=True)
            self._context_target = self._ref(self.rows[row].name) if row is not None else None
            self._context_generation = self._monitor.generation
            self._context_input = self._input
            self._queue_selection()
        elif event.Buttons & LEFT:
            self._context_target = None
            if held and self._selection.picked:
                # The press selected, toggled or extended rows of the tree as it showed them
                # then, which the list cannot read now. Keeping the picks could keep a row the
                # user deselected, as a held toggle could (#288): they go, with the notice.
                self._drop_picks(native=False)
                self._queue_selection()
            name = self.rows[row].name if row is not None else None
            handle = self._handles.get(name) if name is not None else None
            press = self._press = _Press(
                row,
                event.Modifiers,
                name,
                handle,
                self._monitor.generation,
                clicks=event.ClickCount,
                in_drag=in_drag,
                at=(event.X, event.Y),
            )
            if name is not None:
                keys = event.Modifiers & (SHIFT | MOD1)
                # A Ctrl press toggles its row natively, unless the engine skipped it, or was in
                # add mode, which in add mode a Ctrl press on an unselected row only moves the
                # cursor (`SvImpLBox::SetCursor`), and the row unselected, as the picks tell.
                own = int(engine and not (add_mode and name not in self._selection.names()))
                # Or the list overwrote that change since: the last accounting point is a write
                # or a rebuild's model that overwrote exactly one change, and nothing has been
                # counted since. VCL can run a plain click's listener before it handles the next
                # press, and that listener's write then lands between this press and its
                # listener (#44). The row is toggled against the picks that write
                # showed, and toggles are held until this listener's write.
                overwritten = own == 1 and unaccounted == 0 and erased == (accounted, 1)
                # A Shift or Ctrl+Shift press that the tree handled before a Ctrl key's write
                # showed the cursor ranged from the cursor the tree showed then, not from the
                # anchor that key moved; so did one made before the key whose listener runs after
                # it (#313). Its range is refused as a toggle is: the tree shows rows the press
                # selected that the picks lack, so toggles stay held until the write shows them.
                ranged = ranges is not None and bool(event.Modifiers & SHIFT)
                if ranged or (
                    keys == MOD1
                    and (
                        self._toggle_held(name, deferred)
                        or (unaccounted != own and not overwritten)
                    )
                ):
                    # The tree toggled this row when the press happened, maybe against picks
                    # the list has dropped since or a tree that did not show them, so the list
                    # cannot tell which way (#288, #291). So it is too when the tree showed a
                    # change besides this press's own that the list has not taken, such as a
                    # selection made through accessibility (#294). It neither picks the row
                    # nor keeps picks the user may have toggled off: they go, with the notice,
                    # and toggles stay held until the write shows the result. The cursor and the
                    # anchor move here, as a toggle's do.
                    self._toggle_held_off(deferred, seen, waiting=ranged or unaccounted > own)
                    target = self._ref(name)
                    if target is not None:
                        self._selection.cursor = self._selection.anchor = target
                    if keys & SHIFT:
                        # The tree kept its anchor at the range's start, and makes its next one at
                        # this row only once the refusal's write shows the cursor here: until then
                        # range presses are held, as after a Ctrl key (#313). A Ctrl press drops
                        # the tree's anchor and moves its cursor here at once.
                        self._hold_ranges()
                else:
                    before = self._selection.picked
                    if self.rows is not rows:
                        # A refresh run inside this listener's native calls rebuilt the rows, so
                        # the row where the tree ranged from is not one the list shows (#352).
                        start = None
                    if self._selection.anchor is None and start is not None:
                        # A refresh dropped a pick, so the list has no anchor: the tree ranged
                        # from its cursor, which this press has moved to its own row since (#321).
                        self._selection.anchor = self._ref(self.rows[start].name)
                    # A plain press on a picked row keeps the other picks, so that they can be
                    # dragged together, but not while toggles are held: the tree may not have
                    # shown them when it handled the press, as before a key's write, and then
                    # selected this row alone, so that a drag would carry sheets the user never
                    # saw selected (#304). The press picks its row alone then.
                    self._selection.choose(
                        name,
                        self._handles,
                        self.names(),
                        extend=bool(event.Modifiers & SHIFT),
                        toggle=bool(event.Modifiers & MOD1),
                        preserve=not event.Modifiers & (SHIFT | MOD1) and toggles is None,
                    )
                    previous = {ref.name for ref in before}
                    added = native = set(self._selection.names()) - previous
                    tree_range = None
                    if keys & SHIFT and start is not None:
                        # The tree's range: the list's write left the tree no anchor, so it made
                        # one at its cursor (`_range_start`, #313), after a range at the range's
                        # end, while the list's anchor is at its start (#349).
                        order = self.names()
                        first, last = sorted((start, order.index(name)))
                        tree_range = order[first : last + 1]
                    if (
                        keys == SHIFT | MOD1
                        and engine
                        and tree_range is not None
                        and current
                        and self._range_revision == revision
                        and shown is not None
                        and set(shown) == previous
                        and self._selection.anchor is not None
                        and self._selection.anchor.name in previous
                    ):
                        # VCL adds the rows of that range that the tree did not show: the record,
                        # which the picks still are. The list's anchor is a pick, and every row
                        # between it and the tree's cursor is then one too, so both ranges add
                        # the same rows, unless another window moved a sheet the picks lack
                        # between them since the write: the tree then adds other rows than the
                        # list (#352). Otherwise the count compares with the rows the list adds.
                        # This covers input that may have moved the tree's cursor or the list's
                        # anchor or picks without a write, an intake's included
                        # (`current`), or that ran inside this listener's native calls
                        # (`revision`); for a press the engine skipped, which ranged nowhere in
                        # the tree; with the record unknown; once a listener changed the picks
                        # without a write, as an earlier range press's does, whose anchor the
                        # tree keeps for this one; and with an anchor the picks lack, which a
                        # refusal that found no picks to drop leaves apart from the tree's
                        # cursor (#392).
                        native = set(tree_range) - previous
                    if keys == SHIFT | MOD1 and unaccounted not in (0, len(native)):
                        # With another count, the tree changed otherwise too, or ranged from
                        # another anchor, such as a cursor moved without the list (#313): adding
                        # the range to the picks would act on a set the user did not see (#294).
                        # It is refused as a toggle is. With nothing unaccounted, the list's own
                        # write, intake or a refusal accounted since the press, and adding a
                        # range twice adds it once, so the list adds the range. After a
                        # refusal that saw changes besides its own, the write shows it only if
                        # the tree does (#307).
                        # `choose` rebound `picked` to a new list, so `before` is unchanged.
                        self._selection.picked = before
                        self._toggle_held_off(deferred, seen, waiting=True)
                        self._hold_ranges()  # Its cursor moves before its write shows it (#313).
                    else:
                        self._user_picks = True
                        if keys & MOD1:
                            # The changes counted so far are accounted to this press (#294). That
                            # does not make the tree show exactly the picks: a range press leaves
                            # the tree's range, which its write replaces where the list's adds
                            # other rows (#352). A toggle whose own change is all that was
                            # unaccounted claims every change an earlier input left unclaimed, as
                            # a plain press's listener does when a Ctrl+click came before it ran.
                            # After a range, a toggle the engine skipped or one taking an
                            # overwritten change, such a change may still be shown with the
                            # picks, and the record of it stays (#307).
                            claimed = keys == MOD1 and 0 < own == unaccounted
                            self._account(seen, partial=not claimed)
                        if native != added:
                            # A Ctrl+Shift press whose range in the tree added other rows than
                            # the list's, which only its write shows: until then the record is
                            # unknown, so that a command or a drag writes the picks and acts on
                            # nothing, rather than act on rows the tree did not show (#352).
                            self._shown = None
                        # The tree shows this press as the list read it, unless the tree does not
                        # show the row a Ctrl press toggled, a Shift press in add mode may have
                        # added its range to rows the list drops, a Ctrl+Shift press's range in
                        # the tree adds other rows than the list's, which its write shows instead
                        # (#352), or the engine skipped a press whose listener changed the picks
                        # (#307).
                        read = (
                            (
                                engine
                                and not (keys == MOD1 and (not own or overwritten))
                                and not (keys == SHIFT and add_mode)
                            )
                            or self._selection.names() == [ref.name for ref in before]
                        ) and native == added
                        if not keys and unaccounted and name in {ref.name for ref in before}:
                            # A plain press on a picked row keeps the picks. Changes unaccounted
                            # when this listener ran may include its native release, handled
                            # before it, which selected a row itself, at the press or under the
                            # pointer: the release's listener then counts nothing newer, and the
                            # list does not read that row (#307).
                            read = False
                            if self._selection.names() != [name] and self._press is press:
                                # They may instead have come since the tree last showed the
                                # picks, as when a selection made through accessibility replaced
                                # them: the tree then selected this row alone, and the write shows
                                # the other picks again, which a drag would carry though the user
                                # did not see them selected at the press (#334). The listener
                                # cannot tell which, so the press keeps the picks, and a release
                                # over another row keeps them as at human speed. A gesture comes
                                # before any release, so its drag does not start. Only this press's
                                # own record is marked, not one voided or replaced since.
                                self._press = replace(press, unshown=True)
                        if keys == MOD1 and (not own or overwritten):
                            # The tree does not show the row this listener toggled: hold
                            # toggles, Space included, until the write shows it (#288).
                            self._hold_toggles()
                        elif (
                            not keys
                            and engine
                            and (shown is None or name not in shown)
                            and self._selection.names() == [name]
                        ):
                            # A plain press on a row the tree did not select deselected the rows
                            # the tree showed and selected its own, which the picks are now. The
                            # tree showed `_shown` with the changes counted since `_shown_at`, so
                            # this press's own share, counted from then, is at most every change
                            # up to and including it, and those are all superseded by it. Its
                            # listener accounts for them, so that a Ctrl+click handled before it
                            # ran, as when the user clicks ahead while LibreOffice is busy, still
                            # sees its own change alone (#44, #310's review). A write that lands
                            # between this press and its listener moves `_shown_at` past the
                            # press, and the share then covers later changes; telling that write
                            # from one before the press, such as a click's on a selected row,
                            # would need the press's time, which no listener has (#310's reviews).
                            # With the record unknown, there is no share to count. The share
                            # claims what it covers, also what an earlier input left unclaimed,
                            # which the press deselected (`_account`).
                            if shown is not None:
                                own_plain = shown_at + len(shown) + 1
                                share = max(self._accounted, min(seen, own_plain))
                                self._account(share)
                            if seen > self._accounted:
                                # Changes beyond the share came before the press, which
                                # superseded them, or after it, as a selection made through
                                # accessibility before this listener ran: the write tells which
                                # from the tree (`_overtaken`, #307).
                                self._unclaimed = True
                        elif keys == SHIFT and engine and not add_mode and shown is not None:
                            # A Shift press deselected the rows the tree showed and selected the
                            # range from its cursor, since the list's write left it no anchor
                            # (#313): one change for each row of `_shown` and of that range,
                            # counted from `_shown_at`. After a range, that cursor is on the
                            # range's end and the list's anchor on its start, so the tree's range
                            # can be longer than the picks, which the write shows instead (#349).
                            # It claims as many, as a plain press's share does. Changes beyond them
                            # may be a selection made through accessibility before this listener
                            # ran, or a range from another row: the tree's cursor may be elsewhere
                            # than the list's last write left it, as before a key's write (#326).
                            # Then the tree is not read, and neither is a range other than the
                            # picks: a write that finds it changed drops the picks (`_overtaken`,
                            # #307). The count is not accounted, so input judged by it still
                            # refuses until the write.
                            ranged = picked = self._selection.names()
                            if tree_range is not None:
                                ranged = tree_range
                            self._unclaimed = seen > shown_at + len(shown) + len(ranged)
                            read = read and not self._unclaimed and ranged == picked
                self._queue_selection()
        if not read:
            self._unread()

    def press_failed(self, event) -> None:
        """The left press whose listener failed is undecided (`_Mouse.mousePressed`, #318).

        The tree selected, toggled or extended rows for it, which the list may not have taken: a
        failure before the listener decided the press leaves no record of it, and one after can
        leave picks it meant to change. The listener's guard queued the write of the picks, which
        shows them over the press's rows. Until the release, the press is one outside the rows and
        voided (`_Press.undecided`): its gesture starts no drag, which would carry those picks, and
        its release does nothing; the intake, cursor events and tab observation wait for the
        release, as during any held press. A right press keeps its own handling.
        """
        if event.Buttons & LEFT and not event.Buttons & RIGHT:
            self._press = _Press.undecided(event, self._monitor.generation)

    def mouse_released(self, event) -> None:
        after_drag, self._drag_release = self._drag_release, False
        if after_drag:
            # VCL's engine waited for the release that a drag took, or did not make a click of,
            # and may have acted on this one instead: the list reads what it changed as this
            # release's own, and the write shows the picks over it (#356).
            self._input_seen = max(self._input_seen, self._unowned)
            self._queue_selection()  # Ahead of a right release's menu.
        if event.Buttons & RIGHT:
            # Open on release on every platform, so that the release cannot pick an item.
            x, y, seen = event.X, event.Y, self._context_input
            self.post(lambda: self._open_menu(x, y, seen=seen), "the sheet tab menu")
            return
        if not event.Buttons & LEFT:
            # A release names only the button released: another button's leaves a held left
            # press, and its gate on native cursor events, in place (#71).
            return
        # A change counted after this read came after the release, whose own native selection
        # was counted before it (#307), and after the latest listener's read of the count. Only a
        # plain press's release can select natively: the release of a Shift, Ctrl or Ctrl+Shift
        # press, or of none, reads nothing as its own, so a change counted before it, such as a
        # press handled meanwhile, still leaves the click's write to read the tree (#329).
        seen, before = self._unowned, self._input_seen
        press, self._press = self._press, None
        if press is not None and not press.modifiers & (SHIFT | MOD1):
            self._input_seen = max(before, seen)
        if press is None or press.name is None:
            return
        # Not `check()`: its update needs the solar mutex, which this listener runs without, and
        # the work posted below checks before anything acts on the pressed handle (#284).
        moved = press.generation != self._monitor.generation
        if press.voided or moved or not self._pressed_sheet_in_place(press):
            # A refresh during the press moved the pressed sheet away or showed another sheet
            # under its name. The gesture then has no effect at all (#28): no activation, and
            # whatever the tree selected on release is undone. The list's own picks come back,
            # each still the sheet it was picked as, including any newer pick made meanwhile,
            # by following Calc or by keyboard.
            self._selection.revalidate()
            # The native release moved the tree's cursor to the row under the pointer before
            # this callback, and `cursor_changed` ignored that while the press was held: only
            # the list moved its cursor meanwhile, by its keys or by following Calc, each time to
            # a shown row's ref, so after `revalidate` it is one or None. It stays, also outside
            # the picks, never that late row (#71). A refresh that dropped it during the press
            # already gave it to a pick (`_apply_selection`); one dropped since then goes to the
            # pick under the pressed name, unless a refresh has dropped every pick since the
            # press, or to the first, since this listener reads no handle for it. The write below
            # shows it there, so keys move from where the tree shows the cursor, unlike a key's
            # own revalidation, which keeps the cursor's row until the refresh (#314).
            picks = self._selection.picked
            first = picks[0] if picks else None
            pressed = None
            if not press.voided:
                pressed = next((ref for ref in picks if ref.name == press.name), None)
            kept = self._selection.cursor or pressed or first
            # This listener writes the picks back as before #71, with the tree's cursor on a
            # pick: showing an unpicked cursor's row takes a clear after its select, a native
            # call the listener does not make. The write queued as the listener returns moves
            # the tree's cursor to the list's; if that write stops partway, the record stays
            # unknown, so no command acts on what the tree shows then (#257).
            unpicked = kept is not None and kept.name not in self._selection.names()
            written = (pressed or first) if unpicked else kept
            self._selection.cursor = written
            # The native release selected the row under the pointer, so the tree does not show
            # the record: a write that keeps the record because a failure can leave only what it
            # says, a clear of an empty tree or a repeat of its one pick, must not keep it here,
            # or the intake would take that row as a pick after a failure (#315).
            self._shown = None
            try:
                self._show_selection()
            finally:
                # Work that the write's calls let run may have moved the cursor since
                # (`_Mouse._handle`): only the cursor set here for the write goes back.
                if self._selection.cursor is written:
                    self._selection.cursor = kept
            return
        row = press.row
        if row is None or press.modifiers & (SHIFT | MOD1):
            if press.modifiers & (SHIFT | MOD1) and seen > before:
                # Changed since the press's listener read the count, though this release selects
                # nothing natively: another press handled meanwhile, a selection made through
                # accessibility, or a native release that selects after all. The list cannot tell
                # which, so the intake must not take the tree for it (#307, #329).
                self._unread()
            self._queue_selection()
            return
        if self.geometry().row_at(event.Y) != row:
            if seen > before:
                # Changed since the press's listener read the count: the native release of a press
                # on a selected row narrows the tree itself, at the press or under the pointer,
                # which this release does not pick, and a change counted with it may be its own.
                # The intake must not take a row from that (#307).
                self._unread()
            self._queue_selection()
            return
        self._selection.choose(press.name, self._handles, self.names())
        if seen > self._accounted and not after_drag:
            # The native release narrowed the tree to the pressed row before this listener ran,
            # and a change made since, such as through accessibility, is counted with it: the
            # write shows the pressed sheet only if the tree does (`_overtaken`, #307). After a
            # drag, the engine may have selected the row where that began, if it skipped this press.
            self._unclaimed = True
        self._queue_selection()
        if press.clicks == 2:
            # Activation reads Calc's tabs, which needs the lock this listener runs without (#269).
            name, handle, generation = press.name, press.handle, press.generation
            self.post(
                lambda: self._activate_pressed(name, handle, generation), "activating a sheet"
            )

    def _activate_pressed(self, name: str, handle: Any, generation: int) -> None:
        """Activate a double click's pressed sheet, posted by its release at `generation`.

        The release proved the pressed handle at that generation. `activate` alone compares the
        list's current proof, which work queued ahead of this one, such as the release's own
        selection flush, advances when it refreshes; meanwhile a deleted sheet's handle can have
        turned to another sheet that then took its name (#269).
        """
        if self._disposed:
            return  # The document's monitor may be detached too, and its check raises.
        if self._monitor.check() != generation:
            self.post(self.refresh, "refreshing the sheet list")
            return
        self.activate(name, handle)

    def _pressed_sheet_in_place(self, press: _Press) -> bool:
        """Whether the pressed row still shows the pressed sheet, under the same name."""
        if press.row is None or press.row >= len(self.rows):
            return False
        if self.rows[press.row].name != press.name:
            return False
        try:
            return press.handle is not None and press.handle.getName() == press.name
        except Exception:
            return False

    def open_menu_for_keyboard(self) -> None:
        if self._disposed:
            return  # Queued by a key, as Enter's activation is (#282).
        picked = self._current_picks()
        if not picked:
            return
        index = self.names().index(picked[0].name)
        self._show_row(index)  # Holds presses if this scrolls, as a key's write does (#299).
        geometry = self.geometry()
        self._open_menu(
            geometry.row_height, geometry.gap_y(index) + geometry.row_height // 2, picked
        )

    def _open_menu(
        self, x: int, y: int, refs: list[Ref] | None = None, seen: int | None = None
    ) -> None:
        """Open the sheet tab menu for the list's picks, each checked to be its sheet still.

        The menu gets a fresh snapshot whose handles are those sheets; it checks them again
        when the chosen command runs. A right press's menu targets the picks when it was
        pressed on one, after its write showed them, and otherwise the pressed row alone. When
        the record of what the tree shows does not say it shows the picks, after that write
        failed partway or left a newer change in the tree, it targets the pressed row alone too
        (`_overtaken`, #257, #307).
        """
        if seen is not None and seen != self._input:
            if self._context_input == seen:
                self._context_target = None  # Preserve a newer right-click's target, if any.
            return  # Newer input wins over an older context request still in the UI queue.
        if self._disposed or self._busy or self._menu_context or self._observed is None:
            self._context_target = None
            return
        if refs is None:
            target = self._context_target
            if target is None or self._context_generation != self._monitor.check():
                self._context_target = None
                self._queue_selection()
                return
            names = self._selection.names()
            shown = self._shown is not None and set(self._shown) == set(names)
            refs = list(self._selection.picked) if shown and target.name in names else [target]
        if not refs:
            return
        generation, structure, activated = self._generation, self._proven, self._activation_input
        observed = snapshot(self.document)
        names = {sheet.name for sheet in observed.sheets}
        if not all(ref.name in names and _current(ref) for ref in refs):
            self._context_target = None
            self.refresh()  # A pick changed since this check began: open nothing.
            return
        picked = [ref.name for ref in refs]

        def unchanged() -> bool:
            return (
                self._monitor.check() == structure
                and self._generation == generation
                and self._activation_input == activated
            )

        if not unchanged():
            self._context_target = None
            self.refresh()
            return
        self._menu_context = True
        self._activating = True
        chosen = None

        def complete() -> None:
            try:
                # A list that closed after the popup runs no command, as one that closed during
                # it does (`uno_menu`, #63, #285); the menu's state still ends below.
                if not self._disposed:
                    self._menu_action(chosen, observed, refs, structure, unchanged)
            except DisposedException:
                self._tabs.stop()  # The view closed while its command ran.
            finally:
                self._finish_menu()

        try:
            chosen = self._menu.show(self.peer, x, y, observed, picked)
        finally:
            # Act once the popup has closed. A built-in command runs inside this completion,
            # after every check; its synchronous dialogs, such as Delete's confirmation, return
            # before the list refreshes.
            self.post(complete, "completing the sheet menu")

    def _menu_action(self, chosen, observed, refs, structure, unchanged) -> None:
        if chosen in MOVE_IDS:
            self._move_selection(MOVE_IDS[chosen], observed, refs, structure)
        elif chosen == HELP:
            shell = self.context.ServiceManager.createInstanceWithContext(
                "com.sun.star.system.SystemShellExecute", self.context
            )
            shell.execute("https://viell-dev.github.io/slop-calc-sheet-manager/", "", 2)
        elif chosen == RENAME_SHEETS:
            self._rename(observed, refs, unchanged)
        elif chosen == SHOW:
            if not unchanged():
                self._command_refused()
                return
            result = show_sheets(self.context, self.document, observed, [ref.name for ref in refs])
            self.refresh()
            if result.status != "done":
                show_error(self.peer, tr("Sheet Manager"), result.message)
        elif chosen in COMMANDS:
            message = self._menu.run(chosen, observed, [ref.name for ref in refs], unchanged)
            if message:
                self.refresh()
                show_error(self.peer, tr("Sheet Manager"), message)

    def _finish_menu(self) -> None:
        try:
            if not self._disposed and not self._tabs.stopped:
                # A command's result can still drop picks under the identity rules.
                self.refresh()
                self._selection.revalidate()
                self._show_selection()
        finally:
            self._activating = False
            self._menu_context = False
            self._context_target = None
            self._tabs.acknowledge()

    def _rename(self, observed, refs, unchanged) -> None:
        """Rename the menu's targets together through the list's dialog, then carry the picks.

        The dialog checks the plan against `observed`, the menu's snapshot, before it closes;
        `apply_renames` checks everything again before it changes a name. After a verified
        rename at the generation the picks were proved at, the refresh carries every ref of a
        renamed sheet to its new name, through its retained handle (`Selection.carry`).
        """
        if not unchanged():
            self._command_refused()
            return
        changed = tr("The sheets changed while this dialog was open. Cancel and try again.")

        def check(plan) -> str:
            if not unchanged() or not is_current(self.document, observed):
                return changed
            return preflight(self.context, self.document, observed, plan)

        batch = Batch([sheet.name for sheet in observed.sheets], [ref.name for ref in refs])
        plan = RenameDialog(self.context, self.frame.getContainerWindow(), batch, check).run()
        if plan is None:
            return  # Cancelled: nothing changed.
        if not unchanged():
            self._command_refused()
            return
        renamed = None
        self._busy = True
        try:
            self._update_moves()
            result = apply_renames(self.context, self.document, observed, plan)
            if result.status == "done":
                renamed = dict(plan.renames)
        finally:
            self._busy = False
            self.refresh(renamed)
        if result.status != "done":
            show_error(self.peer, tr("Sheet Manager"), result.message)

    def _command_refused(self) -> None:
        self.refresh()
        show_error(
            self.peer,
            tr("Sheet Manager"),
            tr("The sheets changed while the menu was open. The command was not run."),
        )

    # Drag and drop

    def start_drag(self, event) -> None:
        press, self._press = self._press, None  # A drag is not a click.
        self._drag_release = True
        if self._busy or self._drag is not None or self._observed is None:
            return
        if self._presses_held is not None:
            # A rebuild or a scroll may have changed the rows since the tree handled the press,
            # and the press's listener may not have run: a rebuild's write replaced the row the
            # press selected with the picks, which a drag would carry instead (#295). The press's
            # listener decides the press, held; the gesture starts nothing.
            return
        for held, release in (
            (self._toggles_held, self._toggles_release),
            (self._ranges_held, self._ranges_release),
        ):
            if held is not None and (self._selection_write_pending or release is held):
                # A key or type-ahead that changed the picks or moved the cursor holds toggles or
                # range presses until work posted once a write has shown them has run. Until
                # then its write is queued, and the record holds its picks, or it has shown them
                # over the selection of a press made since: the drag would carry them (#304).
                # The press's listener decides the press. Once that write was left undone, for
                # a newer change of the tree (#307), the intake takes the tree's selection.
                return
        if press is not None and (press.voided or press.unshown):
            # The press's listener failed before it decided the press, whose native selection the
            # list has no record of (#318), or the list dropped every pick while it was held. Or
            # the press kept other picks that the tree may not have shown when it handled the
            # press (#334).
            return
        if (self._selection_write_pending or self._pointer_depth) and (
            self._unowned != self._accounted
        ):
            # The intake takes nothing while a write is pending, so the drag would carry the
            # record of the picks, which lacks a change of the tree that no listener has taken:
            # this press's own, whose listener has not run, as behind an earlier click's listener
            # or a key's queued write (#304, #294). Nor does it inside a mouse listener, whose UNO
            # calls may let other work run (`_Mouse._handle`), as they would this gesture: the
            # listener has not yet decided its press, which may keep picks that the tree stopped
            # showing, before it marks them (#334).
            return
        # Not `check()`: VCL fires the gesture without the solar mutex, which the check's update
        # needs. The drop's posted `_move` checks before anything moves (#284).
        proof = self._proven
        picked = [ref.name for ref in self._picks_at(self._monitor.generation)]
        if not all(sheet in picked for sheet in self._pressed_sheets(event, press)):
            # A sheet the user may have pressed is not among the picks: a write of an earlier
            # input's picks landed over a press that changed nothing in the tree, as in the
            # gutter, or the press deselected its own row or was below the rows, or the gesture
            # may be a later press's at the point of a held one under which the rows moved (#335).
            # The press's listener decides the press.
            return
        if self.document.isReadonly() or self.document.isProtected():
            return
        if not is_current_as_reported(self.document, self._observed):
            # Refused. The refresh samples Calc's tabs, which never runs in a listener (#264).
            self.post(self.refresh, "refreshing the sheet list")
            return
        transferable = _Transferable(uuid.uuid4().hex)
        self._drag = _Drag(picked, self._observed, transferable, proof)
        try:
            self._drag_source.startDrag(
                event, DRAG_ACTIONS, 0, 0, transferable, self._listeners["source"]
            )
        except Exception:
            self._drag = None
            raise

    def _pressed_sheets(self, event, press: _Press | None) -> tuple[str | None, ...]:
        """The sheets the user may have pressed to make a drag gesture, None for no sheet.

        VCL reports the press's position as the gesture's origin, in the tree's own pixels, the
        point the press's mouse event has (`ImplHandleMouseEvent`, #335). The origin maps through
        the position that presses map through (`_position`, #299) to the sheet shown there, which
        a press made since the rows last moved has pressed: a scroll or rebuild the list has seen
        since a press holds presses until work posted after that press's listeners has run
        (`_presses_held`).

        A press whose listener has run keeps its record until its release's listener runs. When
        the origin is that press's point, the gesture may be that press's own, made after the rows
        moved under the held button, as by the wheel, a taller view or a refresh, once the hold
        their change began has ended; or that of a later press at the same pixel, made after the
        release, whose listeners VCL queues behind that release's (`VCLXWindowImpl::callBackAsync`)
        and which VCL counts as a new click once the double-click time has passed. Nothing the
        gesture has tells the two apart: its event has the motion's buttons and modifiers and the
        latest click count. The user then pressed either the sheet that the listener decided,
        None for a press it held or one below the rows, or the sheet shown at the origin, and both
        are returned (#386's review). Python state alone; None before the list has seen where its
        rows show.
        """
        shown = None
        if self._position is not None:
            row = RowGeometry(*self._position, len(self.rows)).row_at(event.DragOriginY)
            shown = None if row is None else self.rows[row].name
        if press is not None and press.at == (event.DragOriginX, event.DragOriginY):
            return (press.name, shown)
        return (shown,)

    def drag_over(self, event, ours: bool) -> None:
        if self._drag is None or not ours:
            event.Context.rejectDrag()
            return
        event.Context.acceptDrag(ACTION_MOVE)
        self._pointer_y = event.LocationY
        geometry = self.geometry()
        gap = geometry.gap_at(event.LocationY)
        if gap != self._gap:
            self._gap = gap
            self.peer.invalidate(0)
        edge = max(8, geometry.row_height)
        height = self._height()
        if event.LocationY < edge:
            self._set_scroll(-1)
        elif event.LocationY > height - edge:
            self._set_scroll(1)
        else:
            self._set_scroll(0)

    def drop(self, event) -> None:
        drag = self._drag
        if drag is None or not _carries(event.Transferable, drag):
            event.Context.rejectDrop()
            self.clear_drag_feedback()
            return
        event.Context.acceptDrop(ACTION_MOVE)
        gap = self.geometry().gap_at(event.LocationY)
        # Complete the drop first: on Windows the drag source waits on another thread.
        event.Context.dropComplete(True)
        self.clear_drag_feedback()
        self.post(lambda: self._move(drag, gap), "moving sheets")

    def end_drag(self) -> None:
        self._drag = None
        self.clear_drag_feedback()
        if self._write_waits:
            # The drag took the release, whose write the press's waited for (#359). A drop that
            # moved sheets has written them already.
            self._queue_selection()

    def _drop_refused(self) -> None:
        """A sheet may have been inserted or deleted during the drag: its handles prove nothing."""
        self.refresh()
        show_error(
            self.peer,
            tr("Sheet Manager"),
            tr("Sheets may have been added or removed during the drag. Nothing was moved."),
        )

    def clear_drag_feedback(self) -> None:
        self._scroll = 0
        if self._gap is not None:
            self._gap = None
            if not self._disposed:
                self.peer.invalidate(0)

    def paint_rows(self) -> None:
        if self._disposed or self._restoring_cursor:
            return
        geometry = self.geometry()
        self._row_paint.draw(self.rows, geometry, set(self._selection.names()))
        # A paint shows the rows where the user sees them, also after a scroll no list code saw,
        # such as the wheel's: presses map through that position from now on (#299).
        self._note_position(geometry)
        if not self._decoration_pending:
            self._decoration_pending = True
            self.post(self._decorate_rows, "finishing sheet row borders")

    def _decorate_rows(self) -> None:
        try:
            if not self._disposed and not self._restoring_cursor:
                self._row_paint.decorate(self.geometry(), self._gap)
        finally:
            self._decoration_pending = False

    def _set_scroll(self, direction: int) -> None:
        self._scroll = direction
        if direction and not self._scrolling:
            self._scrolling = True
            start_thread(self._scroll_loop, "auto-scroll")

    def _scroll_loop(self) -> None:
        # dragOver stops while the pointer rests, so a timer keeps scrolling at the edges.
        try:
            while self._scroll and self._drag is not None and not self._disposed:
                time.sleep(SCROLL_INTERVAL)
                if not self._scroll_pending:
                    self._scroll_pending = True
                    self.post(self._scroll_step, "auto-scroll")
        finally:
            self._scrolling = False

    def _scroll_step(self) -> None:
        self._scroll_pending = False
        if not self._scroll or self._drag is None or not self._nodes:
            return
        geometry = self.geometry()
        first = geometry.first_visible()
        target = first - 1 if self._scroll < 0 else first + geometry.visible_rows(self._height())
        if 0 <= target < len(self._nodes):
            self.tree.makeNodeVisible(self._nodes[target])
            self._gap = self.geometry().gap_at(self._pointer_y)
            self.peer.invalidate(0)

    def _move(self, drag: _Drag, gap: int) -> None:
        """Move the dragged sheets through the reorder layer (docs/reordering.md).

        The plan uses the snapshot the list showed when the drag started; the layer refuses it
        if any sheet has changed since, and keeps the active sheet and Calc's tab selection.
        """
        if self._disposed:
            return
        if drag.generation != self._monitor.check() or self._proven != drag.generation:
            self._drop_refused()
            return
        try:
            plan = plan_move(drag.observed.sheets, drag.names, "drop", gap)
        except ValueError as error:
            show_error(self.peer, tr("Sheet Manager"), str(error))
            return
        if not plan.moves:
            return  # Dropped in place.
        self._busy = True
        try:
            if not self.frame.isActive():
                self.frame.activate()  # Calc's undo of sheet moves needs the active view.
            result = apply_order(self.context, self.document, drag.observed, plan)
        finally:
            self._busy = False
            self.refresh()
        if result.status != "done" or result.message != tr("Sheets moved."):
            # Refusals, failures, and a successful move whose view could not be restored.
            show_error(self.peer, tr("Sheet Manager"), result.message)

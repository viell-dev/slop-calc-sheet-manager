# Releasing Sheet Manager

Agents may publish prereleases, stable releases, and their user-facing release notes under the
owner's standing approval. Readiness includes the checks below and the independent review in
[AGENTS.md](AGENTS.md#review). The extensions.libreoffice.org listing is the only step that needs
the owner's sign-in; prepare the listing text, screenshots, compatibility information, and files
before asking them to sign in. Do not put that account's credentials in CI.

Published builds and their stages are listed on
[Releases and test builds](https://viell-dev.github.io/slop-calc-sheet-manager/guide/releases).
Read the version from `extension/description.xml`; a prepared version does not establish
publication.

## First stable release

0.1.0, published on 2026-12-03, is the first stable release: the feature set delivered in
0.0.6, with the fixes and polish that followed. The
[release goal](https://github.com/viell-dev/slop-calc-sheet-manager/issues/120) records its scope
agreement and release conditions, and the
[release tracker](https://github.com/viell-dev/slop-calc-sheet-manager/issues/93) its evidence. The
owner published the
[extensions.libreoffice.org entry](https://extensions.libreoffice.org/en/extensions/show/99764)
with 0.1.0 from the [listing material](listing/README.md)
([#339](https://github.com/viell-dev/slop-calc-sheet-manager/issues/339)).
A prepared package or merged preparation PR never settles a release's readiness.

### What blocks a candidate or stable release

A release is the goal; finding and fixing every defect is not. A defect blocks a candidate or the
stable release when a person can plausibly meet it in ordinary use of a supported host, with the
mouse, keyboard, menus or a screen reader at human speed and up to 1,000 sheets, and it:

- makes a command or drag act on sheets the person did not select, loses or changes document
  content, or breaks undo or recovery;
- crashes or hangs LibreOffice;
- makes a main task unusable, or is a regression that a person would notice;
- breaks installation, updates or removal, allows publication without the required release
  evidence, or makes a safety statement untrue.

A blocker the owner identified always blocks. Record a defect that needs an injected failure of a
LibreOffice call, input or a programmatic selection within one pass of LibreOffice's event queue, or
a deliberately constructed edit; state the limit in the guide where a user could meet it, and
schedule the fix after the release. Evidence that it happens in ordinary use makes it a blocker.
Searching for more such cases is not a release step: reviews and randomized checks that keep finding
them, each rarer than the last, are a reason to stop and release. The release PR lists every open
defect with its disposition.

## Versions and titles

This is a LibreOffice-compatible numeric versioning policy, **not full Semantic Versioning**.
The constraint comes from the installed extension's version comparison, not from GitHub or
extensions.libreoffice.org. GitHub can host SemVer tags, and a directory listing may contain only
stable builds, but neither changes how LibreOffice compares a manually installed test OXT with
the next stable OXT. Every published build, stable or test, gets a GitHub release with its OXT
and checksum. The extension-directory listing follows the first stable release
([#339](https://github.com/viell-dev/slop-calc-sheet-manager/issues/339)).

`extension/description.xml` is the only source of the extension version. Use exactly three plain
dotted numbers, without a `v` prefix, leading zeroes, suffixes, or build metadata. When reserving
a new version, it must exceed every published build, stable or prerelease, and every reserved
numeric tag. Completing an already-reserved draft follows the recovery procedure below.
Never replace a published file, move a tag, delete a published release, or reclassify a prerelease
as stable. Fix a bad build with a larger version.

Every publication names its **stage** in the Release workflow's `stage` input. Stages describe a
build's progress towards its target release, measured against that release's agreed scope:

- **alpha:** features, formats, or workflows still change. Testing one does not imply that a
  stable release is close.
- **beta:** the target release's agreed features are complete, and work turns to fixes and
  polish.
- **rc** (release candidate): only for a build intended to become the target release. The stable
  release then differs from the last candidate only in its version number and in the changelog
  and documentation that name versions. Any other change to the package, or to what its users are
  told about its behaviour, needs another candidate first; maintainers' procedures and the directory
  listing's material do not.
- **stable:** an ordinary release. It is always chosen explicitly; it is never inferred from a
  version number or an empty target, and the workflow defaults to `alpha`.

The stage is release metadata, not part of the version. It appears in the GitHub release title,
and every stage except `stable` sets GitHub's **Pre-release** flag, which selects the channel. The
OXT, tag, and asset names carry only the plain number, so users tell a test build from a stable
release by the title and the **Pre-release** flag. Record why a build enters beta or rc in its
release preparation PR.

- Stable patch numbers have no reserved range: `0.1.89`, `0.1.90`, `0.1.91` and `0.1.100` are
  all valid stable versions. The workflow's `stage` input and GitHub's stored flag determine
  the channel; no version digit implies test status.
- Alpha builds use the next unused increasing numeric version, normally with `target` empty. For
  example, `0.1.1` produces the title `0.1.1 alpha`. No stable target or feature-completeness
  claim is inferred. An alpha may name an agreed target: `0.0.4` with target `0.1.0` is
  `0.1.0 alpha (0.0.4)`.
- Beta and rc builds require their agreed `target`, the next-minor or next-major `.0` release of
  the package version, which therefore always exceeds it. For example, `0.0.7` with target `0.1.0`
  is titled `0.1.0 beta (0.0.7)`, `0.0.9` with the same target is `0.1.0 rc (0.0.9)`, and `0.8.91`
  with target `1.0.0` is `1.0.0 rc (0.8.91)`. A stable release has no target and is titled with
  its version alone, such as `0.1.0`.
- Builds `0.0.2` to `0.0.4` were published before stages existed, as `0.1.0 test build (0.0.2)`
  and so on; they are alpha builds. Published titles, tags, and assets remain unchanged. Release
  history and the feeds read only GitHub's flag and the packaged metadata, never titles, so every
  earlier title stays valid.
- Every later publication, including a stable fix between test builds, takes a larger unused
  version. For example, after stable `0.1.90` and test build `0.1.91` for `0.2.0`, a stable fix
  can use `0.1.92`. The final `0.2.0` remains larger than all three. This preserves one increasing
  installed-package version across channels without putting a ceiling on stable patches.

LibreOffice does not use SemVer prerelease ordering. Its
[`compareVersions` implementation in 26.8.1.1](https://github.com/LibreOffice/core/blob/libreoffice-26.8.1.1/desktop/source/deployment/misc/dp_version.cxx)
splits on dots, removes leading zeroes, and compares each component by length and then text.
Thus `0.0.2 < 0.0.3 < 0.1.0`, but **`0.1.0-beta.1 > 0.1.0`** and
**`0.1.0-rc.1 > 0.1.0`**, contrary to SemVer. LibreOffice uses this comparator for
[update selection](https://github.com/LibreOffice/core/blob/libreoffice-26.8.1.1/desktop/source/deployment/misc/dp_update.cxx)
and [manual replacement warnings](https://github.com/LibreOffice/core/blob/libreoffice-26.8.1.1/desktop/source/deployment/gui/dp_gui_extensioncmdqueue.cxx).
A final release would not be offered to someone running the suffixed candidate; installing it
manually would be described as a downgrade. Removing the candidate first is possible, but is an
unnecessary obstacle in the normal test-to-stable path.

Keeping one version across the installed package, Git tag, release and asset names avoids a
separate mapping between SemVer labels and native package numbers. Stable versions use
major/minor/patch numbers, while the stage is explicit metadata rather than a suffix or
reserved numeric range. This differs from SemVer prerelease notation and precedence. Before 1.0,
compatibility may change between feature releases.

The pure comparator used by release checks and feed tests follows LibreOffice's rules, including
zero and missing components. Release validation additionally refuses noncanonical strings and
checks each stage's target and increasing versions across both channels. Revisit this policy if
LibreOffice supports SemVer prerelease precedence in every supported version. Moving stages into
the version, such as `0.1.0-beta.1`, would then still need a migration in which installed
numeric builds keep receiving updates.

## Human release testing

A person must install and use a representative candidate before the first
stable release, including a stable release below 1.0, and before stable delivery
of substantial changes to the interface, interaction, or main user workflow.
Working functions, automated UI checks, agent review, and CI cannot establish
that the product is understandable and usable. Human testing complements all
required automated checks; it does not replace them.

For a routine fix, the release PR may reuse recorded human evidence while the
tested workflow remains representative. Link the report and explain what changed
since the tested build and why no further human pass is needed. Genuine earlier
use can supply evidence with its build, scope, feedback, and limits recorded;
silence, downloads, and a partial test are not blanket acceptance.

1. Prepare a brief practical test of the main user journey, including
   installation, discoverability, ordinary tasks, feedback, and recovery.
   Complete agent verification first. Supply a directly downloadable installable
   build, installation instructions, synthetic inputs, numbered tasks and
   expected outcomes. Ask what felt unclear or awkward as well as what failed,
   and request the build, environment, tested tasks, and remaining untested areas.
   Do not ask a person to build from source or reconstruct a development thread.
2. Create or reuse a dedicated issue before requesting the test. Use
   `Type: Maintenance` and `Needs: Human`, or `Needs: Owner` when only the owner
   can supply the answer; never both Needs labels. Assign the person being asked,
   including the owner when asking them under `Needs: Human`. If no tester is
   identified, assign the owner to arrange one. State the stable release it
   blocks, use `Status: Blocked` on the waiting release work, and link the
   request from the release tracker and preparation PR.
3. A prerelease can supply the test build after its required automated checks.
   Create the request before publishing it; add and verify the actual download
   links before handoff, and link the request in the release notes. A dry-run
   artifact is also usable if the recipient can download and install it.
   Before ending the thread, verify the live issue's assignee and labels and
   link it prominently with the pending action and release impact. Publishing a
   candidate or merging preparation does not finish the human request; do not
   close it through a PR closing keyword.
4. Record the person's actual observations separately from the agent's
   assessment. Retain useful partial results, request only missing coverage, and
   retest material fixes in affected workflows. Track and triage reported defects.
   Assess open defects against ordinary use, safety, accessibility, and advertised
   scope: a known-issues entry, enhancement label, or upstream cause does not by
   itself make one acceptable. Fix release blockers. An owner-identified blocker
   remains blocking until fixed or the owner explicitly changes its scope;
   agents cannot silently defer it past stable.
5. Before stable publication, the release PR links the completed human report,
   relevant defect dispositions, candidate-to-final changes, and remaining limits.
   Missing required coverage or unresolved blockers stop publication even with
   green CI. Keep the request open until its answer and resulting work are
   handled, or explicitly supersede it with a linked replacement. Check pending
   requests when maintenance resumes; an issue reply alone does not restart an
   agent unless monitoring is configured.

Agents continue to own implementation, verification, review, packaging,
publication, and follow-up. This gate requires a proportionate human usability
pass, not human code review or repeated approval for every routine release.

For Sheet Manager, use a synthetic workbook to distinguish picked sheets from
the viewed sheet and grouped Calc tabs, move sheets, undo/redo, and use the
keyboard and context menu. Include layout, focus, feedback, and refusal reasons.
The [desktop test guide](docs/manual-tests.md) supplies cases to select from;
its platform inventory is not a requirement to make one person test every host.

## Reviewed translations

Release tooling uses the default OXT. It includes a message only while the recorded review key
matches its English source and translation. The sidebar titles and extension display name follow the
same rule. Each localized Help file and the Extension Manager description have separate keys
covering the whole English and translated file. Each pending message or file falls back to English
while approved translations continue to ship. LibreOffice selects a Help database by language,
so a partially translated Help directory includes English copies of its pending topics. The
dry-run plan lists included languages and pending counts for each language. Release notes report
partial translations.

Use the pull request's `translation-preview` CI artifact for language review. Its OXT has a
`-translation-preview` suffix and includes translations awaiting review. Compare each approved pair
with the exact text the reviewer saw, or with corrections they supplied and that were applied
verbatim. Send any agent rewrite back to the reviewer before approving it.

Run `python tools/catalogues.py sv` to print the keys alongside their source and translated text.
Record only approved keys in the corresponding language's object in `locale/reviewed.json`. Set each
key's value to the GitHub comment URL giving the approval. Remove obsolete keys when updating the
registry. Record first publication of an approved language in the changelog and update the README
and guide.

## Prepare and dry-run

1. On a task branch, set the version in `extension/description.xml`. Move the changes being
   released into a nonempty `## VERSION - YYYY-MM-DD` section in `CHANGELOG.md`, retaining an
   `Unreleased` section above it. Set the date to the planned publication date before dispatching
   the full release sweep. A later source change to that date needs fresh exact-revision CI and
   sweep evidence. The exact section body becomes the release notes; write for
   users, without an agent callout or footer. Update compatibility and installation documentation
   if needed. Do not change the extension identifier. In the user guide, give the changes being
   released a versioned marker, `<Unreleased since="VERSION" />`, replacing untargeted
   `<Unreleased />` or plain **Unreleased** labels. Keep the markers: published release history
   hides them automatically when that version reaches the guide's baseline (latest stable, or
   newest test build before the first stable release). Preparation, a reserved tag, and a draft do
   not hide them, including when publication fails or is abandoned.
2. Run `python tools/check.py` and the relevant
   [native LibreOffice checks](docs/development/native-testing.md). Before publishing each
   candidate, run the [ordinary-use walk](docs/development/native-testing.md#ordinary-use-walk)
   on the exact commit to be published, and record that commit, the seeds, the completed steps
   and any mismatches in the release tracker. Triage each mismatch against
   [what blocks a release](#what-blocks-a-candidate-or-stable-release), keep the first evidence,
   and investigate with the same inputs. The walk fixes its seeds: never change them, and never
   rerun the walk to get a pass. A seed replays the same inputs only until the product or the
   list's geometry first differs from an earlier run. This is a manual measurement alongside the
   required CI and sweep. Apply the [human-testing gate](#human-release-testing),
   link its assigned request and relevant open-defect dispositions in the preparation PR, and
   keep stable publication blocked until required human coverage and fixes are complete.
   Complete the release review that
   [AGENTS.md](AGENTS.md#review) requires, then merge the preparation PR and wait for **CI** on its
   exact `main` commit to succeed. Then manually run **Release sweep** on that same revision and
   require its **Full release sweep** aggregate and every lane, including Intel macOS headless
   integration, to pass. A standalone macOS run or an older Linux/Windows-only sweep cannot
   authorize release. Batch platform runs to at most once per week; check the recent Actions
   history and record the revision/run in the release issue before dispatch. If `main` advances,
   the old sweep cannot authorize the new revision. Complete independent work and wait for the next
   planned sweep when necessary.
3. In Actions, select **Release → Run workflow**, choose `main`, enter the exact version, choose
   the `stage`, and leave `dry_run` checked. For `beta` or `rc`, enter the agreed next-minor or
   next-major `target`; for alpha development, leave it empty unless a target is agreed; for
   `stable`, leave it empty and choose the stage deliberately, since the default is `alpha`.
   Inspect the resulting artifact:
   the OXT, `.oxt.sha256`, `release-plan.json`, `release-notes.md`, and prospective `site/` feeds.
   Check the plan's `stage` and `target`, the title, the Pre-release flag, notes, download URLs,
   minimum LibreOffice version, verification scope, and full-sweep URL.

The dry run builds from the exact checked-out commit with `tools/build.py`, runs the full static
and unit checks, requires successful routine CI and a full manual sweep on that commit,
independently verifies every required job rather than accepting skipped lanes in a green workflow,
validates version/metadata/changelog,
checks release history and tags, and generates prospective feeds. It creates no tag, draft,
release, or deployment. `dry_run` defaults to true.

For release-workflow development, a PR that changes `.github/workflows/release.yml`,
`.github/workflows/pages.yml`, `tools/github_release.py`, `tools/ci_policy.py`, or
`tools/release_data.py` also runs a planning preview on its head commit using the metadata version.
A pull request has no workflow
inputs, so the artifact contains a preview with stage `stable` and a separate
`prerelease-preview/` with an untargeted `alpha`, exercising both channels with an explicit stage
rather than inferring one from the number. Unit tests cover the targeted beta and rc titles.
It waits for successful routine CI and verifies its required jobs. Its plan explicitly says
**PR preview**; it does not require or supply full release-sweep evidence and cannot authorize
publication. Manual release dry runs and publication require the full sweep as well as routine CI.
The gate waits up to 70 minutes, covering the longest native job (60 minutes) plus startup time.
Validation and publication jobs allow 80 minutes for the wait, setup and asset validation.
The Mac integration runner has 30 minutes for its measured complete benchmark workload, within
a 33-minute command so that a late stall keeps its stacks
([#244](https://github.com/viell-dev/slop-calc-sheet-manager/issues/244));
functional assertion deadlines are separate and unchanged
([#162](https://github.com/viell-dev/slop-calc-sheet-manager/issues/162)). If that metadata version is
already published, the PR check emits a notice and skips release planning after static/unit
checks and validation of live published assets, history, and current feeds. In that case its
artifact contains only the current feed preview, with no prospective release plan. Existing
drafts and reserved tags still fail preparation; manual dispatches never skip readiness checks.
Manual dry runs may also choose a branch after the workflow has first landed on the default
branch. All publishing jobs stay disabled outside a manual dispatch on `main`. Normal feature
PRs do not run this release readiness gate: the metadata can still name the last published
version until the next release is prepared.

## Publish

Run **Release** again on the same `main` commit with the same inputs and `dry_run` unchecked.
If `main` has advanced, dry-run that new commit first. Publication repeats validation and
requires a successful routine **CI** push run and manual **Release sweep** on that exact `main`
commit, with every required job successful; a PR preview or another revision's sweep is insufficient.
Only the publishing job receives `contents: write`; no stored secret is needed.

The workflow creates the numeric tag at that commit, creates a **draft** GitHub release with the
stage's title, the changelog section, and the Pre-release flag for every stage but `stable`,
uploads the OXT and checksum, verifies that both are present and that GitHub's digest of each
uploaded asset equals the file it built, and only then publishes. A stable
release is also marked as GitHub's latest release; other stages are not. GitHub release
immutability is disabled during early development. Keep it disabled unless the owner directs
otherwise. An existing tag, published version, or draft is refused. Publication is serialized
so two workflow runs cannot reserve the same version or overtake one another.

After publication, the workflow calls **Pages**. Check the release's assets and checksum,
the Pages deployment, and both live feeds. Stable builds appear in both feeds. Alpha, beta, and
rc builds appear only in the prerelease feed. Installed copies always point to the stable feed;
installing a test build does not opt a user into future test builds.

Once both versions are public, run the live update check with the previous published build and
the newly published one, after Pages serves the deployment. For example, from the checkout:

```sh
python tools/live_update_check.py 0.0.12 0.1.0 --skip-build
```

Use `--prerelease` for alpha, beta and rc to require the new build only on the prerelease feed.
A stable build must be offered by both feeds. The command verifies both public OXTs against their
GitHub SHA-256 sidecars before installing, checks the offers from the older installation and
then upgrades the same private profile. Attach the outcome from
`test-results/live-update-<older>-to-<newer>-*/` to the release tracker. A failed check exits
nonzero and keeps the available logs and observations. Use the
[Linux Docker lab](docs/development/native-testing.md#linux-docker-lab), with bridge networking
for this check's live feed queries. The usual lab runs offline.

After a stable release, ask the owner in a `Needs: Owner` issue to add it to the
extensions.libreoffice.org entry, with the values that
[listing/README.md](listing/README.md#releases) describes. Nothing else waits for that step;
installed copies update from the project's own feed.

If a run fails after reserving its tag, do not delete or move it and do not rerun publication for
that version. Inspect the tag's exact commit, the draft and its assets, and the successful routine
CI and full-sweep runs.
A maintainer may finish that same draft by uploading only missing assets, verifying their bytes
against a rebuild of the tagged commit, and publishing it. Never use `--clobber` or replace an
asset. If its content is wrong or uncertain, abandon the draft/tag and prepare a higher version.
An older stalled draft may be completed even after a higher version has been published: feeds
sort by version, so the recovered build enters history without replacing the newest offer.

A run can also fail between reserving the tag and creating the draft, as 0.0.11's did during a
GitHub outage ([receipts](https://github.com/viell-dev/slop-calc-sheet-manager/issues/93)). The
run's log says what GitHub answered. A maintainer may then create the draft that the workflow would
have created, from the dry run's plan, if each of these steps succeeds. Record the results in the
release tracker; if any step fails or is uncertain, abandon the tag and prepare a higher version.
In the commands, `REPO` is `repos/viell-dev/slop-calc-sheet-manager`, and `plan.json` is the
`release-plan.json` from the artifact of the successful manual dry run on the same commit with the
same inputs.

1. Wait until [GitHub's status](https://www.githubstatus.com/) is good again.
2. Confirm that the tag is at the failed run's exact commit, that the plan's `target_commitish`,
   `tag_name`, `stage` and `target` match it and the run's inputs, and that no release or draft has
   the version. The second command must print nothing; it lists drafts only for an account with
   push access. If there is a draft, the previous paragraph applies instead:

   ```sh
   gh api REPO/git/ref/tags/VERSION --jq .object.sha
   gh api 'REPO/releases?per_page=100' --paginate --jq '.[] | select(.tag_name == "VERSION") | .id'
   ```

3. Build the package from a clean checkout of the tag with `python tools/build.py`. It must be
   byte-identical to the dry run's OXT, and its checksum file to the dry run's.
4. Create the draft, and compare its title, `draft`, `prerelease`, `target_commitish` and notes with
   the plan:

   ```sh
   jq .release plan.json | gh api REPO/releases --method POST --input - > draft.json
   ```

   `ID` in the next steps is its `id`.
5. Upload both files. The draft must then list exactly those two, each with GitHub's digest equal to
   the built file's:

   ```sh
   gh release upload VERSION FILE FILE.sha256 --repo viell-dev/slop-calc-sheet-manager
   gh api REPO/releases/ID/assets --jq '.[] | [.name, .digest] | @tsv'
   ```

6. Publish with the workflow's final call; `make_latest` is `false` for a prerelease, and for a
   stable release while a newer one is published, and otherwise `true`. The release event then runs
   **Pages**:

   ```sh
   gh api REPO/releases/ID --method PATCH -F draft=false -f make_latest=false
   ```

If publication succeeded but Pages failed, rerun **Pages** on `main`; do not republish. A Pages
deployment can also report success without being served, so check the live feeds, `releases.json`
and the guide's notice; if they stay old for more than a few minutes, rerun **Pages** on `main`.

The tag/draft/upload/publish sequence has mock coverage; each actual publication still needs the
live verification above. Keep this recovery procedure open during publication. If the reserved
tag or draft content is uncertain, abandon it and use a higher version.

## Feed storage and safeguards

GitHub Releases are the source of truth, rather than release-bot commits to protected `main`.
**Pages** downloads each published release's versioned OXT and checksum, verifies them,
and reads its identifier, version, and minimum LibreOffice version from the packaged metadata.
It ignores drafts and refuses missing assets or mismatched tags/checksums. Published releases
with noncanonical version tags also stop generation; this repository reserves GitHub Releases
for extension builds, so unrelated manual releases must not silently disappear from its feeds.
This retains each build's actual compatibility floor even after the source metadata changes.

Both feeds are Atom documents whose entries contain descriptions in
`http://openoffice.org/extensions/update/2006`. Entries have the extension identifier, version,
`lo:LibreOffice-minimal-version`, versioned release-asset URL, and release-notes URL. All eligible
builds are retained in descending version order. LibreOffice's extension-specific lookup takes
the first matching description, so newest-first order matters. An empty feed advertises nothing
before the first release. The stable feed excludes prereleases, including from its timestamp,
so publishing a candidate does not change it.

The site also contains `releases.json`, the history used by the last deployment. Each record
keeps the OXT's SHA-256 alongside its release metadata. Generation and release planning compare
the downloaded OXT against both its sidecar and the deployed digest, so replacing both assets
still fails. History validation also refuses removal, reclassification, changed metadata,
or duplicate versions. Publication timestamps need not follow version order, so finishing an
older draft cannot block future feeds. History requests bypass cached URLs. A missing site
(HTTP 404) permits bootstrap only before any numeric version tag exists; afterwards it stops
deployment so missing history cannot hide a regression. Other fetch failures also stop deployment.
Do not delete the Pages site or its history; restore the last deployed history if it goes missing.
Generation and deployment share the `update-feeds` concurrency lock, so queued runs read fresh
release data. Both the release workflow's caller job and the standalone Pages workflow hold it
across the complete build and deployment; locking deployment alone would allow stale builds.

For the digest migration, records from the older schema retain their metadata and gain the
SHA-256 reconstructed by building each protected tag from 0.0.2 through 0.0.10 with its own
`tools/build.py`. Those receipts are pinned in `tools/github_release.py` and were checked against
the published assets ([#193](https://github.com/viell-dev/slop-calc-sheet-manager/issues/193)).
They remain a second anchor: a deployed digest for one of those versions must also equal its
receipt. A missing digest without a migration receipt stops generation. Recover the last deployed
digest-bearing history, or verify a legacy digest from independent evidence before adding a
receipt. If a package digest changes, investigate and recover the original verified bytes.
The initial deployment of a newly published version records the bytes it verifies at that time.
Publication has already compared GitHub's digests of the uploaded assets with the built files, so
only a replacement between publication and that first deployment could be recorded; the live
asset check after publication covers that window.

The same deployment serves the user guide.

- **Building.** **Pages** builds the guide with VitePress from `main`. It passes the guide the
  release history it has just generated, so that the guide's notice names the latest release and
  instructions unavailable in that baseline retain their **Unreleased** markers. A newer test
  build does not remove markers while an older stable build is the baseline.
- **Combining.** Pages then copies the guide into the generated site, and refuses to replace any
  file there: the guide may not write `releases.json` or anything under `updates/`.
- **Pull requests.** CI's **Documentation** job builds and combines the guide on every pull
  request, against empty feeds generated offline (`pages --offline`), so the live release history
  cannot block an unrelated pull request. Pages checks the live history when it deploys.
- **Recording the deployment.** The notice at the top of each page, and the run's summary, name
  the commit the site was built from.
- **One workflow.** No other workflow deploys Pages, so a guide deployment and a feed update
  cannot overwrite each other.
- **Documentation corrections.** Use an ordinary documentation pull request to `main`, run
  `npm run docs:build` and `python tools/check_release_page.py`, then let Pages redeploy on merge.
  Keep markers for unavailable behaviour. No software version bump, publication, or tag move is
  needed. Verify the correction and the documentation commit in the deployed notice.

GitHub Pages must use **GitHub Actions** as its source. Set the `github-pages` environment's custom
deployment policies to branch `main` and tags `[0-9]*`, so manual release events can deploy too.
Other branches and PR refs cannot deploy. Pages uses tooling from `main`. A push to `main`, a
manual dispatch, and a daily schedule at 03:23 UTC can rebuild the feeds and the guide. None of
these publishes a build: they only regenerate feeds from releases already published. The release
workflow calls it directly because events created with `GITHUB_TOKEN` do not trigger another
workflow's `release` event. The event trigger also handles a manually completed draft.

## Verification boundary

Unit tests check numeric ordering, the suffix trap, stage titles and their refused stage/target
combinations, the workflow's stage input, existing-version refusal,
changelog boundaries, feed XML, stable-feed immutability, empty feeds, and history regression
refusal, including digest migration and a simultaneous OXT and sidecar replacement. The normal
Linux, Windows and Intel macOS integration lanes also run `test_updates.py`:
an older installed build's identifier is used to query generated feeds served on a loopback HTTP
server.
LibreOffice's `UpdateInformationProvider` returns the expected descriptions in newest-first
order; temporary candidate OXTs pass or fail LibreOffice's real `XPackage.checkDependencies`
according to their minimum-version dependency. No public network or normal profile is used.

There is no public UNO method for the Extension Manager's enabled/disabled update list. The
provider parses descriptions without evaluating dependencies; the UI's
[`prepareUpdateData`](https://github.com/LibreOffice/core/blob/libreoffice-26.8.1.1/desktop/source/deployment/gui/dp_gui_updatedialog.cxx)
performs that step inside a modal VCL dialog. `tests/ui/update_dialog.py` drives those real dialogs
with XTEST in the private painted Linux lab. It checks empty, same-version, older, compatible and
incompatible feeds, the disabled candidate's dependency reason, the actual OXT download and
successful installation, then restarts the same profile and verifies the new version, complete
installed payload and deck.
Screenshots, accessibility trees, HTTP requests and both office lifecycles are retained as CI
artifacts. This runs after the UI suite in each routine and full-sweep Linux UI job.

The dialog check uses **gen** because its public UNO accessibility tree exposes the deployment
dialogs; GTK's native weld manager is absent from Toolkit top windows in this lab. Its loopback
feed uses HTTPS, with a certificate that only the test image trusts: LibreOffice 26.8.3 refuses
plain HTTP there ([#344](https://github.com/viell-dev/slop-calc-sheet-manager/issues/344)). It invokes
the selected extension's **Check for Updates** context command, which uses the same update
queue without checking bundled extensions against external services. The fixture keeps the full
built package payload and changes only its version, minimum and loopback update URL. Production
packages retain the stable feed, checked separately by integration tests. GTK-specific dialog
presentation, Windows GUI updates, automatic scheduling, and public HTTPS and redirect behavior are
outside this loopback check. The release workflow verifies public asset checksums and packaged
metadata; the live LibreOffice provider and installation of downloaded public bytes need the
[post-publication live update check](#publish). That check exercises the actual provider,
versioned URLs, same-profile installation and panel factory, without driving the dialog.
[Issue #57](https://github.com/viell-dev/slop-calc-sheet-manager/issues/57) records this boundary.

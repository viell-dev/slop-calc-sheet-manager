<script setup>
import ReleaseDownloads from "../.vitepress/theme/ReleaseDownloads.vue";
</script>

# Releases and test builds

Every published build has a [GitHub release](https://github.com/viell-dev/slop-calc-sheet-manager/releases)
with release notes, an `.oxt` manual-install package, and its `.oxt.sha256` checksum. This includes
test builds marked **Pre-release**, as well as stable releases. GitHub's automatic source
archives are for developers; install the OXT asset in LibreOffice.

## Stable releases

Use a stable release for ordinary work. LibreOffice's **Check for Updates** offers newer stable
versions that meet its compatibility requirements. See [Install, update, and remove](./install.md)
for installation and checksum instructions.

Stable releases are also listed in the
[LibreOffice Extensions directory](https://extensions.libreoffice.org/en/extensions/show/99764),
with the same package. A release is added there after its GitHub release, so the list below can be
newer. Test builds are never listed there.

<ReleaseDownloads :prerelease="false" />

## Test builds

Download and install test builds' OXT packages manually. Installing one keeps the stable update
feed: it will offer a newer final release, but does not offer later test builds. An
extension-directory listing is not needed to install these GitHub assets.

Every test build is marked **Pre-release**, and its GitHub release title names its stage:

- **Alpha**, such as `0.0.6 alpha`: features and workflows are still changing.
- **Beta**, such as `0.1.0 beta (0.0.7)`: the features planned for the named release, here 0.1.0,
  are complete, and work has turned to fixes and polish.
- **Release candidate**, such as `0.1.0 rc (0.0.9)`: the build intended to become that release,
  changed only in its version number unless another candidate follows.

The number in brackets is the build's own version, the one LibreOffice shows. Builds 0.0.2 to
0.0.4 were titled `0.1.0 test build (0.0.2)` and so on, before stages were named; they are alpha
builds.

<ReleaseDownloads :prerelease="true" />

## Version numbers

Sheet Manager uses three numeric components, but **does not use full Semantic Versioning**.
LibreOffice compares the installed extension's version itself. It considers `0.1.0-beta.1` and
`0.1.0-rc.1` newer than `0.1.0`, whereas SemVer places them below it. The final release would not
be offered as an update to those test builds; manually installing it would be shown as a downgrade.
This is a host-application constraint, independent of GitHub and the extension directory.

We keep the same version in the OXT, Git tag, release and asset names. Test builds use increasing
numbers, with their status recorded by GitHub's **Pre-release** flag and their stage by the
release title. Alpha builds have no implied final target; beta builds and release candidates
name theirs. A stable version must exceed all preceding builds.
No patch numbers are reserved for testing. For example:

| GitHub release title | OXT version and Git tag | Build type |
| --- | --- | --- |
| 0.0.6 alpha | `0.0.6` | Pre-release: alpha |
| 0.1.0 beta (0.0.7) | `0.0.7` | Pre-release: beta for 0.1.0 |
| 0.1.0 beta (0.0.8) | `0.0.8` | Pre-release: a later beta for 0.1.0 |
| 0.1.0 rc (0.0.9) | `0.0.9` | Pre-release: release candidate for 0.1.0 |
| 0.1.0 | `0.1.0` | Stable, only once ready |

These are examples; the download lists above show what is actually published. A stable series
can continue through `0.1.89`, `0.1.90`, `0.1.91`, and higher. A test build is identified by its
explicit flag, never by a magic number. If a test build uses the next number, a later stable fix
takes the following unused number; versions keep increasing across both channels. Before 1.0,
feature releases may change compatibility.

Using SemVer tags with different numeric versions inside the OXT is possible, but would require
a separate mapping and leave two version numbers to identify the same build. We keep one version
instead. [The maintainer policy](https://github.com/viell-dev/slop-calc-sheet-manager/blob/main/RELEASING.md#versions-and-titles)
links the native comparison code and defines numbering, validation and recovery.

## Machine update feeds

The [stable XML feed](https://viell-dev.github.io/slop-calc-sheet-manager/updates/stable.xml) is
for LibreOffice's update mechanism. The
[all-builds XML feed](https://viell-dev.github.io/slop-calc-sheet-manager/updates/prerelease.xml)
also contains test builds. These are machine-readable metadata; use the download lists above
or GitHub Releases to choose and install a package.

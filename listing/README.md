# Directory listing

Text and images for Sheet Manager's entry on
[extensions.libreoffice.org](https://extensions.libreoffice.org/), which the owner edits and submits
with their own account. The [entry](https://extensions.libreoffice.org/en/extensions/show/99764)
was published in English with 0.1.0
([#339](https://github.com/viell-dev/slop-calc-sheet-manager/issues/339)). The title, the short
summary and the description can be translated later.

| Field | Value |
| --- | --- |
| Title | Sheet Manager |
| Short summary | List, find, select and rearrange a Calc workbook's sheets from the sidebar. |
| Project logo | None |
| Matching tags | Calc, Extensions, Spreadsheets |
| Description | [description.html](description.html), pasted with the editor's source-code button |
| Homepage | https://viell-dev.github.io/slop-calc-sheet-manager/ |
| Source repository | https://github.com/viell-dev/slop-calc-sheet-manager |
| Screenshots | The four images here, in order |

The screenshots show a synthetic workbook in the 0.0.11 package, with LibreOffice 26.8.3.1 and gtk3
under Xvfb, cropped to the window. Retake them when the interface changes, and check the description
against the [README](../README.md) and the user guide before each submission.

## Releases

Each stable release is added to the entry with **Add Extension Release** after its GitHub release
is published. Prereleases are never added. The maintainer who publishes the release asks the owner
in a `Needs: Owner` issue, with this table's values filled in for that release. The form had these
fields for 0.1.0:

| Field | Value |
| --- | --- |
| Version/Title of the release | The version, such as `0.1.0` |
| Short summary of the release | One sentence, such as "First stable release." |
| Release Notes/Version History/Description of the release | The changes from the release's changelog section, without its paragraphs about testing, updates and requirements. A rich-text editor |
| Extension download | The release's OXT, uploaded. The form takes a file, not a link |
| License of the extension | MPL |
| Platform compatibility | Linux, Windows and macOS |
| Minimum version the Extension is compatible with (including) | The year and month part of `LibreOffice-minimal-version` in `extension/description.xml`: `26.2` for 26.2.1 |
| Maximum version the Extension is compatible with (including) | Up to the latest |

The first three fields are translatable, like the entry's title and descriptions.

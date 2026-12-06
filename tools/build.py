"""Build a deterministic OXT using only the standard library."""

import argparse
import hashlib
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

try:
    from .catalogues import Language, compile_mo, reviewed_languages, surface_pairs
    from .release_data import version_parts
except ImportError:  # Direct invocation: python tools/build.py.
    from catalogues import Language, compile_mo, reviewed_languages, surface_pairs
    from release_data import version_parts

ROOT = Path(__file__).resolve().parents[1]

# Explicit inputs prevent accidentally publishing local files, caches, or development tools.
EXTENSION_FILES = (
    "META-INF/manifest.xml",
    "description.xml",
    "description-en.txt",
    "Factories.xcu",
    "Sidebar.xcu",
    "icons/deck.svg",
    "help/en/dev.viell.sheetmanager/index.xhp",
    "registration.py",
    "sheet-manager.components",
)
PACKAGE_FILES = (
    "__init__.py",
    "i18n.py",
    "keys.py",
    "rename.py",
    "refresh_schedule.py",
    "reorder.py",
    "selection.py",
    "sheet_list.py",
    "structure.py",
    "theme.py",
    "uno_calc.py",
    "uno_keys.py",
    "uno_list.py",
    "uno_menu.py",
    "uno_moves.py",
    "uno_status.py",
    "uno_theme.py",
    "uno_panel.py",
    "uno_rename.py",
    "uno_rename_dialog.py",
    "uno_reorder.py",
    "uno_rows.py",
    "uno_show.py",
    "uno_structure.py",
    "uno_tabs.py",
)
DESCRIPTION_NS = "{http://openoffice.org/extensions/description/2006}"
OOR_NS = "{http://openoffice.org/2001/registry}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
XLINK_NS = "{http://www.w3.org/1999/xlink}"
XLINK_HREF = f"{XLINK_NS}href"


def version(root: Path = ROOT) -> str:
    node = ET.parse(root / "extension/description.xml").find(f"{DESCRIPTION_NS}version")
    if node is None:
        raise ValueError("description.xml must contain a three-part version")
    version_parts(node.attrib["value"])
    return node.attrib["value"]


def localized_metadata(members: dict[str, bytes], languages: dict[str, Language]) -> None:
    """Insert siblings beside the English values without reserializing either XML document."""

    def insert(filename: str, pattern: str, template: str) -> None:
        def entries(match: re.Match[str]) -> str:
            original = match.group()
            english = ET.fromstring(original).text
            if not english:
                raise ValueError(f"Missing English source label in {filename}")
            return original + "".join(
                template.format(locale=locale, label=escape(lang.messages[english]))
                for locale, lang in languages.items()
                if english in lang.messages
            )

        text = members[filename].decode()
        members[filename] = re.sub(pattern, entries, text).encode()

    insert(
        "description.xml", r'<name lang="en">[^<]+</name>', '<name lang="{locale}">{label}</name>'
    )
    # xml:lang is predefined and needs no declaration on a standalone value.
    insert(
        "Sidebar.xcu",
        r'<value xml:lang="en-US">[^<]+</value>',
        '<value xml:lang="{locale}">{label}</value>',
    )
    descriptions = "".join(
        f'<src lang="{locale}" xlink:href="description-{locale}.txt"/>'
        for locale, lang in languages.items()
        if f"description-{locale}.txt" in lang.files
    )
    if descriptions:
        members["description.xml"] = members["description.xml"].replace(
            b"</extension-description>", descriptions.encode() + b"</extension-description>"
        )


def build(output: Path, root: Path = ROOT, *, translation_preview: bool = False) -> Path:
    members = {
        name: (root / "extension" / name).read_text(encoding="utf-8").encode()
        for name in EXTENSION_FILES
    }
    languages = reviewed_languages(root, preview=translation_preview)
    for locale, lang in languages.items():
        if lang.messages:
            members[f"pythonpath/sheet_manager/locale/{locale.lower()}.mo"] = compile_mo(
                lang.messages
            )
        members.update(lang.files)
        if any(name.startswith(f"help/{locale}/") for name in lang.files):
            # LibreOffice selects one Help database for the locale before looking up its topic.
            # Keep each English topic available in that database while its translation is pending.
            for source, target in surface_pairs(root, locale):
                if source.startswith("help/en/") and source in members:
                    members.setdefault(target, members[source])
    if any(lang.included for lang in languages.values()):
        localized_metadata(members, languages)
    for name in PACKAGE_FILES:
        members[f"pythonpath/sheet_manager/{name}"] = (
            (root / "src/sheet_manager" / name).read_text(encoding="utf-8").encode("utf-8")
        )
    members["LICENSE.txt"] = (root / "LICENSE").read_text(encoding="utf-8").encode("utf-8")
    output.mkdir(parents=True, exist_ok=True)
    suffix = "-translation-preview" if translation_preview else ""
    package = output / f"sheet-manager-{version(root)}{suffix}.oxt"
    # Stored members avoid zlib-version differences between platforms and Python releases.
    with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, content in sorted(members.items()):
            info = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content)
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    package.with_suffix(".oxt.sha256").write_text(
        f"{digest}  {package.name}\n", encoding="ascii", newline="\n"
    )
    return package


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--translation-preview",
        action="store_true",
        help="include languages awaiting review in a test package",
    )
    args = parser.parse_args()
    print(build(args.output, translation_preview=args.translation_preview))

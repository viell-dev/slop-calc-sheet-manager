"""Build a deterministic OXT using only the standard library."""

import argparse
import hashlib
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

try:
    from .catalogues import compile_mo, included_locales, localized_files, read_po
    from .release_data import version_parts
except ImportError:  # Direct invocation: python tools/build.py.
    from catalogues import compile_mo, included_locales, localized_files, read_po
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


def localized_metadata(members: dict[str, bytes], catalogues: dict[str, dict[str, str]]) -> None:
    description = ET.fromstring(members["description.xml"])
    display = description.find(f"{DESCRIPTION_NS}display-name")
    descriptions = description.find(f"{DESCRIPTION_NS}extension-description")
    if display is None or descriptions is None or not len(display) or not display[0].text:
        raise ValueError("Missing English extension metadata")
    name = display[0].text
    sidebar = ET.fromstring(members["Sidebar.xcu"])
    for locale, messages in catalogues.items():
        title = messages.get(name) or name
        ET.SubElement(display, f"{DESCRIPTION_NS}name", {"lang": locale}).text = title
        ET.SubElement(
            descriptions,
            f"{DESCRIPTION_NS}src",
            {"lang": locale, XLINK_HREF: localized_files(locale)[0]},
        )
        for prop in sidebar.iter("prop"):
            english = prop.find(f"value[@{XML_LANG}='en-US']")
            if english is not None and english.text:
                ET.SubElement(prop, "value", {XML_LANG: locale}).text = (
                    messages.get(english.text) or english.text
                )
    for prefix, namespace in (
        ("", DESCRIPTION_NS),
        ("xlink", XLINK_NS),
        ("lo", "{http://libreoffice.org/extensions/description/2011}"),
        ("oor", OOR_NS),
    ):
        ET.register_namespace(prefix, namespace[1:-1])
    # The XCU uses xs:string QName values. ElementTree cannot infer their prefix declaration.
    sidebar.set("xmlns:xs", "http://www.w3.org/2001/XMLSchema")
    for filename, tree in (("description.xml", description), ("Sidebar.xcu", sidebar)):
        ET.indent(tree, space="  ")
        members[filename] = ET.tostring(tree, encoding="utf-8", xml_declaration=True) + b"\n"


def build(output: Path, root: Path = ROOT, *, translation_preview: bool = False) -> Path:
    members = {
        name: (root / "extension" / name).read_text(encoding="utf-8").encode()
        for name in EXTENSION_FILES
    }
    catalogues: dict[str, dict[str, str]] = {}
    for locale in included_locales(root, preview=translation_preview):
        messages = read_po(root / f"locale/{locale}.po")
        catalogues[locale] = messages
        members[f"pythonpath/sheet_manager/locale/{locale}.mo"] = compile_mo(messages)
        for name in localized_files(locale):
            members[name] = (root / "extension" / name).read_text(encoding="utf-8").encode()
    if catalogues:
        localized_metadata(members, catalogues)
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

"""Check the English fallback, catalogue coverage and reviewed-package boundary."""

import ast
import json
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path
from string import Formatter

import pytest

from sheet_manager import i18n
from tools.build import DESCRIPTION_NS, OOR_NS, ROOT, XLINK_HREF, XML_LANG, build
from tools.catalogues import HELP_TOPIC, compile_mo, read_po, review_digest


def messages_in_source() -> set[str]:
    messages: set[str] = set()
    for path in (ROOT / "src/sheet_manager").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id != "tr":
                    continue
                argument = node.args[0]
                assert isinstance(argument, ast.Constant) and isinstance(argument.value, str), (
                    f"{path.name}:{node.lineno}: tr() needs a literal English source"
                )
                messages.add(argument.value)
    return messages


def fields(text: str) -> Counter[tuple[str, str | None, str | None]]:
    return Counter(
        (name, spec, conversion)
        for _, name, spec, conversion in Formatter().parse(text)
        if name is not None
    )


def test_registered_catalogues_cover_literal_messages_and_keep_format_fields() -> None:
    sources = messages_in_source()
    sidebar = ET.parse(ROOT / "extension/Sidebar.xcu")
    description = ET.parse(ROOT / "extension/description.xml")
    nodes = sidebar.findall(f".//value[@{XML_LANG}='en-US']")
    nodes += description.findall(f"{DESCRIPTION_NS}display-name/{DESCRIPTION_NS}name")
    sources.update(node.text for node in nodes if node.text)
    for path in sorted((ROOT / "locale").glob("*.po")):
        catalogue = read_po(path)
        keys = catalogue.keys() - {""}
        assert keys == sources, (path, sources - keys, keys - sources)
        for source in sources:
            assert fields(catalogue[source] or source) == fields(source), (path, source)


def test_rename_dialog_mnemonics_are_distinct() -> None:
    labels = (
        "~Find:",
        "Re~place with:",
        "Replace ~All",
        "~Sheets:",
        "~New name:",
        "R~eset All",
        "~Rename",
        "Cancel",
    )
    for path in (ROOT / "locale").glob("*.po"):
        catalogue = read_po(path)
        keys: list[str] = []
        for label in labels:
            markers = re.findall(r"~([^~])", catalogue[label] or label)
            assert len(markers) <= 1
            if "~" in label:
                assert markers, (path, label)
            keys.extend(key.casefold() for key in markers)
        assert len(keys) == len(set(keys)), (path, keys)


def test_gettext_prefers_region_then_language_then_english(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    header = {"": "Content-Type: text/plain; charset=UTF-8\n"}
    (tmp_path / "sv.mo").write_bytes(
        compile_mo({**header, "Sheet Manager": "Bladhanteraren", "Sheets": "Blad", "Top": ""})
    )
    (tmp_path / "sv-fi.mo").write_bytes(compile_mo({**header, "Sheet Manager": "Bladverktyget"}))
    monkeypatch.setattr(i18n, "_translation", i18n.translations("sv_FI", tmp_path))
    assert i18n.tr("Sheet Manager") == "Bladverktyget"
    assert i18n.tr("Sheets") == "Blad"
    assert i18n.tr("Top") == "Top"
    assert i18n.tr("Missing message") == "Missing message"
    assert i18n.translations("sv-SE", tmp_path).gettext("Sheets") == "Blad"
    for locale in ("", "en-US", "de-DE", "../sv"):
        assert i18n.translations(locale, tmp_path).gettext("Sheets") == "Sheets"


def test_preview_is_reproducible_and_localizes_all_packaged_surfaces(tmp_path: Path) -> None:
    first = build(tmp_path / "first", translation_preview=True)
    second = build(tmp_path / "second", translation_preview=True)
    assert first.read_bytes() == second.read_bytes()
    assert first.name.endswith("-translation-preview.oxt")
    with zipfile.ZipFile(first) as archive:
        sidebar = ET.fromstring(archive.read("Sidebar.xcu"))
        for title in sidebar.findall(f".//prop[@{OOR_NS}name='Title']"):
            assert {value.attrib[XML_LANG]: value.text for value in title} == {
                "en-US": "Sheet Manager",
                "sv": "Bladhanteraren",
            }
        description = ET.fromstring(archive.read("description.xml"))
        assert (
            description.findtext(f"{DESCRIPTION_NS}display-name/{DESCRIPTION_NS}name[@lang='sv']")
            == "Bladhanteraren"
        )
        src = description.find(
            f"{DESCRIPTION_NS}extension-description/{DESCRIPTION_NS}src[@lang='sv']"
        )
        assert src is not None and src.attrib[XLINK_HREF] == "description-sv.txt"
        assert "blad" in archive.read(src.attrib[XLINK_HREF]).decode()
        en_help = ET.fromstring(archive.read(f"help/en/{HELP_TOPIC}"))
        sv_help = ET.fromstring(archive.read(f"help/sv/{HELP_TOPIC}"))
        assert en_help.findtext("meta/topic/filename") == sv_help.findtext("meta/topic/filename")
        assert [node.attrib["branch"] for node in en_help.findall(".//bookmark")] == [
            node.attrib["branch"] for node in sv_help.findall(".//bookmark")
        ]
        for sv_node, en_node in zip(sv_help.iter(), en_help.iter(), strict=True):
            assert sv_node.tag == en_node.tag
            assert {key: value for key, value in sv_node.attrib.items() if key != "xml-lang"} == {
                key: value for key, value in en_node.attrib.items() if key != "xml-lang"
            }
            if "xml-lang" in en_node.attrib:
                assert sv_node.attrib["xml-lang"] == "sv"
        catalogue = archive.read("pythonpath/sheet_manager/locale/sv.mo")
    (tmp_path / "sv.mo").write_bytes(catalogue)
    translated = i18n.translations("sv-SE", tmp_path)
    for english, swedish in read_po(ROOT / "locale/sv.po").items():
        if english:
            assert translated.gettext(english) == (swedish or english)


def test_release_only_packages_reviewed_text(tmp_path: Path) -> None:
    root = tmp_path / "input"
    root.mkdir()
    for directory in ("extension", "locale", "src"):
        shutil.copytree(ROOT / directory, root / directory)
    shutil.copyfile(ROOT / "LICENSE", root / "LICENSE")
    approvals = root / "locale/reviewed.json"
    approvals.write_text('{"sv": null}\n', encoding="utf-8")
    unreviewed = build(tmp_path / "unreviewed", root)
    approvals.write_text(json.dumps({"sv": review_digest(root, "sv")}), encoding="utf-8")
    reviewed = build(tmp_path / "reviewed", root)
    with zipfile.ZipFile(reviewed) as archive:
        assert "pythonpath/sheet_manager/locale/sv.mo" in archive.namelist()
        assert "description-sv.txt" in archive.namelist()
        assert f"help/sv/{HELP_TOPIC}" in archive.namelist()
    for file in ("locale/sv.po", "extension/description-sv.txt", f"extension/help/sv/{HELP_TOPIC}"):
        source = root / file
        original = source.read_bytes()
        source.write_bytes(original + b"\n")
        assert build(tmp_path / "stale", root).read_bytes() == unreviewed.read_bytes()
        source.write_bytes(original)
    with zipfile.ZipFile(unreviewed) as archive:
        assert all(
            "/sv" not in name and "description-sv" not in name for name in archive.namelist()
        )
        assert b'lang="sv"' not in archive.read("Sidebar.xcu")
        assert b'lang="sv"' not in archive.read("description.xml")

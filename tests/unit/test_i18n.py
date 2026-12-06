"""Check the English fallback, catalogue coverage and reviewed-package boundary."""

import ast
import io
import json
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from gettext import GNUTranslations
from itertools import combinations
from pathlib import Path
from string import Formatter

import pytest

from sheet_manager import i18n
from tools import build as builder
from tools.build import DESCRIPTION_NS, OOR_NS, ROOT, XLINK_HREF, XML_LANG, build
from tools.catalogues import HELP_TOPIC, compile_mo, read_po, review_key, reviewed_languages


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


def test_rename_dialog_mnemonics_are_distinct_with_fallback() -> None:
    dialog = ROOT / "src/sheet_manager/uno_rename_dialog.py"
    labels: dict[str, tuple[str, bool]] = {}
    for node in ast.walk(ast.parse(dialog.read_text(encoding="utf-8"))):
        if not (
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "add"
        ):
            continue
        for keyword in node.keywords:
            if keyword.arg != "Label":
                continue
            name, label = node.args[1], keyword.value
            assert isinstance(name, ast.Constant) and isinstance(name.value, str)
            translated = isinstance(label, ast.Call)
            if isinstance(label, ast.Call):
                assert isinstance(label.func, ast.Name) and label.func.id == "tr"
                label = label.args[0]
            assert isinstance(label, ast.Constant) and isinstance(label.value, str)
            labels[name.value] = label.value, translated

    def markers(label: str) -> tuple[str, ...]:
        return tuple(key.casefold() for key in re.findall(r"~~|~([^~])", label) if key)

    assert any(markers(source) for source, _ in labels.values()), dialog
    for path in (ROOT / "locale").glob("*.po"):
        catalogue = read_po(path)
        keys: dict[str, set[str]] = {}
        for name, (source, translated) in labels.items():
            english = markers(source)
            localized = markers((catalogue[source] or source) if translated else source)
            assert len(localized) == len(english) <= 1, (path, name, source)
            keys[name] = set(english + localized)

        # Any two controls may independently be reviewed or fall back to English.
        collisions = [
            (first, second, first_keys & second_keys)
            for (first, first_keys), (second, second_keys) in combinations(keys.items(), 2)
            if first_keys & second_keys
        ]
        assert not collisions, (path, collisions)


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
    swedish = i18n.translations("sv-SE", tmp_path)
    assert swedish.gettext("Sheets") == "Blad"
    assert i18n.translations("SV_se", tmp_path) is swedish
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


COMMENT = "https://github.com/example/project/issues/1#issuecomment-2"


def test_release_only_packages_reviewed_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "input"
    root.mkdir()
    for directory in ("extension", "locale", "src"):
        shutil.copytree(ROOT / directory, root / directory)
    shutil.copyfile(ROOT / "LICENSE", root / "LICENSE")
    approvals = root / "locale/reviewed.json"
    catalogue_path = root / "locale/sv.po"
    catalogue = read_po(catalogue_path)
    stable = "Sheet Manager"
    changed_source = "Sheets"
    changed_translation = "Cancel"
    removed = "Top"
    keys = {
        review_key("message", "", english, catalogue[english]): COMMENT
        for english in (stable, changed_source, changed_translation, removed)
    }
    surfaces = {
        "description-en.txt": "description-sv.txt",
        f"help/en/{HELP_TOPIC}": f"help/sv/{HELP_TOPIC}",
    }
    for source, target in surfaces.items():
        english = (root / "extension" / source).read_text(encoding="utf-8")
        translated = (root / "extension" / target).read_text(encoding="utf-8")
        keys[review_key("surface", source, english, translated)] = COMMENT
    additional_help = "help/en/dev.viell.sheetmanager/another.xhp"
    english_topic = (root / f"extension/help/en/{HELP_TOPIC}").read_text(encoding="utf-8")
    (root / "extension" / additional_help).write_text(
        english_topic.replace("index.xhp", "another.xhp"), encoding="utf-8"
    )
    monkeypatch.setattr(builder, "EXTENSION_FILES", (*builder.EXTENSION_FILES, additional_help))
    approvals.write_text(json.dumps({"sv": keys}), encoding="utf-8")
    released = build(tmp_path / "reviewed", root)
    with zipfile.ZipFile(released) as archive:
        assert set(surfaces.values()) <= set(archive.namelist())
        assert archive.read(additional_help.replace("/en/", "/sv/")) == archive.read(
            additional_help
        )
        assert b'<name lang="sv">Bladhanteraren</name>' in archive.read("description.xml")
        assert b'<value xml:lang="sv">Bladhanteraren</value>' in archive.read("Sidebar.xcu")
        assert b'<src lang="sv"' in archive.read("description.xml")

    # Retain old approvals while editing the messages and English backing surfaces.
    header, blocks = catalogue_path.read_text(encoding="utf-8").split("\n\n", 1)
    retained = [
        block
        for block in blocks.strip().split("\n\n")
        if f'msgid "{removed}"' not in block.splitlines()
    ]
    catalogue_path.write_text(
        header
        + "\n\n"
        + "\n\n".join(retained)
        .replace('msgid "Sheets"\nmsgstr "Blad"', 'msgid "Workbook sheets"\nmsgstr "Blad"')
        .replace('msgstr "Avbryt"', 'msgstr "Avsluta"')
        + '\n\nmsgid "New message"\nmsgstr ""\n',
        encoding="utf-8",
    )
    for source in surfaces:
        path = root / "extension" / source
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    partial = build(tmp_path / "partial", root)
    with zipfile.ZipFile(partial) as archive:
        assert set(surfaces.values()).isdisjoint(archive.namelist())
        assert b'<name lang="sv">Bladhanteraren</name>' in archive.read("description.xml")
        assert b'<src lang="sv"' not in archive.read("description.xml")
        assert b'<value xml:lang="sv">Bladhanteraren</value>' in archive.read("Sidebar.xcu")
        translations = GNUTranslations(
            io.BytesIO(archive.read("pythonpath/sheet_manager/locale/sv.mo"))
        )
        assert translations.gettext(stable) == "Bladhanteraren"
        for text in (
            removed,
            changed_source,
            "Workbook sheets",
            changed_translation,
            "New message",
        ):
            assert translations.gettext(text) == text
    language = reviewed_languages(root)["sv"]
    assert language.pending_surfaces == 3
    assert language.pending_messages == len(catalogue) - 2


def test_incomplete_po_entry_names_its_file(tmp_path: Path) -> None:
    path = tmp_path / "incomplete.po"
    path.write_text('msgid "No translation field"\n', encoding="utf-8")
    with pytest.raises(ValueError, match=r"incomplete\.po: each entry needs msgid and msgstr"):
        read_po(path)

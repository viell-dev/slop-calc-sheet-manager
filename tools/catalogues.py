"""Read singular UTF-8 PO messages, verify review fingerprints, and compile GNU MO files."""

import hashlib
import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import cast

HELP_TOPIC = "dev.viell.sheetmanager/index.xhp"


def read_po(path: Path) -> dict[str, str]:
    messages: dict[str, str] = {}
    blocks = re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip())
    for block in blocks:
        fields: dict[str, str] = {}
        field = ""
        for line in block.splitlines():
            if line.startswith("#"):
                if line.startswith("#,") and "fuzzy" in (
                    flag.strip() for flag in line[2:].split(",")
                ):
                    raise ValueError(f"{path}: clear the fuzzy flag after checking this entry")
                continue
            if line.startswith(("msgid ", "msgstr ")):
                field, line = line.split(" ", 1)
                if field in fields:
                    raise ValueError(f"{path}: separate entries with a blank line")
                fields[field] = ""
            if not field or not line.startswith('"'):
                raise ValueError(f"{path}: expected a singular PO entry, got {line!r}")
            fields[field] += cast(str, json.loads(line))
        if not fields:
            continue
        if fields.keys() != {"msgid", "msgstr"}:
            raise ValueError(f"{path}: each entry needs msgid and msgstr")
        source, translated = fields["msgid"], fields["msgstr"]
        if source in messages or "\x00" in source or "\x00" in translated:
            raise ValueError(f"{path}: invalid or duplicate message {source!r}")
        messages[source] = translated
    return messages


def compile_mo(messages: dict[str, str]) -> bytes:
    """Encode the sorted original and translated strings in the GNU MO revision 0 layout."""
    pairs = sorted(
        (source.encode(), target.encode()) for source, target in messages.items() if target
    )
    count = len(pairs)
    offset = 28 + 16 * count
    tables = bytearray()
    strings = bytearray()
    for column in (0, 1):
        for pair in pairs:
            value = pair[column]
            tables.extend(struct.pack("<2I", len(value), offset + len(strings)))
            strings.extend(value + b"\0")
    return struct.pack("<7I", 0x950412DE, 0, count, 28, 28 + 8 * count, 0, 0) + tables + strings


def review_key(kind: str, name: str, english: str, translated: str) -> str:
    """Identify the exact pair the reviewer saw, scoped to a message or named surface."""
    content = json.dumps([kind, name, english, translated], ensure_ascii=False).encode()
    return hashlib.sha256(content).hexdigest()


def surface_pairs(root: Path, locale: str) -> list[tuple[str, str]]:
    extension = root / "extension"
    english_help = extension / "help/en"
    return [
        ("description-en.txt", f"description-{locale}.txt"),
        *(
            (
                path.relative_to(extension).as_posix(),
                f"help/{locale}/{path.relative_to(english_help).as_posix()}",
            )
            for path in sorted(english_help.rglob("*.xhp"))
        ),
    ]


@dataclass(frozen=True)
class ReviewEntry:
    kind: str
    source: str
    target: str
    english: str
    translated: str

    @property
    def key(self) -> str:
        return review_key(self.kind, self.source, self.english, self.translated)


def review_entries(root: Path, locale: str, catalogue: dict[str, str]) -> list[ReviewEntry]:
    entries = [
        ReviewEntry("message", "", "", english, translated)
        for english, translated in catalogue.items()
        if english
    ]
    for source, target in surface_pairs(root, locale):
        path = root / "extension" / target
        english = (root / "extension" / source).read_text(encoding="utf-8")
        translated = path.read_text(encoding="utf-8") if path.is_file() else ""
        entries.append(ReviewEntry("surface", source, target, english, translated))
    return entries


@dataclass
class Language:
    messages: dict[str, str]
    files: dict[str, bytes]
    pending_messages: int
    pending_surfaces: int

    @property
    def included(self) -> bool:
        return bool(self.messages or self.files)


def reviewed_languages(root: Path, *, preview: bool = False) -> dict[str, Language]:
    registry = cast(
        dict[str, dict[str, str]],
        json.loads((root / "locale/reviewed.json").read_text(encoding="utf-8")),
    )
    languages: dict[str, Language] = {}
    for locale, approvals in sorted(registry.items()):
        if (
            not re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]+)*", locale)
            or locale.split("-")[0] == "en"
        ):
            raise ValueError(f"Invalid translation locale: {locale}")
        for key, url in approvals.items():
            if not re.fullmatch(r"[a-f0-9]{64}", key) or not re.fullmatch(
                r"https://github\.com/[^/]+/[^/]+/(?:issues|pull)/\d+#issuecomment-\d+", url
            ):
                raise ValueError(f"Invalid review approval for {locale}: {key}")
        messages: dict[str, str] = {}
        files: dict[str, bytes] = {}
        pending_messages = pending_surfaces = 0
        catalogue = read_po(root / f"locale/{locale}.po")
        for entry in review_entries(root, locale, catalogue):
            approved = bool(entry.translated and entry.key in approvals)
            include = entry.translated and (preview or approved)
            if entry.kind == "message":
                pending_messages += not approved
                if include:
                    messages[entry.english] = entry.translated
            else:
                pending_surfaces += not approved
                if include:
                    files[entry.target] = entry.translated.encode()
        if messages:
            messages[""] = "Content-Type: text/plain; charset=UTF-8\n"
        languages[locale] = Language(messages, files, pending_messages, pending_surfaces)
    return languages


if __name__ == "__main__":
    import argparse
    from dataclasses import asdict

    parser = argparse.ArgumentParser(description="Show exact source and translation review keys")
    parser.add_argument("locale")
    locale = parser.parse_args().locale
    root = Path(__file__).resolve().parents[1]
    if not re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]+)*", locale):
        parser.error("Expected a language tag such as sv or pt-BR")
    entries = review_entries(root, locale, read_po(root / f"locale/{locale}.po"))
    print(
        json.dumps(
            {entry.key: asdict(entry) for entry in entries if entry.translated},
            ensure_ascii=False,
            indent=2,
        )
    )

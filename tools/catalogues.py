"""Read singular UTF-8 PO messages, verify review fingerprints, and compile GNU MO files."""

import hashlib
import json
import re
import struct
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


def localized_files(locale: str) -> tuple[str, str]:
    return f"description-{locale}.txt", f"help/{locale}/{HELP_TOPIC}"


def review_digest(root: Path, locale: str) -> str:
    # Normalize line endings like the OXT build, so approval survives a Windows checkout.
    digest = hashlib.sha256()
    for name in (
        f"locale/{locale}.po",
        "extension/description-en.txt",
        f"extension/help/en/{HELP_TOPIC}",
        *(f"extension/{name}" for name in localized_files(locale)),
    ):
        digest.update(name.encode() + b"\0")
        digest.update(hashlib.sha256((root / name).read_text(encoding="utf-8").encode()).digest())
    return digest.hexdigest()


def included_locales(root: Path, *, preview: bool) -> list[str]:
    approvals = cast(
        dict[str, str | None],
        json.loads((root / "locale/reviewed.json").read_text(encoding="utf-8")),
    )
    locales: list[str] = []
    for locale, approval in sorted(approvals.items()):
        if not re.fullmatch(r"[a-z]{2,3}(?:-[a-z0-9]+)*", locale) or locale.split("-")[0] == "en":
            raise ValueError(f"Invalid translation locale: {locale}")
        if preview or (approval is not None and approval == review_digest(root, locale)):
            locales.append(locale)
    return locales

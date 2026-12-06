"""Keep the facts that several public surfaces repeat in agreement with their sources.

`extension/description.xml` is the source of the identifier, the minimum LibreOffice version, and
the update feed; `ci/libreoffice.json` is the source of the tested versions. The README, the user
guide, and the integration runner must agree with them. Prose gets author review; this test
compares only what can be compared mechanically.
"""

import json
import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from typing import Any, cast

import yaml

from tools.build import ROOT
from tools.ci_policy import ROUTINE, SWEEP

DOCS = ROOT / "docs"
NAMESPACES = {
    "d": "http://openoffice.org/extensions/description/2006",
    "lo": "http://libreoffice.org/extensions/description/2011",
    "xlink": "http://www.w3.org/1999/xlink",
}


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def description() -> ElementTree.Element:
    return ElementTree.parse(ROOT / "extension" / "description.xml").getroot()


def identifier() -> str:
    element = description().find("d:identifier", NAMESPACES)
    assert element is not None
    return element.attrib["value"]


def minimum() -> str:
    element = description().find("d:dependencies/lo:LibreOffice-minimal-version", NAMESPACES)
    assert element is not None
    return element.attrib["value"]


def feed_url() -> str:
    element = description().find("d:update-information/d:src", NAMESPACES)
    assert element is not None
    return element.attrib[f"{{{NAMESPACES['xlink']}}}href"]


def lanes() -> dict[str, dict[str, str]]:
    return json.loads(text(ROOT / "ci" / "libreoffice.json"))


def readme_region(name: str) -> str:
    match = re.search(
        rf"<!-- #region {name} -->\n(.*?)\n<!-- #endregion {name} -->",
        text(ROOT / "README.md"),
        re.S,
    )
    assert match, f"README.md lacks the {name} region"
    return match[1]


def test_minimum_version_agrees_everywhere() -> None:
    version = minimum()
    assert f"LibreOffice **{version} or later**" in text(ROOT / "README.md")
    assert f"**LibreOffice {version} or later.**" in text(DOCS / "guide" / "install.md")
    descriptions = sorted((ROOT / "extension").glob("description-*.txt"))
    for path in descriptions:
        assert re.findall(r"LibreOffice (\d+\.\d+\.\d+)", text(path)) == [version], path
    pins = lanes()
    assert pins["minimum"]["version"].startswith(version + ".")
    oldest = [int(part) for part in version.split(".")]
    refused = [int(part) for part in pins["unsupported"]["version"].split(".")[:3]]
    assert refused < oldest, "The refusal lane must test a version below the minimum"
    # Every page that states a lower bound or a refused range must state these versions.
    refused_text = ".".join(str(part) for part in refused)
    pages = [ROOT / "README.md", *descriptions, *DOCS.rglob("*.md")]
    for page in (page for page in pages if "node_modules" not in page.parts):
        content = text(page)
        for stated in re.findall(r"(\d+\.\d+\.\d+) or later", content):
            assert stated == version, (page.name, stated)
        for stated in re.findall(r"older than (\d+\.\d+\.\d+)", content):
            assert stated == version, (page.name, stated)
        for stated in re.findall(r"(\d+\.\d+\.\d+) and earlier", content):
            assert stated == refused_text, (page.name, stated)


def test_package_examples_and_source_version_claims_match_the_manifest_version() -> None:
    node = description().find("d:version", NAMESPACES)
    assert node is not None
    version = node.attrib["value"]
    for page in (ROOT / "CONTRIBUTING.md",):
        examples = re.findall(r"sheet-manager-(\d+\.\d+\.\d+)\.oxt", text(page))
        assert examples, f"No current package example in {page.name}"
        assert all(example == version for example in examples), (page.name, examples, version)
    for page in (
        ROOT / "README.md",
        ROOT / "RELEASING.md",
    ):
        # Source-version snapshots are optional; any explicit claim must still match the manifest.
        builds = re.findall(r"`(\d+\.\d+\.\d+)` (?:alpha|beta|rc|test build|release)", text(page))
        assert all(build == version for build in builds), (page.name, builds, version)

    # The public guide follows published history, not the source package's prepared version.
    for name in ("status.md", "use.md"):
        assert not re.search(
            r"`\d+\.\d+\.\d+` (?:alpha|beta|rc|test build|release)", text(DOCS / "guide" / name)
        )
    install = text(DOCS / "guide" / "install.md")
    assert "sheet-manager-VERSION.oxt" in install
    assert not re.search(r"sheet-manager-\d+\.\d+\.\d+\.oxt", install)


def test_environment_table_names_the_tested_builds() -> None:
    table = readme_region("environments")
    pins = lanes()
    linux = [line for line in table.splitlines() if line.startswith("| Linux x86-64")]
    routine = next(line for line in linux if "routine CI" in line)
    sweep = next(line for line in linux if "manual release sweep" in line)
    assert len(linux) == 2, linux
    assert pins["current-26.8"]["version"] in routine
    for lane in set(pins) - {"unsupported", "windows", "macos"}:
        assert pins[lane]["version"] in sweep, lane
    windows = [line for line in table.splitlines() if line.startswith("| Windows x86-64")]
    assert len(windows) == 2, windows  # Headless and visible desktop sweep lanes.
    for line in windows:
        assert pins["windows"]["version"] in line, line
        assert "manual release sweep" in line, line
    macos = [line for line in table.splitlines() if line.startswith("| macOS Intel")]
    assert len(macos) == 1, macos
    assert pins["macos"]["version"] in macos[0] and "headless" in macos[0]
    assert "manual release sweep" in macos[0]
    refused = ".".join(pins["unsupported"]["version"].split(".")[:3])
    assert f"| LibreOffice {refused} and earlier " in table
    assert "<!--@include: ../../README.md#environments-->" in text(
        DOCS / "guide" / "known-issues.md"
    )


def test_identifier_and_feed_agree_everywhere() -> None:
    name = identifier()
    assert f'IDENTIFIER = "{name}"' in text(ROOT / "tests" / "integration" / "run.py")
    for page in ("install.md", "troubleshooting.md"):
        assert f"unopkg remove {name}" in text(DOCS / "guide" / page), page
    url = feed_url()
    assert url in text(ROOT / "README.md")
    assert url in text(DOCS / "guide" / "install.md")


def test_all_packaged_descriptions_and_help_topics_link_the_guide() -> None:
    extension = ROOT / "extension"
    guide = "https://viell-dev.github.io/slop-calc-sheet-manager/"
    for path in extension.glob("description-*.txt"):
        assert re.findall(r"https://\S+", text(path)) == [guide], path
    help_root = extension / "help"
    for language in help_root.iterdir():
        if language.is_dir():
            for path in language.rglob("*.xhp"):
                source = help_root / "en" / path.relative_to(language)
                english = ElementTree.parse(source)
                translated = ElementTree.parse(path)
                assert translated.findtext("meta/topic/filename") == english.findtext(
                    "meta/topic/filename"
                ), path
                assert [link.get("href") for link in translated.findall(".//link")] == [
                    link.get("href") for link in english.findall(".//link")
                ], path


def ci_job_names(filename: str) -> set[str]:
    """The names CI reports for its jobs, with each matrix entry's values filled in."""
    workflow = yaml.load(text(ROOT / ".github" / "workflows" / filename), Loader=yaml.BaseLoader)
    names: set[str] = set()
    for job in cast(dict[str, dict[str, Any]], workflow["jobs"]).values():
        template = cast(str, job["name"])
        matrix = cast(dict[str, Any], job.get("strategy", {}).get("matrix", {}))
        entries = cast(list[dict[str, str]], matrix.get("include", [])) or [
            {key: value} for key, values in matrix.items() for value in cast(list[str], values)
        ]
        for entry in entries or [{}]:
            name = template
            for key, value in entry.items():
                name = name.replace("${{ matrix." + key + " }}", value)
            names.add(name)
    return names


def test_recorded_ruleset_requires_the_fail_closed_aggregate_and_job_policies_match() -> None:
    ruleset = json.loads(text(ROOT / ".github" / "rulesets" / "main.json"))
    rule = next(rule for rule in ruleset["rules"] if rule["type"] == "required_status_checks")
    required = {check["context"] for check in rule["parameters"]["required_status_checks"]}
    assert required == {ROUTINE.aggregate}
    assert ci_job_names(ROUTINE.workflow) == ROUTINE.checks
    assert ci_job_names(SWEEP.workflow) == SWEEP.checks
    assert rule["parameters"]["strict_required_status_checks_policy"] is False


def test_every_guide_page_is_in_the_sidebar_and_every_link_has_a_page() -> None:
    config = text(DOCS / ".vitepress" / "config.mts")
    links = set(re.findall(r'link: "(/[^"]*)"', config))
    pages = {
        "/" + path.relative_to(DOCS).with_suffix("").as_posix()
        for path in DOCS.rglob("*.md")
        if ".vitepress" not in path.parts
    }
    pages = {page.removesuffix("index") if page.endswith("/index") else page for page in pages}
    assert links <= pages | {"/"}, links - pages
    assert pages - {"/"} <= links, f"Pages missing from the sidebar: {pages - {'/'} - links}"

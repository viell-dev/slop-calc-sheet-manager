"""Validate, build, and optionally publish one GitHub release.

Routine CI authorizes PR planning previews only. Manual release dry runs and publication also
require every full-sweep job for the exact revision; workflow-level success alone is insufficient.
Pages and release planning validate downloaded packages against the previous deployment as well
as against their current sidecars.
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.build import build  # noqa: E402
from tools.catalogues import Language, reviewed_languages  # noqa: E402
from tools.ci_policy import ROUTINE, SWEEP, Policy, require_completed_jobs  # noqa: E402
from tools.release_data import (  # noqa: E402
    REPOSITORY,
    SITE,
    STAGES,
    VERSION,
    PublishedBuild,
    changelog_section,
    check_new_version,
    feed,
    is_prerelease,
    package_metadata,
    release_title,
    validate_history,
    version_parts,
)

# Independent receipts, rebuilt using tools/build.py from each protected release tag. Records from
# the old digest-free schema take their digest from here, and a deployed digest for one of these
# versions must also equal its receipt, so they remain a second anchor. See RELEASING.md.
LEGACY_PACKAGE_DIGESTS = {
    "0.0.2": "f8a5e77784676a33e3a41b6fb9e4b9b125993205ca295f6b18b937e7a74f4ccd",
    "0.0.3": "780fb3761bbfdff3312bceaf03bfda1b86245b2fe58ac9382e6698df654c7b74",
    "0.0.4": "066d9fc7f2a187a838040d806863d3508e7414d8d28a45eb101d6c4e069b5d47",
    "0.0.5": "bc59c94bc2919e6a44be476a5e5b559612652cdc774a6da1dbc5a129ea2d9332",
    "0.0.6": "7b215984b0a206f0e329dce75d0bdc89bdd732dbd15239e99d5dc58c4c8e1edc",
    "0.0.7": "9e4777477881e2ecd475d2f9000a071bfbfb1098cda3045e3174d0dd174a5bb8",
    "0.0.8": "954049d3533c0e7876a276ef43dda4d800d503d32e428a8d8f0303d06b59a6ee",
    "0.0.9": "174543f95e161152648ffc1e25d026b67650f67872f70bc28d89431904394d03",
    "0.0.10": "7eca553e083ca083aa95ad1bdabb28ef8d48d6b7e5e2891b7d9315446dd9b354",
}


# `gh` reports GitHub's answer to a refused request on stderr, which goes to the log uncaptured: a
# failed command's exception does not show it (#346).
def api(path: str, *, method: str = "GET", data: dict[str, object] | None = None) -> Any:
    command = ["gh", "api", path, "--method", method]
    if data is not None:
        command.extend(["--input", "-"])
    result = subprocess.run(
        command,
        input=json.dumps(data) if data is not None else None,
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    return json.loads(result.stdout) if result.stdout.strip() else None


def paginated(path: str) -> list[dict[str, Any]]:
    result = subprocess.run(
        ["gh", "api", path, "--paginate", "--slurp"],
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    pages = cast(list[list[dict[str, Any]]], json.loads(result.stdout))
    return [item for page in pages for item in page]


def download(url: str, *, missing_ok: bool = False) -> bytes | None:
    # No credentials are sent to asset redirects or the public Pages site.
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise


def published_builds(releases: list[dict[str, Any]]) -> list[PublishedBuild]:
    builds: list[PublishedBuild] = []
    for release in releases:
        if release["draft"]:
            continue
        # The channel is GitHub's flag. Titles are not read, so every earlier scheme stays valid.
        version = cast(str, release["tag_name"])
        prerelease = cast(bool, release["prerelease"])
        version_parts(version)
        name = f"sheet-manager-{version}.oxt"
        assets = {asset["name"]: asset for asset in release["assets"]}
        base = f"https://github.com/{REPOSITORY}/releases/download/{version}/"
        for filename in (name, name + ".sha256"):
            if (
                filename not in assets
                or assets[filename]["browser_download_url"] != base + filename
            ):
                raise ValueError(f"Release {version} is missing its versioned asset {filename}")
        package = download(base + name)
        checksum = download(base + name + ".sha256")
        assert package is not None and checksum is not None
        digest = hashlib.sha256(package).hexdigest()
        if checksum.decode("ascii") != f"{digest}  {name}\n":
            raise ValueError(f"Release {version} checksum does not match")
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            packaged_version, minimum = package_metadata(archive.read("description.xml"))
        if packaged_version != version:
            raise ValueError(f"Release tag {version} disagrees with packaged version")
        builds.append(PublishedBuild(version, prerelease, minimum, release["published_at"], digest))
    return builds


def previous_builds() -> list[PublishedBuild]:
    # Bypass cached history when checking a deployment against its predecessor.
    content = download(f"{SITE}/releases.json?verify={time.time_ns()}", missing_ok=True)
    if content is None:
        tags = paginated(f"repos/{REPOSITORY}/tags?per_page=100")
        if any(re.fullmatch(VERSION, item["name"]) for item in tags):
            raise ValueError("Feed history is missing after a version tag was reserved; restore it")
        return []
    records = cast(list[dict[str, Any]], json.loads(content))
    for record in records:
        version = record["version"]
        receipt = LEGACY_PACKAGE_DIGESTS.get(version)
        if "sha256" not in record:
            if receipt is None:
                raise ValueError(f"Missing independent package SHA-256 receipt for {version}")
            record["sha256"] = receipt
        elif not isinstance(record["sha256"], str):
            raise ValueError(f"Invalid package SHA-256 for {version}")
        # validate_history refuses a malformed digest; a well-formed one must match its receipt.
        elif (
            receipt is not None
            and re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
            and record["sha256"] != receipt
        ):
            raise ValueError(f"Deployed package SHA-256 disagrees with its receipt: {version}")
    return [PublishedBuild(**record) for record in records]


def write_site(output: Path, builds: list[PublishedBuild], *, check_history: bool = True) -> None:
    """Write the feeds and release history; refuse a history that drops or changes a build.

    Only `pages --offline` skips the check, to give pull request builds a feed site without
    depending on live release data; it writes empty feeds and is never deployed.
    """
    if check_history:
        validate_history(builds, previous_builds())
    updates = output / "updates"
    updates.mkdir(parents=True, exist_ok=True)
    for stable in (True, False):
        (updates / ("stable.xml" if stable else "prerelease.xml")).write_bytes(
            feed(builds, stable=stable)
        )
    (output / "releases.json").write_text(
        json.dumps([asdict(item) for item in builds], indent=2) + "\n", encoding="utf-8"
    )
    # The site's root belongs to the user guide; see combine_site. Download links for people go
    # to the guide's releases page, whose tables use this same verified history as the guide's
    # version notice, not to the XML feeds.
    (updates / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        "<title>Sheet Manager updates</title><h1>Sheet Manager updates</h1>"
        '<p><a href="../guide/releases.html">Download stable and test builds</a></p>'
        '<p>Machine-readable XML: <a href="stable.xml">Stable feed</a> · '
        '<a href="prerelease.xml">All published builds</a></p>'
        f'<p><a href="https://github.com/{REPOSITORY}/releases">Downloads and release notes</a></p>'
        '<p><a href="../">User guide</a></p>'
        "</html>\n",
        encoding="utf-8",
    )
    (output / ".nojekyll").touch()


FEED_FILES = ("updates/stable.xml", "updates/prerelease.xml", "updates/index.html", "releases.json")
GUIDE_FILES = ("index.html", "404.html")


def combine_site(guide: Path, site: Path) -> list[str]:
    """Copy the built user guide into the generated feed site, refusing to replace any file.

    Both share one GitHub Pages deployment. A guide file at a feed path would replace an update
    feed or the release history, so any overlap stops the build. Return the copied paths.
    """
    for name in FEED_FILES:
        if not (site / name).is_file():
            raise ValueError(f"The feed site lacks {name}")
    for name in GUIDE_FILES:
        if not (guide / name).is_file():
            raise ValueError(f"The user guide lacks {name}")
    files = sorted(path for path in guide.rglob("*") if path.is_file())
    relative = [path.relative_to(guide).as_posix() for path in files]
    reserved = {name.split("/")[0] for name in FEED_FILES} | {".nojekyll"}
    overlaps = [
        name for name in relative if name.split("/")[0] in reserved or (site / name).exists()
    ]
    if overlaps:
        raise ValueError(f"The user guide would replace feed site files: {overlaps}")
    for source, name in zip(files, relative, strict=True):
        target = site / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return relative


def require_workflow(policy: Policy, commit: str, publishing: bool, deadline: float) -> str:
    events = {"workflow_dispatch"} if policy == SWEEP else {"pull_request", "push"}
    if publishing and policy == ROUTINE:
        events = {"push"}
    while True:
        response = api(
            f"repos/{REPOSITORY}/actions/workflows/{policy.workflow}/runs"
            f"?head_sha={commit}&per_page=100"
        )
        runs = [
            run
            for run in response["workflow_runs"]
            if run["head_sha"] == commit
            and run["event"] in events
            and (not publishing or run["head_branch"] == "main")
        ]
        if runs:
            latest = max(runs, key=lambda item: int(item["id"]))
            if latest["status"] == "completed":
                if latest["conclusion"] != "success":
                    raise ValueError(
                        f"{policy.aggregate} did not pass for {commit}: {latest['html_url']}"
                    )
                jobs: list[dict[str, Any]] = []
                page = 1
                while True:
                    batch = api(
                        f"repos/{REPOSITORY}/actions/runs/{latest['id']}/jobs"
                        f"?filter=latest&per_page=100&page={page}"
                    )["jobs"]
                    jobs.extend(batch)
                    if len(batch) < 100:
                        break
                    page += 1
                require_completed_jobs(jobs, policy)
                return cast(str, latest["html_url"])
        if time.monotonic() >= deadline:
            raise ValueError(f"No successful {policy.aggregate} run for exact commit {commit}")
        print(f"Waiting for {policy.aggregate} on {commit}", flush=True)
        time.sleep(15)


def require_ci(
    commit: str, *, publishing: bool, preview: bool = False, timeout: float = 70 * 60
) -> str:
    if preview and publishing:
        raise ValueError("A PR preview cannot authorize publication")
    deadline = time.monotonic() + timeout
    routine = require_workflow(ROUTINE, commit, publishing, deadline)
    if preview:
        return routine
    print(f"Routine CI passed: {routine}", flush=True)
    return require_workflow(SWEEP, commit, publishing, deadline)


def prepare(
    version: str, stage: str, target: str, output: Path
) -> tuple[dict[str, object], list[PublishedBuild], dict[str, Language]]:
    title = release_title(version, stage, target)
    actual, minimum = package_metadata((ROOT / "extension/description.xml").read_bytes())
    if actual != version:
        raise ValueError(f"Requested {version}, but description.xml contains {actual}")
    notes = changelog_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), version)
    releases = paginated(f"repos/{REPOSITORY}/releases?per_page=100")
    if any(item["tag_name"] == version for item in releases):
        raise ValueError(f"Release or draft already exists for {version}")
    tags = paginated(f"repos/{REPOSITORY}/tags?per_page=100")
    builds = published_builds(releases)
    validate_history(builds, previous_builds())
    check_new_version(version, builds, [item["name"] for item in tags])
    languages = reviewed_languages(ROOT)
    for locale, lang in languages.items():
        if lang.included and (lang.pending_messages or lang.pending_surfaces):
            notes += (
                f"\n\n- **{locale}** is partially translated. English is used for "
                f"{lang.pending_messages} messages and {lang.pending_surfaces} Help or description "
                "files awaiting translation or review.\n"
            )
    package = build(output, ROOT)
    with zipfile.ZipFile(package) as archive:
        if package_metadata(archive.read("description.xml")) != (version, minimum):
            raise ValueError("Built metadata disagrees with release request")
    (output / "release-notes.md").write_text(notes, encoding="utf-8")
    plan: dict[str, object] = {
        "tag_name": version,
        "name": title,
        "body": notes,
        "draft": True,
        "prerelease": is_prerelease(stage),
    }
    return plan, builds, languages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["release", "pages", "combine"])
    parser.add_argument("--guide", type=Path, help="combine: the built user guide")
    parser.add_argument(
        "--offline", action="store_true", help="pages: write empty feeds without reading GitHub"
    )
    parser.add_argument("--version")
    parser.add_argument(
        "--stage",
        choices=STAGES,
        help="release: required; every stage but stable sets GitHub's Pre-release flag",
    )
    parser.add_argument("--target", default="")
    parser.add_argument("--publish", action="store_true", help="Default is a read-only dry run")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/release")
    args = parser.parse_args()
    if args.offline and args.command != "pages":
        parser.error("--offline applies only to pages")
    if args.command == "pages":
        if args.offline:
            write_site(args.output, [], check_history=False)
            return
        write_site(
            args.output, published_builds(paginated(f"repos/{REPOSITORY}/releases?per_page=100"))
        )
        return
    if args.command == "combine":
        if args.guide is None:
            parser.error("combine requires --guide")
        copied = combine_site(args.guide, args.output)
        print(f"Combined {len(copied)} user guide files with the update feeds in {args.output}")
        return
    if not args.version or not args.stage:
        parser.error("release requires --version and --stage")
    # Refuse a bad stage and target before reading GitHub, even when a PR skips planning below.
    release_title(args.version, args.stage, args.target)
    prerelease = is_prerelease(args.stage)
    if args.publish and (
        os.environ.get("GITHUB_REF") != "refs/heads/main"
        or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
    ):
        raise ValueError("Publication is allowed only by workflow_dispatch on main")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if commit != os.environ.get("RELEASE_COMMIT"):
        raise ValueError("Checkout does not match the exact requested release commit")
    if os.environ.get("GITHUB_EVENT_NAME") == "pull_request":
        releases = paginated(f"repos/{REPOSITORY}/releases?per_page=100")
        if any(item["tag_name"] == args.version and not item["draft"] for item in releases):
            # Workflow/tooling PRs commonly retain the last published metadata version.
            # Still exercise the live assets and deployed-history safeguards, without
            # pretending to prepare that version again or weakening dispatch validation.
            write_site(args.output / "site", published_builds(releases))
            print(
                f"::notice::Version {args.version} is already published; release planning "
                "skipped for this PR. Current published feeds validated without deployment."
            )
            return
    plan, builds, languages = prepare(args.version, args.stage, args.target, args.output)
    preview = os.environ.get("GITHUB_EVENT_NAME") == "pull_request"
    ci_url = require_ci(commit, publishing=args.publish, preview=preview)
    plan["target_commitish"] = commit
    (args.output / "release-plan.json").write_text(
        json.dumps(
            {
                "stage": args.stage,
                "target": args.target,
                "release": plan,
                "ci": ci_url,
                "localization": {
                    "included_languages": [
                        "en",
                        *(tag for tag, lang in languages.items() if lang.included),
                    ],
                    "pending_review": {
                        tag: {"messages": lang.pending_messages, "surfaces": lang.pending_surfaces}
                        for tag, lang in languages.items()
                    },
                },
                "verification": "PR preview" if preview else "full release sweep",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    # Exercise prospective feeds too, without changing the deployed site.
    _, minimum = package_metadata((ROOT / "extension/description.xml").read_bytes())
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    package = args.output / f"sheet-manager-{args.version}.oxt"
    digest = hashlib.sha256(package.read_bytes()).hexdigest()
    write_site(
        args.output / "site",
        [*builds, PublishedBuild(args.version, prerelease, minimum, timestamp, digest)],
    )
    if not args.publish:
        scope = "PR preview (full release sweep still required)" if preview else "Dry run"
        print(f"{scope} passed for {commit}; no tag, draft, release, or deployment created")
        return
    # Recheck state immediately before the first write. The workflow serializes publishers.
    current_releases = paginated(f"repos/{REPOSITORY}/releases?per_page=100")
    current_tags = paginated(f"repos/{REPOSITORY}/tags?per_page=100")
    current_builds = published_builds(current_releases)
    validate_history(current_builds, builds)
    check_new_version(
        args.version,
        current_builds,
        [item["name"] for item in current_tags] + [item["tag_name"] for item in current_releases],
    )
    api(
        f"repos/{REPOSITORY}/git/refs",
        method="POST",
        data={"ref": f"refs/tags/{args.version}", "sha": commit},
    )
    release = api(f"repos/{REPOSITORY}/releases", method="POST", data=plan)
    subprocess.run(
        [
            "gh",
            "release",
            "upload",
            args.version,
            str(package),
            str(package.with_suffix(".oxt.sha256")),
            "--repo",
            REPOSITORY,
        ],
        check=True,
    )
    assets = api(f"repos/{REPOSITORY}/releases/{release['id']}/assets")
    if {item["name"] for item in assets} != {package.name, package.name + ".sha256"}:
        raise ValueError("Draft must contain exactly the OXT and its checksum before publication")
    # GitHub computes each asset's digest on upload: publish only the exact bytes built here, so
    # the first Pages deployment records the verified package rather than whatever it downloads.
    built = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (package, package.with_suffix(".oxt.sha256"))
    }
    for item in assets:
        if item.get("digest") != f"sha256:{built[item['name']]}":
            raise ValueError(f"Uploaded {item['name']} differs from the built file; not published")
    api(
        f"repos/{REPOSITORY}/releases/{release['id']}",
        method="PATCH",
        data={"draft": False, "make_latest": "false" if prerelease else "true"},
    )
    print(f"Published {args.version} from {commit}; CI: {ci_url}")


if __name__ == "__main__":
    main()

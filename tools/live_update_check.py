"""Measure delivery of a published update in the pinned Linux lab (#371).

Download credential-free on the host. Mount only verified OXTs and read-only source in the
headless container, whose bridge network is needed for LibreOffice's HTTPS feed requests.
Copy results out even on failure. The container runs as the image's unprivileged user, with
no host display or profile, and needs no writable host mount (including on rootless Docker).
"""

import argparse
import hashlib
import io
import json
import os
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import TypedDict, cast

if __package__:
    from .linux_integration import ROOT, lab_image
    from .release_data import REPOSITORY, SITE, package_metadata, version_parts
else:
    from linux_integration import ROOT, lab_image
    from release_data import REPOSITORY, SITE, package_metadata, version_parts

LANE = "current-26.8"
FEEDS = {channel: f"{SITE}/updates/{channel}.xml" for channel in ("stable", "prerelease")}


class Offer(TypedDict):
    version: str
    minimum: str
    download: str


class Deployment(TypedDict):
    deployed_versions: list[str]
    update_urls: list[list[str]]
    panel_factory_loads: bool


def arguments(argv: list[str] | None = None) -> tuple[str, str, bool, bool]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("older", help="Previously published version")
    parser.add_argument("newer", help="Published version to verify")
    parser.add_argument("--prerelease", action="store_true", help="Expect newer only on prerelease")
    parser.add_argument("--skip-build", action="store_true", help="Reuse a matching lab image")
    args = parser.parse_args(argv)
    older, newer = cast(str, args.older), cast(str, args.newer)
    try:
        if version_parts(older) >= version_parts(newer):
            raise ValueError("The newer version must be greater than the older version")
    except ValueError as error:
        parser.error(str(error))
    return older, newer, cast(bool, args.prerelease), cast(bool, args.skip_build)


def asset_url(version: str) -> str:
    return (
        f"https://github.com/{REPOSITORY}/releases/download/{version}/sheet-manager-{version}.oxt"
    )


def verify_checksum(filename: str, package: bytes, sidecar: bytes) -> str:
    digest = hashlib.sha256(package).hexdigest()
    if sidecar != f"{digest}  {filename}\n".encode("ascii"):
        raise ValueError(f"{filename}: SHA-256 sidecar does not match the package and filename")
    return digest


def verify_deployment(version: str, state: Deployment) -> None:
    if state["deployed_versions"] != [version]:
        raise ValueError(f"Expected deployed {version}, got {state['deployed_versions']}")
    if state["update_urls"] != [[FEEDS["stable"]]]:
        raise ValueError(f"{version}: unexpected installed feed URLs {state['update_urls']}")
    if not state["panel_factory_loads"]:
        raise ValueError(f"{version}: panel factory did not load")


def verify_offers(
    offers: dict[str, list[Offer]], version: str, minimum: str, *, prerelease: bool
) -> None:
    expected = {"version": version, "minimum": minimum, "download": asset_url(version)}
    for channel in FEEDS:
        entries = [offer for offer in offers[channel] if offer["version"] == version]
        required = channel == "prerelease" or not prerelease
        if entries != ([expected] if required else []):
            raise ValueError(f"{channel} feed: unexpected offer for {version}: {entries}")


def download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def fetch(version: str, packages: Path) -> dict[str, str]:
    url = asset_url(version)
    filename = url.rsplit("/", 1)[1]
    package = download(url)
    sidecar = download(url + ".sha256")
    digest = verify_checksum(filename, package, sidecar)
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        actual, minimum = package_metadata(archive.read("description.xml"))
    if actual != version:
        raise ValueError(f"{filename}: expected version {version}, found {actual}")
    (packages / filename).write_bytes(package)
    return {"version": version, "minimum": minimum, "url": url, "sha256": digest}


def run_lab(image: str, packages: Path, output: Path, probe_args: list[str]) -> None:
    created = subprocess.run(
        [
            "docker",
            "create",
            "--init",
            "--network",
            "bridge",
            "--env",
            "HOME=/tmp/live-home",
            "--entrypoint",
            "/opt/lo/program/python",
            "--mount",
            f"type=bind,source={ROOT},target=/work,readonly",
            "--mount",
            f"type=bind,source={packages},target=/packages,readonly",
            image,
            "/work/tests/integration/live_update.py",
            *probe_args,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    container = created.stdout.strip()
    try:
        started = subprocess.run(["docker", "start", "--attach", container], check=False)
        subprocess.run(
            ["docker", "cp", f"{container}:/tmp/live-results/.", str(output)], check=True
        )
        started.check_returncode()
    finally:
        subprocess.run(
            ["docker", "rm", "--force", container], check=False, stdout=subprocess.DEVNULL
        )


def main() -> None:
    older, newer, prerelease, skip_build = arguments()
    if os.name == "posix":
        uid, gid = os.getuid(), os.getgid()
        if uid == 0:
            raise SystemExit("Run the live update check as an unprivileged host user")
    else:
        uid, gid = 1000, 1000
    results = ROOT / "test-results"
    results.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix=f"live-update-{older}-to-{newer}-", dir=results))
    print(f"Live update results: {output}", flush=True)
    try:
        with tempfile.TemporaryDirectory(dir=output) as directory:
            packages = Path(directory)
            # A rootless Docker daemon maps the image's tester to a subordinate host UID.
            # The directory holds public assets only, and the container mount is read-only.
            packages.chmod(0o755)
            assets = [fetch(version, packages) for version in (older, newer)]
            (output / "assets.json").write_text(json.dumps(assets, indent=2) + "\n", "utf-8")
            image = lab_image(LANE, skip_build, uid, gid)
            probe_args = [older, newer, assets[1]["minimum"]]
            if prerelease:
                probe_args.append("--prerelease")
            run_lab(image, packages, output, probe_args)
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        (output / "failure.txt").write_text(f"{error}\n", "utf-8")
        raise SystemExit(f"Live update check failed: {error}") from None


if __name__ == "__main__":
    main()

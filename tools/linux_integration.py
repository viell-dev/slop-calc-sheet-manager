"""Build and run a pinned LibreOffice Docker lane on Linux or Windows."""

# `ci/libreoffice.json`, `ci/Dockerfile`, and this helper define the same Linux lab for CI and
# local tests. Headless checks use svp; painted checks use gtk3 under Xvfb inside the container.
# Never mount a host display socket or use an existing office profile. The Windows MSI installer,
# `ci/install-windows.ps1`, is only for disposable CI runners; developer machines use their
# existing installation.
# Writable artifact mounts require direct UID/GID mapping. Runs that copy their results out of the
# stopped container instead (`run_copying_results`: the ordinary-use measurement and the live
# update check) also work with rootless or remapped Docker.

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import cast

if __package__:
    from .build import ROOT, build
    from .libreoffice_package import ensure_package, read_pin
else:
    from build import ROOT, build
    from libreoffice_package import ensure_package, read_pin


def require_supported_docker() -> None:
    info = subprocess.run(
        ["docker", "info", "--format", "{{json .SecurityOptions}}"],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    options = cast(list[str] | None, json.loads(info.stdout))
    for option in options or ():
        mode = option.split(",", maxsplit=1)[0]
        if mode in {"name=rootless", "name=userns"}:
            raise SystemExit(
                f"Docker reports {mode}. The Linux lab needs direct UID/GID mapping for "
                "its writable results mount. Select Docker Desktop or a rootful Docker "
                "context without userns-remap (check `docker context ls`)."
            )


def run_copying_results(create: list[str], results: str, output: Path) -> None:
    """Run a `docker create` command, copy the container's `results` to `output`, remove it.

    Copying out needs no writable bind mount, so it also works with rootless or remapped Docker.
    The results are copied after a failed run too; the run's failure is raised afterwards.
    """
    created = subprocess.run(create, check=True, stdout=subprocess.PIPE, text=True)
    container = created.stdout.strip()
    try:
        started = subprocess.run(["docker", "start", "--attach", container], check=False)
        subprocess.run(["docker", "cp", f"{container}:{results}/.", str(output)], check=True)
        started.check_returncode()
    finally:
        subprocess.run(
            ["docker", "rm", "--force", container], check=False, stdout=subprocess.DEVNULL
        )


def lab_image(lane: str, skip_build: bool, uid: int, gid: int) -> str:
    pin = read_pin(lane)
    fingerprint = hashlib.sha256(
        (ROOT / "ci/Dockerfile").read_bytes()
        + json.dumps(pin, sort_keys=True).encode()
        + f"{uid}:{gid}".encode()
    ).hexdigest()[:16]
    image = f"sheet-manager-ci:{pin['version']}-{fingerprint}"
    cached = (
        skip_build
        and subprocess.run(
            ["docker", "image", "inspect", image],
            capture_output=True,
        ).returncode
        == 0
    )
    if not cached:
        if skip_build:
            print("No image matches this Dockerfile, pin, and UID/GID; rebuilding", flush=True)
        archive = ensure_package(lane, pin)
        command = [
            "docker",
            "build",
            "--file",
            str(ROOT / "ci/Dockerfile"),
            "--tag",
            image,
            "--build-context",
            f"lo-package={archive.parent}",
        ]
        for key in ("version", "series", "url", "sha256"):
            command.extend(["--build-arg", f"LO_{key.upper()}={pin[key]}"])
        command.extend(["--build-arg", f"TEST_UID={uid}", "--build-arg", f"TEST_GID={gid}"])
        subprocess.run([*command, str(ROOT / "ci")], check=True)
    return image


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane", choices=["minimum", "current-26.2", "current-26.8", "unsupported"])
    parser.add_argument("--skip-build", action="store_true", help="Reuse only a matching CI image")
    parser.add_argument("--screenshot", action="store_true")
    parser.add_argument("--sessions", choices=["headless", "gtk3", "both"])
    parser.add_argument("--backtrace", action="store_true")
    parser.add_argument(
        "--soak", type=int, metavar="N", help="Run N gtk3 sessions per extension mode"
    )
    parser.add_argument(
        "--ui", action="store_true", help="Run the real-input UI tests with gtk3 and gen instead"
    )
    parser.add_argument(
        "--ordinary-use", action="store_true", help="Measure the four release-candidate walks"
    )
    arguments = parser.parse_args()
    if arguments.soak is not None and not 1 <= arguments.soak <= 100:
        parser.error("--soak must be between 1 and 100")
    if arguments.soak is not None and (
        arguments.lane == "unsupported"
        or arguments.sessions not in (None, "gtk3")
        or arguments.screenshot
    ):
        parser.error("--soak requires a supported lane and --sessions gtk3")
    if arguments.ui and (
        arguments.lane == "unsupported"
        or arguments.sessions is not None
        or arguments.soak is not None
        or arguments.screenshot
    ):
        parser.error("--ui requires a supported lane and no --sessions, --soak, or --screenshot")
    if arguments.ordinary_use and (
        arguments.lane != "current-26.8"
        or arguments.ui
        or arguments.sessions
        or arguments.soak is not None
        or arguments.screenshot
        or arguments.backtrace
    ):
        parser.error("--ordinary-use requires current-26.8 and runs on its own")
    if os.name == "posix":
        uid, gid = os.getuid(), os.getgid()
        if uid == 0:
            raise SystemExit("Run the integration helper as an unprivileged host user")
    else:
        uid, gid = 1000, 1000
    if not arguments.ordinary_use:
        require_supported_docker()
    image = lab_image(arguments.lane, arguments.skip_build, uid, gid)
    package = build(ROOT / "dist")
    output = ROOT / "test-results" / arguments.lane
    output.mkdir(parents=True, exist_ok=True)
    if arguments.ordinary_use:
        output = Path(tempfile.mkdtemp(prefix="ordinary-use-", dir=output))
        print(f"Ordinary-use results: {output}", flush=True)
    # Docker Desktop and Linux both accept these argument-array mounts; no shell quoting.
    # xvfb-run waits for a readiness signal; keep its shell away from PID 1's signal semantics.
    command = ["docker", "create"] if arguments.ordinary_use else ["docker", "run", "--rm"]
    command.extend(["--init", "--network", "none", "--shm-size", "512m"])
    if os.name == "posix" and not arguments.ordinary_use:
        command.extend(["--user", f"{uid}:{gid}"])
    command.extend(["--env", "HOME=/tmp/sheet-manager-home"])
    # Lowered stall limits and deadlines reach the runners, to try the stall watch (#45).
    for name in ("SHEET_MANAGER_STALL_SECONDS", "SHEET_MANAGER_DEADLINE_SECONDS"):
        if name in os.environ:
            command.extend(["--env", f"{name}={os.environ[name]}"])
    mounts = [(ROOT, "/work", True), (package, "/packages/extension.oxt", True)]
    if arguments.ordinary_use:
        command.extend(["--env", "SHEET_MANAGER_LAB_RESULTS=/tmp/sheet-manager-results"])
    else:
        mounts.append((output, "/results", False))
    for source, destination, readonly in mounts:
        command.extend(
            [
                "--mount",
                f"type=bind,source={source},target={destination}"
                + (",readonly" if readonly else ""),
            ]
        )
    command.append(image)
    if arguments.ordinary_use:
        run_copying_results([*command, "--ordinary-use"], "/tmp/sheet-manager-results", output)
        return
    if arguments.lane == "unsupported":
        command.append("--expect-refusal")
    elif arguments.ui:
        command.append("--ui")
        if arguments.backtrace:
            command.append("--backtrace")
    else:
        command.extend(
            [
                "--sessions",
                arguments.sessions
                or (
                    "gtk3"
                    if arguments.soak is not None
                    else "both"
                    if arguments.screenshot
                    else "headless"
                ),
            ]
        )
        if arguments.soak is not None:
            command.extend(["--soak", str(arguments.soak)])
        if arguments.backtrace:
            command.append("--backtrace")
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()

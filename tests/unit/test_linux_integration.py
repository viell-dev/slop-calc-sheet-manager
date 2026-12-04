"""The Linux lab helper: its Docker mode check, its container commands and copied results."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from tools import linux_integration as cli


@pytest.mark.parametrize("security_option", ["name=rootless", "name=userns"])
def test_incompatible_docker_mode_stops_before_build(
    monkeypatch: pytest.MonkeyPatch, security_option: str
) -> None:
    monkeypatch.setattr(sys, "argv", ["linux_integration.py", "current-26.8"])
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    monkeypatch.setattr(os, "getgid", lambda: 1000, raising=False)
    response = json.dumps(["name=seccomp,profile=builtin", security_option, "name=cgroupns"])
    docker = Mock(return_value=subprocess.CompletedProcess([], 0, response, ""))
    monkeypatch.setattr(cli.subprocess, "run", docker)

    with pytest.raises(SystemExit, match=rf"{security_option}.*docker context ls"):
        cli.main()
    docker.assert_called_once_with(
        ["docker", "info", "--format", "{{json .SecurityOptions}}"],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )


@pytest.mark.parametrize("response", ["null", '["name=seccomp,profile=builtin","name=cgroupns"]'])
def test_unmapped_docker_mode_passes_preflight(
    monkeypatch: pytest.MonkeyPatch, response: str
) -> None:
    docker = Mock(return_value=subprocess.CompletedProcess([], 0, response, ""))
    monkeypatch.setattr(cli.subprocess, "run", docker)
    cli.require_supported_docker()
    docker.assert_called_once()


def test_lowered_stall_limits_reach_the_container(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A local deliberate stall needs the override inside the container (#45).
    lab(monkeypatch, tmp_path, "--skip-build")
    monkeypatch.setenv("SHEET_MANAGER_STALL_SECONDS", "30")
    monkeypatch.delenv("SHEET_MANAGER_DEADLINE_SECONDS", raising=False)
    docker = Docker()
    monkeypatch.setattr(cli.subprocess, "run", docker)
    cli.main()
    run = docker.commands[-1]
    assert run[:3] == ["docker", "run", "--rm"]
    assert "SHEET_MANAGER_STALL_SECONDS=30" in run
    assert run[run.index("SHEET_MANAGER_STALL_SECONDS=30") - 1] == "--env"
    assert not any(item.startswith("SHEET_MANAGER_DEADLINE_SECONDS") for item in run)
    mounts = [run[index + 1] for index, item in enumerate(run) if item == "--mount"]
    assert [mount.endswith(",readonly") for mount in mounts] == [True, True, False]
    assert mounts[2].endswith("target=/results")


def lab(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *argv: str) -> None:
    """Run the helper's command line on a synthetic checkout with a stubbed build and pin."""
    monkeypatch.setattr(sys, "argv", ["linux_integration.py", "current-26.8", *argv])
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    monkeypatch.setattr(os, "getgid", lambda: 1000, raising=False)
    (tmp_path / "ci").mkdir()
    (tmp_path / "ci" / "Dockerfile").write_text("FROM scratch", encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    def pin(lane: str) -> dict[str, str]:
        return {"version": "26.8.2.2"}

    def build(directory: Path) -> Path:
        return tmp_path / "synthetic.oxt"

    monkeypatch.setattr(cli, "read_pin", pin)
    monkeypatch.setattr(cli, "build", build)


class Docker:
    """A stand-in for the Docker CLI: records each command and fails the ones it is told to."""

    def __init__(self, fail: dict[str, BaseException | int] | None = None) -> None:
        self.commands: list[list[str]] = []
        self.fail = fail or {}

    def __call__(self, command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        failure = self.fail.get(command[1], 0)
        if isinstance(failure, BaseException):
            raise failure
        if failure and options.get("check"):
            raise subprocess.CalledProcessError(failure, command)
        stdout = "c0ffee\n" if command[1] == "create" else "null"
        return subprocess.CompletedProcess(command, failure, stdout, "")

    def verbs(self) -> list[str]:
        return [command[1] for command in self.commands]


@pytest.mark.parametrize(
    ("fail", "raised"),
    [
        ({}, None),
        ({"start": 1}, subprocess.CalledProcessError),
        ({"start": KeyboardInterrupt()}, KeyboardInterrupt),
        ({"cp": 1}, subprocess.CalledProcessError),
    ],
    ids=["passed", "failed", "interrupted", "copy failed"],
)
def test_results_are_copied_out_and_the_container_removed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    fail: dict[str, BaseException | int],
    raised: type[BaseException] | None,
) -> None:
    docker = Docker(fail)
    monkeypatch.setattr(cli.subprocess, "run", docker)
    if raised is None:
        cli.run_copying_results(["docker", "create", "image"], "/tmp/results", tmp_path)
    else:
        with pytest.raises(raised):
            cli.run_copying_results(["docker", "create", "image"], "/tmp/results", tmp_path)
    # A failed run's results are copied before its failure is raised; an interrupted run's are
    # copied on the way out. A failed copy is not repeated. The container goes in every case.
    assert docker.verbs() == ["create", "start", "cp", "rm"]
    assert docker.commands[2] == ["docker", "cp", "c0ffee:/tmp/results/.", str(tmp_path)]
    assert docker.commands[3] == ["docker", "rm", "--force", "c0ffee"]


def test_ordinary_use_copies_its_results_out_of_a_container_without_writable_mounts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    lab(monkeypatch, tmp_path, "--ordinary-use", "--skip-build")
    docker = Docker()
    monkeypatch.setattr(cli.subprocess, "run", docker)
    cli.main()
    # No Docker mode preflight: copying results out works with rootless and remapped Docker.
    assert docker.verbs() == ["image", "create", "start", "cp", "rm"]
    create = docker.commands[1]
    mounts = [create[index + 1] for index, item in enumerate(create) if item == "--mount"]
    assert len(mounts) == 2 and all(mount.endswith(",readonly") for mount in mounts)
    assert "--rm" not in create
    variable = "SHEET_MANAGER_LAB_RESULTS=/tmp/sheet-manager-results"
    assert create[create.index(variable) - 1] == "--env"
    assert create[-2].startswith("sheet-manager-ci:26.8.2.2-") and create[-1] == "--ordinary-use"
    (results,) = (tmp_path / "test-results" / "current-26.8").glob("ordinary-use-*")
    assert docker.commands[3][-1] == str(results)


def test_a_failed_walk_ends_with_a_message_naming_its_results(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    lab(monkeypatch, tmp_path, "--ordinary-use", "--skip-build")
    docker = Docker({"start": 1})
    monkeypatch.setattr(cli.subprocess, "run", docker)
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    (results,) = (tmp_path / "test-results" / "current-26.8").glob("ordinary-use-*")
    assert str(stopped.value.code).startswith("The ordinary-use walk failed (exit status 1)")
    assert str(results / "walk-results.json") in str(stopped.value.code)
    assert docker.verbs()[-2:] == ["cp", "rm"]

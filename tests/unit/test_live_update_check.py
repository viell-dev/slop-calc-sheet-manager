"""Offline controls for the post-publication lab runner."""

import hashlib

import pytest

from tools.live_update_check import (
    FEEDS,
    Deployment,
    Offer,
    arguments,
    asset_url,
    verify_checksum,
    verify_deployment,
    verify_offers,
)


def test_update_arguments() -> None:
    assert arguments(["0.9.9", "0.10.0", "--skip-build"]) == ("0.9.9", "0.10.0", False, True)
    assert arguments(["0.9.9", "0.10.0", "--prerelease"]) == ("0.9.9", "0.10.0", True, False)


@pytest.mark.parametrize(
    "argv", [[], ["0.1.0", "0.1.0"], ["1.0.0", "0.1.0"], ["0.1.0-rc", "0.1.0"], ["0.1", "0.1.0"]]
)
def test_refuse_bad_versions(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as failure:
        arguments(argv)
    assert failure.value.code == 2
    assert "error:" in capsys.readouterr().err


def test_checksum_binds_public_bytes_and_filename() -> None:
    filename = "sheet-manager-0.1.0.oxt"
    package = b"synthetic OXT"
    digest = hashlib.sha256(package).hexdigest()
    sidecar = f"{digest}  {filename}\n".encode()
    assert verify_checksum(filename, package, sidecar) == digest
    for name, data, receipt in (
        (filename, package + b"corruption", sidecar),
        ("wrong.oxt", package, sidecar),
        (filename, package, sidecar + sidecar),
    ):
        with pytest.raises(ValueError, match="SHA-256"):
            verify_checksum(name, data, receipt)


def test_feed_offers_are_channel_correct_and_match_the_asset() -> None:
    version, minimum = "0.1.0", "26.2.1"
    offer: Offer = {"version": version, "minimum": minimum, "download": asset_url(version)}
    stable = {"stable": [offer], "prerelease": [offer]}
    candidate = {"stable": [], "prerelease": [offer]}
    verify_offers(stable, version, minimum, prerelease=False)
    verify_offers(candidate, version, minimum, prerelease=True)
    with pytest.raises(ValueError, match="stable feed"):
        verify_offers(candidate, version, minimum, prerelease=False)
    with pytest.raises(ValueError, match="stable feed"):
        verify_offers(stable, version, minimum, prerelease=True)
    with pytest.raises(ValueError, match="prerelease feed"):
        verify_offers({"stable": [offer], "prerelease": []}, version, minimum, prerelease=False)
    bad: Offer = {**offer, "download": asset_url("0.0.12")}
    with pytest.raises(ValueError, match="stable feed"):
        verify_offers({"stable": [bad], "prerelease": [offer]}, version, minimum, prerelease=False)


def test_deployment_must_have_one_exact_version_and_working_factory() -> None:
    state: Deployment = {
        "deployed_versions": ["0.1.0"],
        "update_urls": [[FEEDS["stable"]]],
        "panel_factory_loads": True,
    }
    verify_deployment("0.1.0", state)
    for versions in ([], ["0.0.12"], ["0.0.12", "0.1.0"]):
        with pytest.raises(ValueError, match="Expected deployed"):
            verify_deployment("0.1.0", {**state, "deployed_versions": versions})
    with pytest.raises(ValueError, match="factory"):
        verify_deployment("0.1.0", {**state, "panel_factory_loads": False})
    with pytest.raises(ValueError, match="feed URL"):
        verify_deployment("0.1.0", {**state, "update_urls": [[FEEDS["prerelease"]]]})

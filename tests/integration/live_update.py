"""Inspect the live feeds and upgrade the installed extension in one private lab profile.

Invoked by tools/live_update_check.py with already verified public OXTs. This measures the
real UNO provider and unopkg replacement, while update_dialog.py covers the dialog itself.
"""

import argparse
import json
import sys
import tempfile
import traceback
from pathlib import Path

from run import FACTORY, office_session

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from live_update_check import (  # noqa: E402
    FEEDS,
    Deployment,
    Offer,
    verify_deployment,
    verify_offers,
)
from release_data import IDENTIFIER, LO, UPDATE, XLINK  # noqa: E402


def deployment(context) -> Deployment:
    manager = context.getValueByName("/singletons/com.sun.star.deployment.ExtensionManager")
    packages = [
        package
        for package in manager.getDeployedExtensions("user", None, None)
        if package.getIdentifier().Value == IDENTIFIER
    ]
    factory = context.ServiceManager.createInstanceWithContext(FACTORY, context)
    return {
        "deployed_versions": [package.getVersion() for package in packages],
        "update_urls": [list(package.getUpdateInformationURLs()) for package in packages],
        "panel_factory_loads": factory is not None,
    }


def offers(context) -> dict[str, list[Offer]]:
    services = context.ServiceManager
    provider = services.createInstanceWithContext(
        "com.sun.star.deployment.UpdateInformationProvider", context
    )
    xpath = services.createInstanceWithContext("com.sun.star.xml.xpath.XPathAPI", context)
    xpath.registerNS("u", UPDATE)
    xpath.registerNS("lo", LO)
    xpath.registerNS("xlink", XLINK)

    def value(node, expression: str) -> str:
        return str(xpath.selectSingleNode(node, expression).getNodeValue())

    return {
        channel: [
            {
                "version": value(node, "/u:description/u:version/@value"),
                "minimum": value(
                    node, "/u:description/u:dependencies/lo:LibreOffice-minimal-version/@value"
                ),
                "download": value(node, "/u:description/u:update-download/u:src/@xlink:href"),
            }
            for node in provider.getUpdateInformation((url,), IDENTIFIER)
        ]
        for channel, url in FEEDS.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("older")
    parser.add_argument("newer")
    parser.add_argument("minimum")
    parser.add_argument("--prerelease", action="store_true")
    args = parser.parse_args()
    output = Path("/tmp/live-results")
    output.mkdir()
    program = Path("/opt/lo/program")
    result: dict[str, object] = {}
    failed = False
    try:
        with tempfile.TemporaryDirectory(prefix="sheet-manager-live-") as directory:
            profile = Path(directory) / "profile"
            for stage, version in (("older", args.older), ("newer", args.newer)):
                record: dict[str, object] = {}
                result[stage] = record
                logs = output / stage
                logs.mkdir()
                package = Path(f"/packages/sheet-manager-{version}.oxt")
                with office_session(
                    program,
                    package,
                    logs,
                    record,
                    headless=True,
                    profile_directory=profile,
                    startup_attempts=1,
                ) as (context, _desktop, _directory):
                    # Catch UNO exceptions here so contextmanager does not rewrite their traceback.
                    try:
                        state = deployment(context)
                        record["deployment"] = state
                        verify_deployment(version, state)
                        if stage == "older":
                            found = offers(context)
                            record["offers"] = found
                            verify_offers(
                                found, args.newer, args.minimum, prerelease=args.prerelease
                            )
                    except Exception:
                        record["error"] = traceback.format_exc()
                if "error" in record:
                    print(record["error"], file=sys.stderr)
                    failed = True
                    break
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
        failed = True
    (output / "live.json").write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())

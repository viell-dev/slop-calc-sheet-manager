"""Private profiles keep the Windows application updater disabled before launch."""

from pathlib import Path
from xml.dom import minidom
from xml.etree import ElementTree

import pytest

from tests.unit.source_methods import function

OOR = "{http://openoffice.org/2001/registry}"
UPDATE_PATH = "/org.openoffice.Office.Update/Update"


@pytest.mark.parametrize("existing", [False, True])
def test_disable_application_updater(tmp_path: Path, existing: bool) -> None:
    disable = function(
        "tests/integration/run.py",
        "disable_application_updater",
        {"Path": Path, "minidom": minidom},
    )
    registry = tmp_path / "user" / "registrymodifications.xcu"
    if existing:
        registry.parent.mkdir()
        registry.write_text(
            f"""<oor:items xmlns:oor="{OOR[1:-1]}" xmlns:xs="http://www.w3.org/2001/XMLSchema">
<item oor:path="{UPDATE_PATH}">
  <prop oor:name="Enabled" oor:op="fuse"><value>true</value></prop>
  <prop oor:name="LastUpdateTime" oor:op="fuse"><value oor:type="xs:long">1</value></prop>
</item>
</oor:items>""",
            encoding="utf-8",
        )
    disable(tmp_path)
    disable(tmp_path)
    root = ElementTree.parse(registry).getroot()
    path = f"./item[@{OOR}path='{UPDATE_PATH}']/prop"
    settings = {prop.attrib[OOR + "name"]: prop.findtext("value") for prop in root.findall(path)}
    assert settings == (
        {"LastUpdateTime": "1", "Enabled": "false"} if existing else {"Enabled": "false"}
    )
    assert len(root.findall(path)) == len(settings)
    if existing:
        assert 'xmlns:xs="http://www.w3.org/2001/XMLSchema"' in registry.read_text("utf-8")

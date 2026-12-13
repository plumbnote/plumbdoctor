"""The Microsoft Store MSIX packaging: manifest and staging. makeappx itself runs in release CI."""

import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from plumbdoctor import __version__

ROOT = Path(__file__).resolve().parent.parent
msix = runpy.run_path(str(ROOT / "packaging" / "make_msix.py"), run_name="make_msix")
NS = {"m": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
      "uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10",
      "rescap": "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"}


def test_manifest_defaults_are_the_placeholder_identity():
    root = ET.fromstring(msix["manifest"]({}))
    identity = root.find("m:Identity", NS)
    assert identity.get("Name") == "Plumbnote.PlumbDoctor"
    assert identity.get("Publisher") == "CN=Plumbnote"
    assert identity.get("Version") == f"{__version__}.0"
    assert root.find("m:Properties/m:PublisherDisplayName", NS).text == "Plumbnote"
    app = root.find("m:Applications/m:Application", NS)
    assert app.get("Executable") == "plumbdoctor-gui.exe"
    assert app.get("EntryPoint") == "Windows.FullTrustApplication"
    assert root.find("m:Capabilities/rescap:Capability", NS).get("Name") == "runFullTrust"
    assert "{{" not in msix["manifest"]({})


def test_manifest_takes_partner_center_values_and_escapes_them():
    env = {"MSIX_IDENTITY_NAME": "12345Plumbnote.PlumbDoctor",
           "MSIX_PUBLISHER": 'CN=ABC-123, O="Plumb & Co"',
           "MSIX_PUBLISHER_DISPLAY_NAME": ""}  # an unset repo variable arrives empty
    root = ET.fromstring(msix["manifest"](env))
    identity = root.find("m:Identity", NS)
    assert identity.get("Name") == "12345Plumbnote.PlumbDoctor"
    assert identity.get("Publisher") == 'CN=ABC-123, O="Plumb & Co"'
    assert root.find("m:Properties/m:PublisherDisplayName", NS).text == "Plumbnote"


def test_stage_adds_manifest_and_logos(tmp_path):
    image = pytest.importorskip("PIL.Image")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "plumbdoctor-gui.exe").write_bytes(b"MZ")
    staging = tmp_path / "staging"
    msix["stage"](str(dist), str(staging), {})
    assert (staging / "plumbdoctor-gui.exe").exists()
    ET.parse(staging / "AppxManifest.xml")
    for name, edge in msix["LOGOS"].items():
        with image.open(staging / "Assets" / name) as logo:
            assert logo.size == (edge, edge)


def test_stage_refuses_a_missing_build(tmp_path):
    with pytest.raises(SystemExit, match="build.ps1"):
        msix["stage"](str(tmp_path), str(tmp_path / "staging"), {})


def test_release_uploads_the_msix_artifact():
    release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "packaging/make_msix.py" in release and "name: plumbdoctor-msix" in release

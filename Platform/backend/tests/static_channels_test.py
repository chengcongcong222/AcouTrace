import shutil
import pytest

from ns3_factory_backend import static_channels as channels
from ns3_factory_backend.catalog import CatalogError


def test_verified_publish_is_immutable_and_idempotent(tmp_path):
    asset = next(iter(channels.PINS))
    assert all(i["state"] == "Available" for i in channels.catalog(tmp_path))
    result = channels.publish(tmp_path, asset, 1)
    assert result == channels.publish(tmp_path, asset, 1)
    assert result[0]["state"] == "Published"
    taps = tmp_path / asset / "1/taps.c128le"
    taps.write_bytes(b"corrupt")
    with pytest.raises(CatalogError):
        channels.publish(tmp_path, asset, 1)
    assert taps.read_bytes() == b"corrupt"
    assert channels.catalog(tmp_path)[0]["state"] == "Invalid"


@pytest.mark.parametrize("name", ["external.json", "provenance.json", "taps.c128le"])
def test_corrupt_sources_leave_no_publication(name, tmp_path, monkeypatch):
    asset = next(iter(channels.PINS))
    root = tmp_path / "source"
    shutil.copytree(channels.SOURCE / asset, root / asset)
    monkeypatch.setattr(channels, "SOURCE", root)
    (root / asset / "1" / name).write_bytes(b"broken")
    with pytest.raises(CatalogError):
        channels.publish(tmp_path / 'published', asset, 1)
    assert not (tmp_path / 'published').exists()


@pytest.mark.parametrize("asset, version", [("green", 1), ("../", 1), (next(iter(channels.PINS)), 2)])
def test_only_supported_assets(asset, version, tmp_path):
    with pytest.raises(CatalogError):
        channels.publish(tmp_path, asset, version)

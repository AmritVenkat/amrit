"""The exe once kept the first icon for days: the build script must look at the icons again."""

from pathlib import Path


def test_a_new_icon_rebuilds_the_exe():
    text = (Path(__file__).resolve().parents[1] / "desktop/build.rs").read_text(encoding="utf-8")
    assert "cargo:rerun-if-changed=icons" in text

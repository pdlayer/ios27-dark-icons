#!/usr/bin/env python3
"""
Sync generated iOS 27 Dark icons and XML manifests into android-app/ (CandyBar).
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DRAWABLE = ROOT / "output" / "drawable-nodpi"
OUT_DRAWABLE_XML = ROOT / "output" / "drawable"
OUT_XML = ROOT / "output" / "xml"
OUT_VALUES = ROOT / "output" / "values"

ANDROID_RES = ROOT / "android-app" / "app" / "src" / "main" / "res"
ANDROID_ASSETS = ROOT / "android-app" / "app" / "src" / "main" / "assets"


def main() -> None:
    target_nodpi = ANDROID_RES / "drawable-nodpi"
    target_nodpi.mkdir(parents=True, exist_ok=True)
    for old in target_nodpi.glob("*.png"):
        old.unlink()

    pngs = sorted(OUT_DRAWABLE.glob("*.png"))
    for p in pngs:
        shutil.copy2(p, target_nodpi / p.name)

    if OUT_DRAWABLE_XML.exists():
        target_drawable = ANDROID_RES / "drawable"
        target_drawable.mkdir(parents=True, exist_ok=True)
        for xml_p in OUT_DRAWABLE_XML.glob("*.xml"):
            shutil.copy2(xml_p, target_drawable / xml_p.name)

    target_xml = ANDROID_RES / "xml"
    target_xml.mkdir(parents=True, exist_ok=True)
    ANDROID_ASSETS.mkdir(parents=True, exist_ok=True)

    for xml_name in ("appfilter.xml", "drawable.xml"):
        src = OUT_XML / xml_name
        shutil.copy2(src, target_xml / xml_name)
        shutil.copy2(src, ANDROID_ASSETS / xml_name)

    target_values = ANDROID_RES / "values"
    target_values.mkdir(parents=True, exist_ok=True)
    if (OUT_VALUES / "icon_pack.xml").exists():
        shutil.copy2(OUT_VALUES / "icon_pack.xml", target_values / "icon_pack.xml")

    # Set app launcher icon from bugdroid_default.png (or first icon) across mipmap dirs
    launcher_src = OUT_DRAWABLE / "bugdroid_default.png"
    if launcher_src.exists():
        for mipmap_dir in ANDROID_RES.glob("mipmap-*"):
            for fname in ("ic_launcher.png", "ic_launcher_round.png"):
                dest = mipmap_dir / fname
                if dest.exists() or mipmap_dir.name == "mipmap-xxxhdpi":
                    shutil.copy2(launcher_src, dest)

    print(f"Synced {len(pngs)} PNGs + appfilter.xml + drawable.xml + icon_pack.xml to android-app/")


if __name__ == "__main__":
    main()

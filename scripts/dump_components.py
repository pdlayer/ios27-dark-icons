#!/usr/bin/env python3
"""
Text-only ADB ComponentInfo dumper.
Queries MAIN/LAUNCHER activities from a connected Android device and writes assets/device_components.json.
NEVER pulls APKs or icon images from the device.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_FILE = ROOT / "assets" / "device_components.json"


def main() -> None:
    out = subprocess.run(
        ["adb", "shell", "cmd package query-activities --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    components: dict[str, list[str]] = {}
    for line in out.splitlines():
        line = line.strip()
        m = re.match(r"^([a-zA-Z0-9._]+)/([a-zA-Z0-9._$]+)$", line)
        if not m:
            continue
        pkg, act = m.group(1), m.group(2)
        if act.startswith("."):
            act = pkg + act
        comp = f"ComponentInfo{{{pkg}/{act}}}"
        components.setdefault(pkg, [])
        if comp not in components[pkg]:
            components[pkg].append(comp)

    sorted_components = {pkg: sorted(comps) for pkg, comps in sorted(components.items())}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(sorted_components, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(sorted_components)} package ComponentInfo mappings to {OUT_FILE}")


if __name__ == "__main__":
    main()

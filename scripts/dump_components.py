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
        ["adb", "shell", "cmd package query-activities -a android.intent.action.MAIN -c android.intent.category.LAUNCHER"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    components: dict[str, list[str]] = {}
    current_pkg: str | None = None
    for line in out.splitlines():
        line = line.strip()
        m_pkg = re.match(r"packageName=(\S+)", line)
        if m_pkg:
            current_pkg = m_pkg.group(1)
            continue
        m_name = re.match(r"name=(\S+)", line)
        if m_name and current_pkg:
            act = m_name.group(1)
            if act.startswith("."):
                act = current_pkg + act
            comp = f"ComponentInfo{{{current_pkg}/{act}}}"
            components.setdefault(current_pkg, [])
            if comp not in components[current_pkg]:
                components[current_pkg].append(comp)
            current_pkg = None

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(components, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(components)} package ComponentInfo mappings to {OUT_FILE}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Fetch official multi-color SVG sources declared in catalog/icons.json
from homarr-labs/dashboard-icons, selfhst/icons, glincker/thesvg, and direct URLs.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "catalog" / "icons.json"
SVG_DIR = ROOT / "assets" / "sources" / "svg"
LOCAL_DIR = ROOT / "assets" / "sources" / "local"
SOURCES_CACHE_PATH = SVG_DIR / ".sources.json"

DASHBOARD_ICONS_BASE = "https://raw.githubusercontent.com/homarr-labs/dashboard-icons/main/svg"
SELFHST_BASE = "https://raw.githubusercontent.com/selfhst/icons/main/svg"
THESVG_BASE = "https://cdn.jsdelivr.net/gh/glincker/thesvg@main/public/icons"


def download(url: str, dest: Path) -> None:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ios27-dark-icons/1.0 (https://github.com/ios27-dark-icons)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        dest.write_bytes(resp.read())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Re-download all SVGs even if cached")
    args = parser.parse_args()

    SVG_DIR.mkdir(parents=True, exist_ok=True)
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    sources_cache: dict[str, str] = {}
    if SOURCES_CACHE_PATH.exists():
        sources_cache = json.loads(SOURCES_CACHE_PATH.read_text(encoding="utf-8"))

    errors: list[str] = []
    tasks: list[tuple[str, str, str, Path]] = []
    cached = 0
    local_ok = 0

    for entry in catalog:
        icon_id = entry["id"]
        src = entry["source"]
        provider, slug = src.split(":", 1)

        if provider == "local":
            local_path = LOCAL_DIR / slug
            if not local_path.exists():
                errors.append(f"{icon_id}: missing local file {local_path}")
            else:
                local_ok += 1
            continue

        dest = SVG_DIR / f"{icon_id}.svg"
        if not args.force and dest.exists() and dest.stat().st_size > 0 and sources_cache.get(icon_id) == src:
            cached += 1
            continue

        if provider == "dashboard-icons":
            url = f"{DASHBOARD_ICONS_BASE}/{slug}.svg"
        elif provider == "selfhst":
            url = f"{SELFHST_BASE}/{slug}.svg"
        elif provider == "thesvg":
            url = f"{THESVG_BASE}/{slug}/default.svg"
        elif provider == "url":
            url = slug
        else:
            errors.append(f"{icon_id}: unknown provider '{provider}'")
            continue

        tasks.append((icon_id, src, url, dest))

    downloaded = 0
    if tasks:
        with ThreadPoolExecutor(max_workers=12) as pool:
            fut_map = {pool.submit(download, url, dest): (icon_id, src, url) for icon_id, src, url, dest in tasks}
            for fut in as_completed(fut_map):
                icon_id, src, url = fut_map[fut]
                try:
                    fut.result()
                    sources_cache[icon_id] = src
                    downloaded += 1
                    print(f"  [OK] {icon_id}.svg <- {src}")
                except (urllib.error.URLError, TimeoutError) as exc:
                    errors.append(f"{icon_id} ({url}): {exc}")

    SOURCES_CACHE_PATH.write_text(json.dumps(sources_cache, indent=2), encoding="utf-8")
    print(f"Fetch complete: downloaded={downloaded}, cached={cached}, local={local_ok}, errors={len(errors)}")
    if errors:
        for e in errors:
            print("  [ERR]", e)
        raise SystemExit(1)


if __name__ == "__main__":
    main()

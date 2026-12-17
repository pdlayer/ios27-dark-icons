#!/usr/bin/env python3
"""
iOS 27 Dark Icon Pack — Official SVG Pipeline Renderer.

Reads:
- catalog/icons.json
- assets/sources/svg/<id>.svg (from homarr-labs/dashboard-icons, selfhst/icons, glincker/thesvg, Wikimedia)
- assets/sources/local/ (curated local official assets)
- assets/device_components.json (optional text-only ComponentInfo mappings)

Outputs:
- output/drawable-nodpi/ (192x192 PNGs + iconback/iconmask/iconupon + calendar_1..31)
- output/xml/appfilter.xml, output/xml/drawable.xml, output/values/icon_pack.xml
- preview/contact_sheet.png + preview/page_1.png..page_N.png
"""

from __future__ import annotations

import argparse
import colorsys
from concurrent.futures import ThreadPoolExecutor
import json
import math
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "catalog" / "icons.json"
SVG_DIR = ROOT / "assets" / "sources" / "svg"
LOCAL_DIR = ROOT / "assets" / "sources" / "local"
DEVICE_COMPONENTS_PATH = ROOT / "assets" / "device_components.json"
SVG_RENDER_SCRIPT = ROOT / "scripts" / "svg_render.mjs"

OUT_DRAWABLE = ROOT / "output" / "drawable-nodpi"
OUT_DRAWABLE_XML = ROOT / "output" / "drawable"
OUT_XML = ROOT / "output" / "xml"
OUT_VALUES = ROOT / "output" / "values"
PREVIEW_DIR = ROOT / "preview"

ICON_SIZE = 192
SUPERSAMPLE = 4
RENDER_SIZE = ICON_SIZE * SUPERSAMPLE  # 768x768


def create_squircle_mask(size: int, margin: int = 0, exponent: float = 4.6) -> Image.Image:
    """Create a smooth superellipse (iOS squircle) grayscale mask."""
    mask = Image.new("L", (size, size), 0)
    half = size / 2.0
    radius = half - margin
    px = mask.load()

    for y in range(size):
        dy = abs((y + 0.5) - half) / radius
        if dy >= 1.0:
            continue
        dy_p = dy ** exponent
        for x in range(size):
            dx = abs((x + 0.5) - half) / radius
            if dx >= 1.0:
                continue
            val = dx ** exponent + dy_p
            if val <= 1.0:
                dist = (1.0 - val) * radius
                px[x, y] = min(255, max(0, int(dist * 180)))
    return mask


def create_dark_squircle_base(size: int = RENDER_SIZE) -> tuple[Image.Image, Image.Image, Image.Image]:
    """Uniform iOS Dark Mode squircle (#313131 -> #141414), mask, and transparent iconupon."""
    margin = int(size * 0.04)
    mask = create_squircle_mask(size, margin=margin, exponent=4.6)

    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad = Image.new("RGBA", (size, size))
    gpx = grad.load()
    top_rgb = (49, 49, 49)
    bot_rgb = (20, 20, 20)
    for y in range(size):
        t = y / (size - 1)
        r = int(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * t)
        g = int(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * t)
        b = int(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * t)
        for x in range(size):
            gpx[x, y] = (r, g, b, 255)

    bg.paste(grad, (0, 0), mask)

    # Proper RGBA DST_OUT mask: transparent inside squircle (0,0,0,0), opaque black outside (0,0,0,255)
    dst_out_mask = Image.new("RGBA", (size, size), (0, 0, 0, 255))
    m_px = mask.load()
    d_px = dst_out_mask.load()
    for y in range(size):
        for x in range(size):
            d_px[x, y] = (0, 0, 0, 255 - m_px[x, y])

    upon = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    return bg, dst_out_mask, upon


def rasterize_svg(svg_path: Path, target_size: int = 600) -> Image.Image:
    """Optimize with svgo and rasterize with @resvg/resvg-js."""
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        subprocess.run(
            ["node", str(SVG_RENDER_SCRIPT), str(svg_path), str(tmp_path), str(target_size)],
            check=True,
            capture_output=True,
            text=True,
        )
        return Image.open(tmp_path).convert("RGBA")
    finally:
        tmp_path.unlink(missing_ok=True)


def adapt_dark_achromatic(glyph: Image.Image) -> tuple[Image.Image, bool]:
    """
    Preserve 100% of multi-color and bright glyphs untouched.
    Only lift purely dark achromatic glyphs (mean luminance < 50 & 90th-pct saturation < 0.20)
    to #F5F5F7 so they stay legible on #313131 -> #141414.
    """
    rgba = glyph.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    lums: list[float] = []
    sats: list[float] = []
    step = max(1, (w * h) // 4000)
    idx = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 128:
                if idx % step == 0:
                    lum = 0.299 * r + 0.587 * g + 0.114 * b
                    _, sat, _ = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                    lums.append(lum)
                    sats.append(sat)
                idx += 1

    if not lums:
        return rgba, False

    mean_lum = sum(lums) / len(lums)
    sats.sort()
    p90_sat = sats[min(len(sats) - 1, int(len(sats) * 0.90))]

    if mean_lum < 50.0 and p90_sat < 0.20:
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a > 0:
                    px[x, y] = (245, 245, 247, a)
        return rgba, True

    return rgba, False


def compute_optical_scale(glyph: Image.Image) -> float:
    """Compute area-equalized optical scale (0.49..0.59) so dense and sparse glyphs share uniform visual weight."""
    w, h = glyph.size
    px = glyph.load()
    opaque = 0
    for y in range(h):
        for x in range(w):
            if px[x, y][3] > 64:
                opaque += 1
    fill_ratio = opaque / max(1, w * h)
    aspect = min(w, h) / max(1, max(w, h))
    effective_fill = max(0.16, fill_ratio * aspect)
    target_area = 0.195
    raw_scale = math.sqrt(target_area / effective_fill)
    return max(0.49, min(0.59, raw_scale))


def strip_kaspi_white(img: Image.Image) -> Image.Image:
    """Strip white background & white cutout silhouettes from official Kaspi logo."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a < 140:
                px[x, y] = (255, 69, 58, 0)
                continue
            redness = r - (g + b) // 2
            if redness < 25:
                px[x, y] = (255, 69, 58, 0)
            elif redness < 80:
                px[x, y] = (255, 69, 58, int(a * (redness - 25) / 55))
            else:
                px[x, y] = (255, 69, 58, a)
    bbox = rgba.getbbox()
    return rgba.crop(bbox) if bbox else rgba


def compose_icon(base: Image.Image, upon: Image.Image, glyph: Image.Image, scale: float) -> Image.Image:
    """Composite a glyph centered onto the dark squircle base and downsample to 192x192."""
    canvas = base.copy()
    max_dim = int(RENDER_SIZE * scale)
    gw, gh = glyph.size
    ratio = min(max_dim / gw, max_dim / gh)
    new_size = (max(1, int(gw * ratio)), max(1, int(gh * ratio)))
    resized = glyph.resize(new_size, Image.Resampling.LANCZOS)

    x = (RENDER_SIZE - new_size[0]) // 2
    y = (RENDER_SIZE - new_size[1]) // 2
    canvas.alpha_composite(resized, (x, y))
    canvas.alpha_composite(upon)
    return canvas.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)


def generate_calendar_icons(base: Image.Image, upon: Image.Image, force: bool = False) -> None:
    """Generate 31 dynamic calendar icons via SVG + resvg (skipped if already present unless force=True)."""
    if not force and all((OUT_DRAWABLE / f"calendar_{d}.png").exists() for d in range(1, 32)):
        return

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_svg = Path(tmpdir) / "cal.svg"
        for day in range(1, 32):
            svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <rect x="64" y="42" width="128" height="10" rx="5" fill="#FF453A"/>
  <text x="128" y="180" text-anchor="middle" font-family="Montserrat, DejaVu Sans, sans-serif" font-weight="700" font-size="136" fill="#F5F5F7">{day}</text>
</svg>"""
            tmp_svg.write_text(svg, encoding="utf-8")
            glyph = rasterize_svg(tmp_svg, int(RENDER_SIZE * 0.84))
            icon = compose_icon(base, upon, glyph, scale=0.84)
            icon.save(OUT_DRAWABLE / f"calendar_{day}.png")


def generate_dynamic_clock_layers() -> None:
    """Generate 4 separate 192x192 layers + layer-list XML for Android <dynamic-clock>."""
    raw_dial = LOCAL_DIR / "ios_clock_dial_raw.png"
    if not raw_dial.exists():
        return

    OUT_DRAWABLE_XML.mkdir(parents=True, exist_ok=True)
    margin = int(RENDER_SIZE * 0.04)
    inner_size = RENDER_SIZE - 2 * margin
    sq_mask = create_squircle_mask(RENDER_SIZE, margin=margin, exponent=4.6)

    dial_img = Image.open(raw_dial).convert("RGBA").resize((inner_size, inner_size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (RENDER_SIZE, RENDER_SIZE), (0, 0, 0, 0))
    canvas.paste(dial_img, (margin, margin))
    dial_out = Image.new("RGBA", (RENDER_SIZE, RENDER_SIZE), (0, 0, 0, 0))
    dial_out.paste(canvas, (0, 0), sq_mask)
    dial_out.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS).save(OUT_DRAWABLE / "ios_clock_dial.png")

    cx = cy = RENDER_SIZE / 2.0

    def draw_hand_layer(deg_from_12: float, length: float, tail: float, width: float, color: tuple, cap: bool = False) -> Image.Image:
        layer = Image.new("RGBA", (RENDER_SIZE, RENDER_SIZE), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        rad = math.radians(deg_from_12 - 90.0)
        x1 = cx - tail * math.cos(rad)
        y1 = cy - tail * math.sin(rad)
        x2 = cx + length * math.cos(rad)
        y2 = cy + length * math.sin(rad)
        d.line([(x1, y1), (x2, y2)], fill=color, width=int(width))
        r = width / 2.0
        d.ellipse([x1 - r, y1 - r, x1 + r, y1 + r], fill=color)
        d.ellipse([x2 - r, y2 - r, x2 + r, y2 + r], fill=color)
        if cap:
            ro = RENDER_SIZE * 0.020
            ri = RENDER_SIZE * 0.010
            d.ellipse([cx - ro, cy - ro, cx + ro, cy + ro], fill=color)
            d.ellipse([cx - ri, cy - ri, cx + ri, cy + ri], fill=(20, 20, 22, 255))
        return layer.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)

    # 10:09:30 default orientation matching <dynamic-clock defaultHour="10" defaultMinute="9" defaultSecond="30">
    draw_hand_layer(304.5, inner_size * 0.21, 0, inner_size * 0.024, (245, 245, 247, 255)).save(OUT_DRAWABLE / "ios_clock_hour.png")
    draw_hand_layer(54.0, inner_size * 0.32, 0, inner_size * 0.018, (245, 245, 247, 255)).save(OUT_DRAWABLE / "ios_clock_minute.png")
    draw_hand_layer(180.0, inner_size * 0.35, inner_size * 0.07, inner_size * 0.008, (255, 159, 10, 255), cap=True).save(OUT_DRAWABLE / "ios_clock_second.png")

    live_xml = """<?xml version="1.0" encoding="utf-8"?>
<layer-list xmlns:android="http://schemas.android.com/apk/res/android">
    <item android:drawable="@drawable/ios_clock_dial" />
    <item>
        <rotate
            android:drawable="@drawable/ios_clock_hour"
            android:pivotX="50%"
            android:pivotY="50%" />
    </item>
    <item>
        <rotate
            android:drawable="@drawable/ios_clock_minute"
            android:pivotX="50%"
            android:pivotY="50%" />
    </item>
    <item>
        <rotate
            android:drawable="@drawable/ios_clock_second"
            android:pivotX="50%"
            android:pivotY="50%" />
    </item>
</layer-list>
"""
    (OUT_DRAWABLE_XML / "ios_clock_live.xml").write_text(live_xml, encoding="utf-8")


def render_single_entry(entry: dict, base: Image.Image, upon: Image.Image) -> tuple[str, str, bool]:
    icon_id = entry["id"]
    label = entry["label"]
    provider, slug = entry["source"].split(":", 1)
    was_lifted = False

    if entry.get("full_bleed_ios"):
        src = LOCAL_DIR / slug
        margin = int(RENDER_SIZE * 0.04)
        inner_size = RENDER_SIZE - 2 * margin
        img = Image.open(src).convert("RGBA").resize((inner_size, inner_size), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (RENDER_SIZE, RENDER_SIZE), (0, 0, 0, 0))
        canvas.paste(img, (margin, margin))
        sq_mask = create_squircle_mask(RENDER_SIZE, margin=margin, exponent=4.6)
        out_img = Image.new("RGBA", (RENDER_SIZE, RENDER_SIZE), (0, 0, 0, 0))
        out_img.paste(canvas, (0, 0), sq_mask)
        out_img.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS).save(OUT_DRAWABLE / f"{icon_id}.png")
        return icon_id, label, False

    if entry.get("full_bleed_overlay"):
        src = LOCAL_DIR / slug
        margin = int(RENDER_SIZE * 0.04)
        inner_size = RENDER_SIZE - 2 * margin
        fg = Image.open(src).convert("RGBA").resize((inner_size, inner_size), Image.Resampling.LANCZOS)
        canvas = base.copy()
        overlay = Image.new("RGBA", (RENDER_SIZE, RENDER_SIZE), (0, 0, 0, 0))
        overlay.paste(fg, (margin, margin))
        sq_mask = create_squircle_mask(RENDER_SIZE, margin=margin, exponent=4.6)
        clipped_fg = Image.new("RGBA", (RENDER_SIZE, RENDER_SIZE), (0, 0, 0, 0))
        clipped_fg.paste(overlay, (0, 0), sq_mask)
        canvas.alpha_composite(clipped_fg)
        canvas.alpha_composite(upon)
        canvas.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS).save(OUT_DRAWABLE / f"{icon_id}.png")
        return icon_id, label, False

    if provider == "local":
        src = LOCAL_DIR / slug
        if icon_id == "kaspi":
            glyph = strip_kaspi_white(Image.open(src))
        elif src.suffix.lower() == ".svg":
            glyph = rasterize_svg(src, 600)
            bbox = glyph.getbbox()
            if bbox:
                glyph = glyph.crop(bbox)
        else:
            glyph = Image.open(src).convert("RGBA")
            bbox = glyph.getbbox()
            if bbox:
                glyph = glyph.crop(bbox)
    else:
        svg_path = SVG_DIR / f"{icon_id}.svg"
        glyph = rasterize_svg(svg_path, 600)
        bbox = glyph.getbbox()
        if bbox:
            glyph = glyph.crop(bbox)
        glyph, was_lifted = adapt_dark_achromatic(glyph)

    scale = float(entry["scale"]) if "scale" in entry else compute_optical_scale(glyph)
    compose_icon(base, upon, glyph, scale=scale).save(OUT_DRAWABLE / f"{icon_id}.png")
    return icon_id, label, was_lifted


def write_android_xmls(catalog: list[dict]) -> None:
    OUT_XML.mkdir(parents=True, exist_ok=True)
    OUT_VALUES.mkdir(parents=True, exist_ok=True)

    device_comps: dict[str, list[str]] = {}
    if DEVICE_COMPONENTS_PATH.exists():
        device_comps = json.loads(DEVICE_COMPONENTS_PATH.read_text(encoding="utf-8"))

    af_lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        "<resources>",
        '    <iconback img1="iconback" />',
        '    <iconmask img1="iconmask" />',
        '    <iconupon img1="iconupon" />',
        '    <scale factor="0.72" />',
        "",
        "    <!-- Generic Launcher Shortcuts -->",
        '    <item component=":BROWSER" drawable="samsung_browser" />',
        '    <item component=":CALCULATOR" drawable="ios_calculator" />',
        '    <item component=":CALENDAR" drawable="calendar_17" />',
        '    <item component=":CAMERA" drawable="ios_camera" />',
        '    <item component=":CLOCK" drawable="ios_clock" />',
        '    <item component=":CONTACTS" drawable="ios_contacts" />',
        '    <item component=":EMAIL" drawable="gmail" />',
        '    <item component=":GALLERY" drawable="ios_gallery" />',
        '    <item component=":PHONE" drawable="ios_phone" />',
        '    <item component=":SMS" drawable="google_messages" />',
        "",
        "    <!-- Dynamic Calendar -->",
        '    <calendar component="ComponentInfo{com.samsung.android.calendar/com.samsung.android.app.calendar.activity.MainActivity}" prefix="calendar_" />',
        '    <calendar component="ComponentInfo{com.google.android.calendar/com.android.calendar.AllInOneActivity}" prefix="calendar_" />',
        "",
        "    <!-- Dynamic Clock -->",
        '    <dynamic-clock drawable="ios_clock_live" hourLayerIndex="1" minuteLayerIndex="2" secondLayerIndex="3" defaultHour="10" defaultMinute="9" defaultSecond="30" />',
        "",
        "    <!-- Static Calendar Fallbacks (for launchers/Theme Park ignoring <calendar>) -->",
        '    <item component="ComponentInfo{com.samsung.android.calendar/com.samsung.android.app.calendar.activity.MainActivity}" drawable="calendar_17" />',
        '    <item component="ComponentInfo{com.google.android.calendar/com.android.calendar.AllInOneActivity}" drawable="calendar_17" />',
        "",
        "    <!-- Themed Apps -->",
    ]

    dr_lines = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>", '    <category title="All Icons" />']
    ip_lines = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>", '    <string-array name="icon_pack" translatable="false">']

    for entry in catalog:
        icon_id = entry["id"]
        af_drawable = "ios_clock_live" if icon_id == "ios_clock" else icon_id
        dr_lines.append(f'    <item drawable="{escape(icon_id)}" />')
        ip_lines.append(f"        <item>{escape(icon_id)}</item>")
        emitted: set[str] = set()
        for pkg in entry.get("packages", []):
            comps = device_comps.get(pkg, [])
            if comps:
                for comp in comps:
                    if comp not in emitted:
                        emitted.add(comp)
                        af_lines.append(f'    <item component="{escape(comp)}" drawable="{escape(af_drawable)}" />')
            else:
                comp = f"ComponentInfo{{{pkg}/{pkg}.MainActivity}}"
                if comp not in emitted:
                    emitted.add(comp)
                    af_lines.append(f'    <item component="{escape(comp)}" drawable="{escape(af_drawable)}" />')
        for comp in entry.get("components", []):
            if comp not in emitted:
                emitted.add(comp)
                af_lines.append(f'    <item component="{escape(comp)}" drawable="{escape(af_drawable)}" />')

    # System / iconless placeholder mapping (e.g. CorePatch)
    for comp in device_comps.get("org.lsposed.corepatch", []):
        af_lines.append(f'    <item component="{escape(comp)}" drawable="bugdroid_default" />')

    dr_lines.append('    <item drawable="bugdroid_default" />')
    ip_lines.append("        <item>bugdroid_default</item>")
    af_lines.append("</resources>")
    dr_lines.append("</resources>")
    ip_lines.extend(["    </string-array>", "</resources>"])

    (OUT_XML / "appfilter.xml").write_text("\n".join(af_lines) + "\n", encoding="utf-8")
    (OUT_XML / "drawable.xml").write_text("\n".join(dr_lines) + "\n", encoding="utf-8")
    (OUT_VALUES / "icon_pack.xml").write_text("\n".join(ip_lines) + "\n", encoding="utf-8")


def build_contact_sheet(entries: list[tuple[str, str]], out_path: Path, cols: int = 10) -> None:
    """Build a contact sheet PNG showing rendered icons in a clean dark grid."""
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    if not entries:
        return

    rows = math.ceil(len(entries) / cols)
    pad = 24
    label_h = 26
    cell_w = ICON_SIZE + pad
    cell_h = ICON_SIZE + pad + label_h

    sheet = Image.new("RGBA", (cols * cell_w + pad, rows * cell_h + pad), (12, 12, 14, 255))
    draw = ImageDraw.Draw(sheet)
    font_path = Path("/usr/share/fonts/julietaula-montserrat-fonts/Montserrat-Bold.otf")
    font = ImageFont.truetype(str(font_path), 14) if font_path.exists() else ImageFont.load_default()

    for idx, (drawable_name, label) in enumerate(entries):
        r, c = divmod(idx, cols)
        x = pad + c * cell_w
        y = pad + r * cell_h
        icon_path = OUT_DRAWABLE / f"{drawable_name}.png"
        if not icon_path.exists():
            continue
        icon = Image.open(icon_path).convert("RGBA")
        sheet.alpha_composite(icon, (x, y))

        short_lbl = label if len(label) <= 18 else label[:16] + ".."
        bbox = draw.textbbox((0, 0), short_lbl, font=font)
        tw = bbox[2] - bbox[0]
        draw.text((x + (ICON_SIZE - tw) // 2, y + ICON_SIZE + 6), short_lbl, fill=(200, 200, 210, 255), font=font)

    sheet.save(out_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force-calendar", action="store_true", help="Re-render calendar_1..31")
    args = parser.parse_args()

    OUT_DRAWABLE.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    print("1. Generating uniform iOS Dark Mode squircle (#313131 -> #141414)...")
    base, mask, upon = create_dark_squircle_base(RENDER_SIZE)
    base.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS).save(OUT_DRAWABLE / "iconback.png")
    mask.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS).save(OUT_DRAWABLE / "iconmask.png")
    upon.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS).save(OUT_DRAWABLE / "iconupon.png")

    preview_entries: list[tuple[str, str]] = []

    bugdroid_svg = LOCAL_DIR / "bugdroid_default.svg"
    if bugdroid_svg.exists():
        glyph = rasterize_svg(bugdroid_svg, 600)
        compose_icon(base, upon, glyph, scale=0.78).save(OUT_DRAWABLE / "bugdroid_default.png")
        preview_entries.append(("bugdroid_default", "Bugdroid"))

    print("2. Checking dynamic calendar & live clock icons...")
    generate_calendar_icons(base, upon, force=args.force_calendar)
    generate_dynamic_clock_layers()
    preview_entries.append(("calendar_17", "Calendar 17"))

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    print(f"3. Rendering {len(catalog)} official icons in parallel...")
    lifted_count = 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda e: render_single_entry(e, base, upon), catalog))

    for icon_id, label, was_lifted in results:
        if was_lifted:
            lifted_count += 1
            print(f"  [LIFTED] {icon_id} -> #F5F5F7")
        preview_entries.append((icon_id, label))

    write_android_xmls(catalog)

    # Remove old temporary previews and write contact_sheet.png + paginated 48-icon pages
    for old in PREVIEW_DIR.glob("page_*.png"):
        old.unlink()
    (PREVIEW_DIR / "batch2_preview.png").unlink(missing_ok=True)

    build_contact_sheet(preview_entries, PREVIEW_DIR / "contact_sheet.png", cols=10)
    per_page = 48
    for idx in range(0, len(preview_entries), per_page):
        page_num = (idx // per_page) + 1
        build_contact_sheet(preview_entries[idx : idx + per_page], PREVIEW_DIR / f"page_{page_num}.png", cols=8)

    print(f"Done! Rendered {len(catalog)} catalog icons (+ Bugdroid + 31 calendar), lifted_dark={lifted_count}")
    print(f"Contact sheet: {PREVIEW_DIR / 'contact_sheet.png'}")


if __name__ == "__main__":
    main()

# AGENTS.md — iOS 27 Dark Icon Pack (Android)

> Authoritative specification and engineering guidelines for building the **iOS 27 Dark Icon Pack** for Android. Every agent and contributor MUST follow these rules strictly.

---

## 1. Product Concept & Scope

- **Focus:** Icons first, visual quality first. No Android APK build until the icon set and visual quality are verified.
- **Goal:** Open-source, completely free Android icon pack replicating the **iOS Dark Mode** icon aesthetic (`iOS 18–27` dark icons).
- **Distribution:** GitHub Releases & RuStore (NO Google Play — no LVL licensing, no In-App Billing).
- **Icon Requests:** Handled via **GitHub Issues** (`ComponentInfo{package/activity}` list).
- **Features Included:**
  - Custom themed icons (`192×192` PNG in `output/drawable-nodpi/`).
  - Fallback masking for unthemed apps (`iconback`, `iconmask`, `iconupon`, `scale`).
  - Dynamic Calendar (`calendar_1` .. `calendar_31`) and Dynamic Clock support.
  - Custom **Bugdroid on blueprint grid** icon (`bugdroid_default.png`) for iconless / system placeholder apps.
  - **Excluded:** NO wallpapers, NO KWGT widgets.

---

## 2. Official Artwork Sources & Strict Prohibitions

### Allowed Artwork Sources ONLY
1. **`homarr-labs/dashboard-icons`** — Official multi-color SVGs + `-light` variants designed for dark backgrounds (`assets/sources/svg/`).
2. **`selfhst/icons`** — Official multi-color SVGs (e.g., `yandex`) (`assets/sources/svg/`).
3. **`glincker/thesvg`** — Up-to-date 2025–2026 Google Workspace & CDN-extracted multi-color gradient SVGs (`thesvg:` provider).
4. **Official Wikimedia Commons brand SVGs** (`url:` provider, e.g. `Google_Maps_icon_(2026).svg`, `Google_Photos_(2025).svg`).
5. **Curated local official brand assets** (`assets/sources/local/`) — e.g. `kz.kaspi.mobile.jpg`, `bugdroid_default.svg`, `whatsapp.svg`, and official brand kits (Ozon, Halyk, Termux, exteraGram, etc.).

### Strict Prohibitions
- **NEVER** pull, rip, or extract icon images/APKs from a user's phone (`adb` is strictly for text-only `ComponentInfo` via `scripts/dump_components.py` and later APK testing).
- **NEVER** use `simple-icons` (flattens multi-color logos to 1-color silhouettes) or `@iconify-json/logos` (outdated marks).
- **NEVER** hand-draw or approximate brand logos in SVG code.
- **NEVER** substitute a parent or different brand's logo (e.g. never use Supercell's logo for Brawl Stars).
- **NEVER** map third-party Telegram clients (such as `exteraGram`, `Nekogram`, `AyuGram`) to the official Telegram paper plane logo.

---

## 3. Visual & Rendering Rules (`core/renderer.py`)

- **Canvas & Squircle Background:**
  - True iOS continuous-curvature **squircle** (superellipse `|x|^n + |y|^n <= 1`, `n = 4.6`), ~4% outer margin on `192×192` (rendered at 4× supersampling `768×768`, downsampled with Lanczos).
  - **EVERY icon shares the exact same uniform dark gradient:** **`#313131` (top) → `#141414` (bottom)**.
  - **NO** white outline/border (`iconupon` is transparent).
  - **NO** colored, dimmed, or patterned backgrounds behind icons.
- **Foreground Rendering:**
  - All SVGs are optimized with `svgo` and rasterized with `@resvg/resvg-js` (`scripts/svg_render.mjs`), then cropped tight (`getbbox()`).
  - **Preserve 100% of multi-color brand palettes and gradients untouched.**
  - Only if an icon is purely dark/achromatic (`mean_lum < 50` and `p90_sat < 0.20`), lift it to `#F5F5F7` so it remains legible on `#313131 → #141414`.
  - Optical scaling (`0.56`–`0.64`) based on glyph fill ratio.
- **Dynamic Calendar (`calendar_1..31`):**
  - Clean red accent bar (`#FF453A`) + crisp `#F5F5F7` day number (no fake weekday text, since Android `appfilter.xml` only passes `1..31`).

---

## 4. Pipeline & Outputs

- `catalog/icons.json` — Declarative catalog of all icons (`id`, `label`, `source`, `packages`, optional `scale`).
- `core/fetch_sources.py` — Downloads official SVGs from `homarr-labs/dashboard-icons` and `selfhst/icons` into `assets/sources/svg/`.
- `core/renderer.py` — Builds `output/drawable-nodpi/`, `output/xml/appfilter.xml`, `output/xml/drawable.xml`, `output/values/icon_pack.xml`, and `preview/contact_sheet.png`.

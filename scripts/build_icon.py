#!/usr/bin/env python3
"""Build Liber Sonorum's icon assets from assets/icon.svg.

Renders PNGs at 16, 32, 48, 64, 128, 256, 512 and 1024 px into assets/icons/,
bundles assets/icon.ico, and on macOS creates assets/icon.icns with iconutil
(falling back to the optional `icns` package if iconutil is unavailable).

Run from the project root:
    .venv/bin/python scripts/build_icon.py
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

try:
    import cairosvg
except OSError:
    # libcairo is not installed; PySide6's QtSvg can rasterize the same SVG.
    cairosvg = None

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SVG_PATH = ASSETS / "icon.svg"
ICON_DIR = ASSETS / "icons"

SIZES = (16, 32, 48, 64, 128, 256, 512, 1024)
SMALL_SIZES = frozenset({16, 32})
ICO_SIZES = (16, 32, 48, 64, 128, 256)

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

# Filenames required by `iconutil -c icns` for an .iconset directory.
ICONSET_ENTRIES = {
    "icon_16x16.png": 16,
    "icon_16x16@2x.png": 32,
    "icon_32x32.png": 32,
    "icon_32x32@2x.png": 64,
    "icon_128x128.png": 128,
    "icon_128x128@2x.png": 256,
    "icon_256x256.png": 256,
    "icon_256x256@2x.png": 512,
    "icon_512x512.png": 512,
    "icon_512x512@2x.png": 1024,
}

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)


def simplified_svg(original: bytes) -> bytes:
    """Return a small-size variant: vellum field, bold frame, and bold blackletter L.

    The full icon's hairline vine scrollwork, grain, and hatching turn to mud at
    16 and 32 px. Reuse the original <defs> (including the vector #letterL) but
    replace the busy body with clean, high-contrast forms and a heavier outline.
    """
    root = ET.fromstring(original)
    defs = root.find(f"{{{SVG_NS}}}defs")
    if defs is None or root.find(f".//{{{SVG_NS}}}g[@id='letterL']") is None:
        raise ValueError("assets/icon.svg must define <defs> containing #letterL")

    simple = ET.Element(
        f"{{{SVG_NS}}}svg",
        {"width": "1024", "height": "1024", "viewBox": "0 0 1024 1024"},
    )
    simple.append(defs)

    def rect(**attrs: str) -> None:
        ET.SubElement(
            simple,
            f"{{{SVG_NS}}}rect",
            {key.replace("_", "-"): value for key, value in attrs.items()},
        )

    rect(x="0", y="0", width="1024", height="1024", fill="#F0DFBC")
    rect(x="26", y="26", width="972", height="972", rx="28",
         fill="none", stroke="#1F3B73", stroke_width="52")
    rect(x="64", y="64", width="896", height="896", rx="14",
         fill="none", stroke="url(#goldTrim)", stroke_width="18")
    rect(x="86", y="86", width="852", height="852", rx="8",
         fill="none", stroke="#A83226", stroke_width="8")

    ET.SubElement(simple, f"{{{SVG_NS}}}use", {
        f"{{{XLINK_NS}}}href": "#letterL",
        "fill": "url(#gold)",
        "stroke": "#22150C",
        "stroke-width": "12",
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
        "transform": "translate(512,512) scale(1.1) translate(-512,-512)",
    })
    return ET.tostring(simple, encoding="utf-8", xml_declaration=True)


def _render_qtsvg(svg_bytes: bytes, size: int) -> Image.Image:
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    app = QGuiApplication.instance() or QGuiApplication([])
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    if not renderer.isValid():
        raise ValueError("QSvgRenderer could not parse icon.svg")
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    bits = image.constBits()
    return Image.frombytes("RGBA", (size, size), bytes(bits), "raw", "BGRA")


def render_png(svg_bytes: bytes, size: int) -> Image.Image:
    if cairosvg is None:
        return _render_qtsvg(svg_bytes, size)
    png = cairosvg.svg2png(bytestring=svg_bytes, output_width=size, output_height=size)
    with Image.open(io.BytesIO(png)) as image:
        return image.convert("RGBA")


def encode_png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def build_iconset_icns(images: dict[int, Image.Image], dest: Path) -> bool:
    """Create icon.icns via macOS iconutil; return True on success."""
    iconutil = shutil.which("iconutil")
    if sys.platform != "darwin" or iconutil is None:
        return False

    with tempfile.TemporaryDirectory(prefix="liber-sonorum-iconset-") as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for name, size in ICONSET_ENTRIES.items():
            images[size].save(iconset / name, format="PNG")
        subprocess.run(
            [iconutil, "-c", "icns", str(iconset), "-o", str(dest)],
            check=True,
        )
    return True


def build_python_icns(images: dict[int, Image.Image], dest: Path) -> bool:
    """Best-effort fallback using the optional third-party `icns` package."""
    try:
        import icns  # type: ignore[import-not-found]
    except ImportError:
        return False

    payloads = {
        size: encode_png(images[size])
        for size in (16, 32, 128, 256, 512, 1024)
    }
    attempts = (
        lambda: icns.write(str(dest), payloads),
        lambda: icns.write_icns(str(dest), payloads),
        lambda: icns.writer.write(str(dest), payloads),
        lambda: icns.IcnsFile.from_png_dict(payloads).write(str(dest)),
    )
    for attempt in attempts:
        try:
            attempt()
            return dest.is_file()
        except (AttributeError, TypeError, ValueError, OSError):
            continue
    return False


def main() -> int:
    if not SVG_PATH.is_file():
        print(f"error: missing {SVG_PATH}", file=sys.stderr)
        return 1

    original = SVG_PATH.read_bytes()
    simplified = simplified_svg(original)
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    images: dict[int, Image.Image] = {}

    for size in SIZES:
        is_small = size in SMALL_SIZES
        image = render_png(simplified if is_small else original, size)
        path = ICON_DIR / f"icon-{size}.png"
        image.save(path, format="PNG", optimize=True)
        images[size] = image
        print(f"wrote {path.relative_to(ROOT)}" + (" (simplified)" if is_small else ""))

    # Also copy PNGs into the package so installed wheels ship the icon.
    pkg_assets = ROOT / "liber_sonorum" / "assets"
    pkg_assets.mkdir(parents=True, exist_ok=True)
    for size, image in images.items():
        image.save(pkg_assets / f"icon-{size}.png", format="PNG", optimize=True)
    print(f"wrote {pkg_assets.relative_to(ROOT)}/icon-*.png")

    ico_path = ASSETS / "icon.ico"
    images[ICO_SIZES[-1]].save(
        ico_path,
        format="ICO",
        sizes=[(size, size) for size in ICO_SIZES],
        append_images=[images[size] for size in ICO_SIZES if size != ICO_SIZES[-1]],
    )
    print(f"wrote {ico_path.relative_to(ROOT)}")

    icns_path = ASSETS / "icon.icns"
    if build_iconset_icns(images, icns_path):
        print(f"wrote {icns_path.relative_to(ROOT)} (iconutil)")
    elif build_python_icns(images, icns_path):
        print(f"wrote {icns_path.relative_to(ROOT)} (icns package)")
    else:
        print("skipped assets/icon.icns: iconutil unavailable on this platform "
              "and the optional 'icns' package is not installed/usable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

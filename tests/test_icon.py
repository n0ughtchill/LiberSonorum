from pathlib import Path

from PIL import Image

from liber_sonorum import theme

ROOT = Path(__file__).resolve().parent.parent
PALETTE = {theme.INK.upper(), theme.ACCENT.upper()}


def hex_rgb(value: str) -> tuple[int, int, int]:
    return tuple(bytes.fromhex(value.lstrip("#")))


def test_packaged_icons_are_1bit_green_on_black():
    expected = {hex_rgb(c) for c in PALETTE}
    icons = sorted((ROOT / "liber_sonorum" / "assets").glob("icon-*.png"))
    assert len(icons) == 8
    for path in icons:
        with Image.open(path) as image:
            colors = {rgb for _, rgb in image.convert("RGB").getcolors()}
            assert colors == expected, f"{path.name} has colours {colors}"


def test_icon_svg_uses_only_theme_green_and_ink():
    svg = (ROOT / "assets" / "icon.svg").read_text()
    import re
    colors = {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}", svg)}
    assert colors == PALETTE

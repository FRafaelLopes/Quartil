"""Gera o favicon e os ícones do app a partir da marca do Quartil (lupa com carrinho).

Requisitos (grátis): pip install playwright && python -m playwright install chromium.
Uso: python tools/icones.py
Grava em docs/assets/: favicon.svg, app-192.png, app-512.png, logo-mark.png (quadrado arredondado),
app-maskable-512.png (Android: a marca fica dentro da área segura de 80%) e apple-touch-icon.png
(iPhone: quadrado cheio, porque o iOS arredonda os cantos e pinta a transparência de preto).
"""
from __future__ import annotations

import base64
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "docs" / "assets"
BACKGROUND = "#0d0c0c"  # mesmo fundo do topo do site e do theme_color do app

# Mesmo desenho de docs/assets/logo-mark.svg, em uma grade de 64x64.
MARK = """<g fill="#e27d42">
      <rect x="4" y="21" width="9" height="4.5" rx="2.25"/>
      <rect x="1" y="29.5" width="12" height="4.5" rx="2.25"/>
    </g>
    <circle cx="34" cy="28" r="15.5" fill="none" stroke="#e27d42" stroke-width="5.5"/>
    <line x1="45.5" y1="39.5" x2="54" y2="48" stroke="#e27d42" stroke-width="6.5" stroke-linecap="round"/>
    <path d="M24.5 20.5h3.2l3.6 10.8h8.4l3-7.6H29.2" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="31.4" cy="35.4" r="1.9" fill="#fff"/>
    <circle cx="38.8" cy="35.4" r="1.9" fill="#fff"/>"""
# Caixa do desenho, contando traços e pontas arredondadas: x de 1 a 57.25, y de 9.75 a 51.25.
CENTER_X, CENTER_Y = (1 + 57.25) / 2, (9.75 + 51.25) / 2


def icon_svg(scale: float, corner_radius: float) -> str:
    """Marca centralizada pela caixa do desenho, sobre o fundo escuro."""
    tx, ty = 32 - CENTER_X * scale, 32 - CENTER_Y * scale
    radius = f' rx="{corner_radius}"' if corner_radius else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">\n'
            f'  <rect width="64" height="64"{radius} fill="{BACKGROUND}"/>\n'
            f'  <!-- Marca centralizada pela caixa do desenho -->\n'
            f'  <g transform="translate({tx:.3f} {ty:.3f}) scale({scale})">\n    {MARK}\n  </g>\n</svg>\n')


ROUNDED = icon_svg(0.86, 14)
MASKABLE = icon_svg(0.68, 0)
APPLE = icon_svg(0.8, 0)
OUTPUTS = [(ROUNDED, "app-192.png", 192), (ROUNDED, "app-512.png", 512), (ROUNDED, "logo-mark.png", 512),
           (MASKABLE, "app-maskable-512.png", 512), (APPLE, "apple-touch-icon.png", 180)]


def main() -> int:
    (ASSETS / "favicon.svg").write_text(ROUNDED, encoding="utf-8", newline="\n")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for svg, name, size in OUTPUTS:
            page = browser.new_page(viewport={"width": size, "height": size})
            data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
            page.set_content(f'<html><body style="margin:0;background:transparent">'
                             f'<img src="data:image/svg+xml;base64,{data}" width="{size}" height="{size}" style="display:block">'
                             f'</body></html>')
            page.wait_for_timeout(100)
            page.screenshot(path=str(ASSETS / name), omit_background=True)
            page.close()
        browser.close()
    print(f"Ícones em {ASSETS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

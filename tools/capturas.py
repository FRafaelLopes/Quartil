"""Refaz as capturas de tela do README a partir da vitrine em modo de demonstração (?demo).

Requisitos (grátis): pip install playwright && python -m playwright install chromium.
Uso: python tools/capturas.py
Grava em docs/assets/screenshots/: vitrine.png e tema-escuro.png (1280x1040), detalhes.png
(1280x900, com a tela do produto aberta) e celular.png (390x844 em tela 2x).

O vídeo (tools/video/gravar.py) usa a vitrine.png na cena final: rode este script antes dele.
"""
from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
OUT = DOCS / "assets" / "screenshots"

# Sem a faixa de aviso da demonstração: a captura mostra a vitrine como o visitante a vê.
# O canto do topo continua dizendo "Dados de exemplo (demonstração)".
PREPARE = "() => { document.getElementById('demo-banner')?.remove(); window.scrollTo(0, 0); }"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def open_page(browser, url, **context):
    page = browser.new_context(service_workers="block", **context).new_page()
    page.goto(url)
    page.wait_for_selector(".card .card__price:not(:empty)")
    page.evaluate("document.fonts.ready")
    page.wait_for_load_state("networkidle")
    page.evaluate(PREPARE)
    page.wait_for_timeout(300)
    return page


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(DOCS)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/?demo"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for name, scheme in (("vitrine", "light"), ("tema-escuro", "dark")):
            page = open_page(browser, url, viewport={"width": 1280, "height": 1040}, color_scheme=scheme)
            page.screenshot(path=str(OUT / f"{name}.png"))
            page.context.close()

        page = open_page(browser, url, viewport={"width": 1280, "height": 900}, color_scheme="light")
        page.locator(".card__details").first.click()
        page.wait_for_selector(".pdp[open]")
        page.wait_for_timeout(500)
        page.mouse.move(5, 5)  # tira o mouse de cima dos botões
        page.screenshot(path=str(OUT / "detalhes.png"))
        page.context.close()

        page = open_page(browser, url, viewport={"width": 390, "height": 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, color_scheme="light")
        page.screenshot(path=str(OUT / "celular.png"))
        page.context.close()
        browser.close()
    server.shutdown()
    print(f"Capturas em {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

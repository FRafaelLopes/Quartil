"""Grava o vídeo "Como colocar a chave da API" a partir de tools/video/roteiro.html.

Cada quadro é desenhado pelo roteiro (render(t)) e fotografado pelo navegador, depois o
ffmpeg junta tudo em MP4. Assim o vídeo fica nítido e sempre igual.

Requisitos (grátis): pip install playwright && python -m playwright install chromium; ffmpeg no PATH.
Uso: python tools/video/gravar.py
Grava docs/assets/video/chave-api.mp4, a cópia chave-api.webm (navegadores sem H.264) e a capa chave-api.jpg.
"""
from __future__ import annotations

import functools
import http.server
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent.parent
OUT_DIR = ROOT / "docs" / "assets" / "video"
VIDEO = OUT_DIR / "chave-api.mp4"
WEBM = OUT_DIR / "chave-api.webm"
POSTER = OUT_DIR / "chave-api.jpg"
FPS = 24
POSTER_AT = 2.5  # segundos: quadro da abertura


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main() -> int:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        print("ffmpeg não encontrado no PATH.", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/tools/video/roteiro.html"

    encoder = subprocess.Popen(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-c:v", "png", "-i", "-",
         "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         str(VIDEO)],
        stdin=subprocess.PIPE,
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(url)
        page.evaluate("document.fonts.ready")
        page.wait_for_load_state("networkidle")
        duration = page.evaluate("window.DURATION")
        frames = int(duration * FPS)
        for i in range(frames):
            page.evaluate("t => window.render(t)", i / FPS)
            encoder.stdin.write(page.screenshot(type="png"))
            if i % (FPS * 10) == 0:
                print(f"  {i / FPS:4.0f}s de {duration}s")
        page.evaluate("t => window.render(t)", POSTER_AT)
        page.screenshot(path=str(POSTER), type="jpeg", quality=88)
        browser.close()
    encoder.stdin.close()
    code = encoder.wait()
    server.shutdown()
    if code != 0:
        print("O ffmpeg falhou ao gravar o vídeo.", file=sys.stderr)
        return code
    webm = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(VIDEO), "-c:v", "libvpx-vp9", "-b:v", "0",
                           "-crf", "40", "-row-mt", "1", "-an", str(WEBM)])
    if webm.returncode != 0:
        print("O ffmpeg falhou ao gerar a cópia WebM.", file=sys.stderr)
        return webm.returncode
    print(f"Vídeo: {VIDEO.relative_to(ROOT)} ({VIDEO.stat().st_size // 1024} KB, {frames} quadros)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

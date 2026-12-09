"""Modo de demonstração: produtos fictícios, nenhum link real e arquivos completos."""
import json
import re
from pathlib import Path

DEMO = Path(__file__).resolve().parent.parent / "docs" / "demo"


def load():
    return json.loads((DEMO / "produtos.json").read_text(encoding="utf-8"))


def test_demo_marcada_e_completa():
    data = load()
    assert data["demo"] is True
    products = data["produtos"]
    assert len(products) == 72
    categorias = {p["categoria"] for p in products}
    assert {f.stem for f in (DEMO / "historico").glob("*.json")} == categorias
    for product in products:
        assert re.fullmatch(r"demo/img/\d+\.svg", product["imagem_url"])
        assert (DEMO.parent / product["imagem_url"]).is_file()


def test_demo_sem_nenhum_link_real():
    raw = (DEMO / "produtos.json").read_text(encoding="utf-8").lower()
    assert "shopee" not in raw
    assert not re.search(r"https?://", raw)
    for product in load()["produtos"]:
        assert not product.get("affiliate_url") and not product.get("url_limpa")


def test_imagens_da_demo_sao_svg_simples():
    for svg in (DEMO / "img").glob("*.svg"):
        text = svg.read_text(encoding="utf-8")
        assert "<script" not in text and "href" not in text

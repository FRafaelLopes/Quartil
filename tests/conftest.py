import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config import load_settings  # noqa: E402
from models import Product, format_sold_text  # noqa: E402

ISOLATED_ENV = {
    # Chaves falsas: a coleta é sempre simulada nos testes (nenhuma chamada real à Shopee).
    "SHOPEE_APP_ID": "000000",
    "SHOPEE_APP_SECRET": "segredo-de-teste",
    "SHOPEE_AFFILIATE_TAG": "18312340000",
    "SHOPEE_SUB_ID": "quartil",
    "TELEGRAM_BOT_TOKEN": "",
    "TELEGRAM_CHAT_ID": "",
    "SITE_URL": "https://exemplo.github.io/quartil",
    "COLLECTOR_MODE": "api",
}


@pytest.fixture
def settings(tmp_path, monkeypatch):
    for key, value in ISOLATED_ENV.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "docs" / "data").mkdir(parents=True)
    monkeypatch.setenv("OUTPUT_PATH", str(tmp_path / "docs" / "data" / "produtos.json"))
    monkeypatch.setenv("SHORTLINK_CACHE_PATH", str(tmp_path / "data" / "cache.json"))
    monkeypatch.setenv("HISTORY_PATH", str(tmp_path / "data" / "historico.json"))
    monkeypatch.setenv("TELEGRAM_STATE_PATH", str(tmp_path / "data" / "telegram.json"))
    return load_settings()


def make_product(i, categoria="eletronicos", preco=50.0, **extra):
    vendas = extra.pop("vendas", 1000 - i)
    data = dict(
        id=str(i), titulo=f"Produto {i}", categoria=categoria, categoria_nome=categoria.title(),
        preco_atual=preco, preco_original=None, percentual_desconto=0, vendas=vendas,
        vendas_texto=format_sold_text(vendas), avaliacao=4.7, imagem_url="https://img/x.jpg",
        url_limpa=f"https://shopee.com.br/product/1/{i}",
    )
    data.update(extra)
    return Product(**data)


@pytest.fixture
def mk():
    return make_product

"""Segurança e precisão: links, preços variáveis, bloqueios e vazamento de segredos."""
from dataclasses import replace

import pytest
import requests

import config
import shopee_api
from affiliate import AffiliateLinker, build_copy
from models import Product, is_safe_shopee_url, safe_image_url
from telegram_bot import TelegramError, TelegramPublisher, build_caption

CATEGORY = config.CATEGORIES_BY_SLUG["eletronicos"]


@pytest.mark.parametrize("url, ok", [
    ("https://shopee.com.br/product/1/2", True),
    ("https://s.shopee.com.br/abc", True),
    ("https://shope.ee/xyz", True),
    ("http://shopee.com.br/product/1/2", False),
    ("javascript:alert(1)", False),
    ("https://shopee.com.br.evil.com/x", False),
    ("https://evilshopee.com.br/x", False),
    ("https://evil.com/?u=https://shopee.com.br", False),
    ("", False),
    (None, False),
])
def test_shopee_url_allowlist(url, ok):
    assert is_safe_shopee_url(url) is ok


def test_image_url_must_be_https():
    assert safe_image_url("https://down-br.img.susercontent.com/file/a") != ""
    assert safe_image_url("javascript:alert(1)") == ""
    assert safe_image_url("http://x/a.jpg") == ""


def test_api_rejects_unsafe_links_and_ids():
    node = {"itemId": 1, "shopId": 2, "productName": "X", "priceMin": "10", "offerLink": "https://evil.com/x",
            "imageUrl": "javascript:alert(1)"}
    product = shopee_api.node_to_product(node, CATEGORY, "k")
    assert product.offer_link == "" and product.imagem_url == ""
    assert shopee_api.node_to_product({**node, "itemId": "1/../../x"}, CATEGORY, "k") is None


def test_api_commission_rate_parsing():
    base = {"itemId": 1, "shopId": 2, "productName": "X", "priceMin": "100"}
    assert shopee_api.node_to_product({**base, "commissionRate": "0.07"}, CATEGORY, "k").comissao_percentual == 7.0
    assert shopee_api.node_to_product({**base, "commissionRate": "1"}, CATEGORY, "k").comissao_percentual == 1.0
    assert shopee_api.node_to_product({**base, "commissionRate": "500"}, CATEGORY, "k").comissao_percentual is None


def test_previous_json_with_bad_url_is_dropped():
    raw = {"id": "1", "titulo": "X", "categoria": "pet", "preco_atual": 10, "url_limpa": "javascript:alert(1)"}
    assert Product.from_dict(raw) is None


def test_variable_price_is_disclosed(settings, mk):
    product = mk(1, preco=20.0, preco_maximo=89.9, preco_original=40.0, percentual_desconto=50, faixa_id="barato")
    AffiliateLinker(settings).apply([product])
    assert product.preco_variavel
    assert "A partir de *R$ 20,00*" in product.copy_divulgacao
    assert "~R$ 40,00~" not in product.copy_divulgacao
    assert "A partir de" in build_caption(product)
    assert product.to_dict()["preco_variavel"] is True


def test_small_price_difference_is_not_variable(mk):
    assert not mk(1, preco=100.0, preco_maximo=101.0).preco_variavel


def test_link_types(settings, mk):
    linker = AffiliateLinker(settings)
    assert linker.link_for(mk(1, offer_link="https://s.shopee.com.br/o"))[1] == "offerlink"
    assert linker.link_for(mk(2))[1] == "rastreio"
    no_tag = AffiliateLinker(replace(settings, affiliate_tag=""))
    url, kind = no_tag.link_for(mk(3))
    assert kind == "sem_comissao" and url == "https://shopee.com.br/product/1/3"


def test_poisoned_cache_entry_is_ignored(settings, mk):
    product = mk(5)
    linker = AffiliateLinker(settings)
    linker.cache[f"{product.url_limpa}|{settings.sub_id}"] = {"url": "https://evil.com/x"}
    url, kind = linker.link_for(product)
    assert url.startswith("https://shopee.com.br/") and kind == "rastreio"


def test_telegram_never_posts_links_without_commission(settings, mk):
    tg = replace(settings, telegram_bot_token="T", telegram_chat_id="@c", telegram_min_score=0)
    product = mk(1, faixa_id="muito-barato", score_oportunidade=99, affiliate_url="https://shopee.com.br/product/1/1",
                 link_tipo="sem_comissao")
    assert TelegramPublisher(tg).select([product]) == []


def test_telegram_token_never_in_error(settings, monkeypatch):
    token = "123456:SECRET-TOKEN"
    tg = replace(settings, telegram_bot_token=token, telegram_chat_id="@c")

    class Boom:
        def post(self, url, json, timeout):
            raise requests.ConnectionError(f"Max retries exceeded with url: {url}")

    monkeypatch.setattr("telegram_bot.time.sleep", lambda s: None)
    with pytest.raises(TelegramError) as info:
        TelegramPublisher(tg, session=Boom()).send_test()
    assert token not in str(info.value)
    assert info.value.__cause__ is None


def test_copy_has_no_unescaped_title_injection_in_telegram(mk):
    product = mk(1, titulo='<a href="https://evil.com">clique</a>', faixa_id="barato",
                 affiliate_url="https://s.shopee.com.br/x")
    caption = build_caption(product)
    assert "evil.com\">" not in caption and "&lt;a href=" in caption
    assert build_copy(product).rstrip().endswith("_Preço e estoque podem mudar a qualquer momento._")


def test_api_rejection_exits_cleanly_without_touching_site(settings, monkeypatch):
    import main

    def reject(settings, categories):
        raise shopee_api.ShopeeAPIError("no access", 10035)

    monkeypatch.setattr(main, "collect", reject)
    assert main.main(["--no-telegram"]) == 1
    assert not settings.output_path.exists()
    assert "Open API" in shopee_api.ShopeeAPIError("x", 10035).hint


def test_api_mode_without_keys_explains_and_exits(settings, monkeypatch):
    import main

    monkeypatch.setenv("SHOPEE_APP_ID", "")
    monkeypatch.setenv("SHOPEE_APP_SECRET", "")
    monkeypatch.setattr(main, "collect", lambda *a: (_ for _ in ()).throw(AssertionError("não deveria coletar")))
    assert main.main(["--no-telegram"]) == 1


def test_site_pages_have_strict_content_security_policy(settings, mk, monkeypatch):
    """A vitrine e as páginas de categoria só rodam scripts do próprio site (nada inline)."""
    import re
    from pathlib import Path as _Path
    import main as _main

    def check(html: str) -> None:
        match = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html)
        assert match, "sem CSP"
        policy = match.group(1)
        assert "script-src 'self'" in policy and "object-src 'none'" in policy
        assert "unsafe-inline" not in policy and "unsafe-eval" not in policy
        for tag in re.findall(r"<script\b[^>]*>", html):
            assert "src=" in tag or "application/ld+json" in tag, tag
        assert not re.search(r"\son[a-z]+=", html), "handler inline"

    real_docs = _Path(__file__).resolve().parent.parent / "docs"
    for static in ("index.html", "termos/index.html", "privacidade/index.html"):
        check((real_docs / static).read_text(encoding="utf-8"))
    monkeypatch.setattr(_main, "collect", lambda s, c: ([mk(i, "pet", preco=10.0 + i) for i in range(12)], "api", None))
    assert _main.main(["--no-telegram"]) == 0
    for page in (settings.output_path.parent.parent / "categoria").rglob("index.html"):
        check(page.read_text(encoding="utf-8"))

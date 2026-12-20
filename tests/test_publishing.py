import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import main
from affiliate import AffiliateLinker, build_copy, format_brl
from telegram_bot import TelegramPublisher, build_caption


def test_format_brl():
    assert format_brl(1234.5) == "R$ 1.234,50"
    assert format_brl(9.9) == "R$ 9,90"


def test_tracking_link_and_copy(settings, mk):
    product = mk(7, preco=129.9, preco_original=199.9, percentual_desconto=35, faixa_id="muito-barato",
                 faixa_preco="Muito Barato", menor_preco_historico=True, dias_monitorado=12)
    AffiliateLinker(settings).apply([product])
    assert "utm_source=an_18312340000" in product.affiliate_url
    assert product.affiliate_url.startswith(product.url_limpa)
    assert "~R$ 199,90~ por *R$ 129,90* (-35%)" in product.copy_divulgacao
    assert "Menor preço em 12 dias" in product.copy_divulgacao
    assert product.affiliate_url in build_copy(product)


def test_offer_link_preferred_over_template(settings, mk):
    product = mk(8, offer_link="https://s.shopee.com.br/oficial")
    AffiliateLinker(settings).apply([product])
    assert product.affiliate_url == "https://s.shopee.com.br/oficial"


class _FakeTelegramSession:
    def __init__(self):
        self.sent = []

    def post(self, url, json, timeout):
        self.sent.append((url, json))

        class R:
            status_code = 200

            @staticmethod
            def json():
                return {"ok": True, "result": {}}
        return R()


def test_telegram_selection_rules(settings, mk, monkeypatch):
    monkeypatch.setattr("telegram_bot.time.sleep", lambda s: None)
    tg_settings = replace(settings, telegram_bot_token="T", telegram_chat_id="@canal", telegram_max_posts=3,
                          telegram_min_score=50, telegram_max_per_category=1)
    products = [
        mk(1, "a", faixa_id="muito-barato", score_oportunidade=90, affiliate_url="https://s.shopee.com.br/1"),
        mk(2, "a", faixa_id="muito-barato", score_oportunidade=85, affiliate_url="https://s.shopee.com.br/2"),
        mk(3, "b", faixa_id="barato", score_oportunidade=70, affiliate_url="https://s.shopee.com.br/3"),
        mk(4, "c", faixa_id="caro", score_oportunidade=99, affiliate_url="https://s.shopee.com.br/4"),
        mk(5, "d", faixa_id="barato", score_oportunidade=20, affiliate_url="https://s.shopee.com.br/5"),
        mk(6, "e", faixa_id="barato", score_oportunidade=95, affiliate_url="https://s.shopee.com.br/6", desatualizado=True),
    ]
    session = _FakeTelegramSession()
    publisher = TelegramPublisher(tg_settings, session=session)
    assert [p.id for p in publisher.select(products)] == ["1", "3"]
    assert publisher.publish(products) == 2
    assert session.sent[0][1]["parse_mode"] == "HTML"

    later = TelegramPublisher(tg_settings, session=session, now=datetime.now(timezone.utc) + timedelta(days=1))
    assert [p.id for p in later.select(products)] == ["2"]
    cheaper = replace(products[0], preco_atual=products[0].preco_atual * 0.9)
    assert "1" in [p.id for p in later.select([cheaper])]


def test_caption_escapes_html(mk):
    product = mk(1, titulo="Kit <b>teste</b> & cia", faixa_id="barato", affiliate_url="https://s.shopee.com.br/1?a=1&b=2")
    caption = build_caption(product)
    assert "&lt;b&gt;teste&lt;/b&gt; &amp; cia" in caption
    assert 'href="https://s.shopee.com.br/1?a=1&amp;b=2"' in caption
    assert len(caption) <= 1024


def _run(monkeypatch, products, source="api"):
    monkeypatch.setattr(main, "collect", lambda settings, categories: (products, source, None))
    return main.main(["--no-telegram"])


def test_pipeline_end_to_end(settings, mk, monkeypatch):
    out = settings.output_path
    first = [mk(i, "eletronicos", preco=20.0 + i * 7) for i in range(30)] + \
            [mk(100 + i, "pet", preco=p) for i, p in enumerate([10.0, 20.0, 22.0, 60.0])]
    assert _run(monkeypatch, first) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["total_produtos"] == 34
    assert {"score_oportunidade", "faixa_id", "copy_divulgacao", "affiliate_url"} <= set(data["produtos"][0])
    docs = out.parent.parent
    assert (docs / "categoria" / "eletronicos" / "index.html").exists()
    assert "https://exemplo.github.io/quartil/categoria/pet/" in (docs / "sitemap.xml").read_text(encoding="utf-8")
    assert settings.history_path.exists()

    second = [mk(i, "eletronicos", preco=20.0 + i * 7) for i in range(30)]
    assert _run(monkeypatch, second) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["categorias_reaproveitadas"] == ["pet"]
    assert sum(p["desatualizado"] for p in data["produtos"]) == 4

    before = out.read_text(encoding="utf-8")
    assert _run(monkeypatch, []) == 1
    assert out.read_text(encoding="utf-8") == before


def test_compact_json_roundtrip_and_size():
    payload = {
        "gerado_em": "2026-12-09T12:00:00-03:00",
        "vazio": [],
        "produtos": [{"id": str(i), "titulo": f"Produto ção {i}", "preco": i * 1.5, "tags": [1, 2]} for i in range(30)],
    }
    text = main.compact_json(payload)
    assert json.loads(text) == payload
    assert len(text) < len(json.dumps(payload, ensure_ascii=False, indent=1))
    assert text.count("\n") == 30 + 6  # um produto por linha + 6 de estrutura
    assert "ção" in text


def test_payload_and_category_pages_record_source_repository(settings, mk, monkeypatch):
    """Um fork novo herda estes arquivos: o repositório de origem deixa a vitrine dele esconder as ofertas."""
    monkeypatch.setenv("GITHUB_REPOSITORY", "maria/quartil")
    assert _run(monkeypatch, [mk(i, "pet", preco=10.0 + i) for i in range(12)]) == 0
    data = json.loads(settings.output_path.read_text(encoding="utf-8"))
    assert data["repo"] == "maria/quartil"
    docs = settings.output_path.parent.parent
    for page in (docs / "categoria" / "index.html", docs / "categoria" / "pet" / "index.html"):
        text = page.read_text(encoding="utf-8")
        assert '<body data-repo="maria/quartil">' in text and "origem.js" in text


def test_every_page_footer_links_legal_pages_and_credits(settings, mk, monkeypatch):
    """Vitrine, categorias, Termos e Privacidade têm o mesmo rodapé, com links legais e créditos do projeto."""
    from pathlib import Path as _Path

    real_docs = _Path(__file__).resolve().parent.parent / "docs"
    assert _run(monkeypatch, [mk(i, "pet", preco=10.0 + i) for i in range(12)]) == 0
    docs = settings.output_path.parent.parent
    pages = {
        "vitrine": (real_docs / "index.html", ""),
        "termos": (real_docs / "termos" / "index.html", "../"),
        "privacidade": (real_docs / "privacidade" / "index.html", "../"),
        "categorias": (docs / "categoria" / "index.html", "../"),
        "categoria": (docs / "categoria" / "pet" / "index.html", "../../"),
    }
    for name, (page, root) in pages.items():
        text = page.read_text(encoding="utf-8")
        assert f'href="{root}termos/"' in text and f'href="{root}privacidade/"' in text, name
        assert 'href="https://github.com/FRafaelLopes/Quartil"' in text, name
        assert 'href="https://github.com/FRafaelLopes"' in text, name
        assert "sem vínculo oficial com a Shopee" in text and "afiliado" in text, name
    # As páginas de categoria listam as categorias no rodapé; Termos e Privacidade não rodam o origem.js.
    assert 'href="../../categoria/pet/"' in (docs / "categoria" / "pet" / "index.html").read_text(encoding="utf-8")
    for legal in ("termos", "privacidade"):
        assert "origem.js" not in (real_docs / legal / "index.html").read_text(encoding="utf-8")


def test_share_image_has_full_address_and_fonts_load_early(settings, mk, monkeypatch):
    """WhatsApp e Facebook só mostram a imagem do link com o endereço completo; as fontes carregam logo no início."""
    import shutil
    from pathlib import Path as _Path

    real_docs = _Path(__file__).resolve().parent.parent / "docs"
    docs = settings.output_path.parent.parent
    for page in ("index.html", "termos/index.html", "privacidade/index.html"):
        (docs / page).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(real_docs / page, docs / page)
    assert _run(monkeypatch, [mk(i, "pet", preco=10.0 + i) for i in range(12)]) == 0

    image = '<meta property="og:image" content="https://exemplo.github.io/quartil/assets/og-image.png">'
    for page in ("index.html", "termos/index.html", "privacidade/index.html", "categoria/index.html", "categoria/pet/index.html"):
        text = (docs / page).read_text(encoding="utf-8")
        assert text.count('property="og:image"') == 1 and image in text, page
        assert 'schibsted-grotesk-400.woff2" as="font"' in text, page
    # Só a linha da imagem muda na vitrine: o resto do arquivo continua igual ao original.
    original = (real_docs / "index.html").read_text(encoding="utf-8").splitlines()
    changed = [a for a, b in zip(original, (docs / "index.html").read_text(encoding="utf-8").splitlines()) if a != b]
    assert len(changed) == 1 and "og:image" in changed[0]

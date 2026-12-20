from datetime import date, timedelta

from history import PriceHistory
from scoring import opportunity_score, score_products


def test_history_detects_record_low_and_variation(settings, mk):
    start = date(2026, 12, 1)
    for offset, price in enumerate([100.0, 98.0, 102.0, 100.0]):
        history = PriceHistory(settings.history_path, today=start + timedelta(days=offset))
        history.record([mk(1, preco=price)])
        history.save()

    history = PriceHistory(settings.history_path, today=start + timedelta(days=4))
    today = mk(1, preco=80.0)
    history.annotate([today])
    assert today.dias_monitorado == 5
    assert today.preco_min_historico == 98.0
    assert today.preco_mediana_historico == 100.0
    assert today.variacao_historica_pct == -20.0
    assert today.menor_preco_historico is True


def test_history_keeps_lowest_price_of_day_and_prunes(settings, mk):
    day = date(2026, 12, 8)
    history = PriceHistory(settings.history_path, keep_days=10, today=day - timedelta(days=30))
    history.record([mk(9, preco=10.0)])
    history.save()
    history = PriceHistory(settings.history_path, keep_days=10, today=day)
    history.record([mk(1, preco=50.0)])
    history.record([mk(1, preco=45.0)])
    history.record([mk(1, preco=47.0)])
    assert history.data["1"]["p"] == [[day.isoformat(), 45.0]]
    assert "9" not in history.data


def test_history_without_enough_days_makes_no_claims(settings, mk):
    history = PriceHistory(settings.history_path, today=date(2026, 12, 1))
    history.record([mk(1, preco=100.0)])
    history = PriceHistory(settings.history_path, today=date(2026, 12, 2))
    product = mk(1, preco=50.0)
    history.annotate([product])
    assert product.menor_preco_historico is False
    assert product.variacao_historica_pct is None


def test_score_rewards_cheap_popular_well_paid(mk):
    good = mk(1, preco=40.0, vendas=30000, percentual_desconto=40, percentil_categoria=10.0,
              comissao_percentual=12.0, variacao_historica_pct=-25.0, menor_preco_historico=True)
    bad = mk(2, preco=400.0, vendas=3, percentual_desconto=0, percentil_categoria=95.0,
             comissao_percentual=1.0, avaliacao=3.2)
    score_products([good, bad])
    assert good.comissao_estimada == 4.8
    assert good.score_oportunidade > 75 > 30 > bad.score_oportunidade
    assert 0 <= bad.score_oportunidade <= 100


def test_variable_price_is_penalized(mk):
    fixed = mk(1, percentil_categoria=10.0)
    variable = mk(2, percentil_categoria=10.0, preco=10.0, preco_maximo=80.0)
    assert opportunity_score(variable) < opportunity_score(fixed)


def test_stale_products_are_penalized(mk):
    fresh = mk(1, percentil_categoria=20.0)
    stale = mk(2, percentil_categoria=20.0, desatualizado=True)
    assert opportunity_score(stale) < opportunity_score(fresh)


def test_history_export_for_site(settings, mk, tmp_path):
    import json

    start = date(2026, 12, 1)
    for offset, price in enumerate([100.0, 90.0]):
        history = PriceHistory(settings.history_path, today=start + timedelta(days=offset))
        history.record([mk(1, preco=price), mk(2, preco=50.0, categoria="pet")])
        history.save()

    folder = tmp_path / "site_hist"
    folder.mkdir()
    (folder / "categoria-antiga.json").write_text("{}", encoding="utf-8")
    exported = history.export_for_site([mk(1, preco=90.0), mk(2, categoria="pet"), mk(3)], folder)

    assert exported == 2  # o produto 3 ainda não tem histórico
    eletronicos = json.loads((folder / "eletronicos.json").read_text(encoding="utf-8"))
    assert eletronicos == {"1": [["2026-12-01", 100.0], ["2026-12-02", 90.0]]}
    assert json.loads((folder / "pet.json").read_text(encoding="utf-8"))["2"][0][1] == 50.0
    assert not (folder / "categoria-antiga.json").exists()  # categorias que saíram são removidas


def test_sales_rank_badge_on_category_pages(mk):
    from site_builder import _card, sales_ranks

    products = [mk(1, vendas=500), mk(2, vendas=9000), mk(3, vendas=9000), mk(4, vendas=0)]
    products += [mk(10 + i, vendas=100 - i) for i in range(10)]
    ranks = sales_ranks(products)
    assert ranks["2"] == ranks["3"] == 1  # empate divide a posição
    assert ranks["1"] == 3
    assert "4" not in ranks  # sem vendas não entra no ranking
    assert "Top 3" in _card(products[0], ranks.get("1"))
    assert "card__top" not in _card(products[-1], ranks.get(products[-1].id))  # 12º lugar: sem selo

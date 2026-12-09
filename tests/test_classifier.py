import random

from classifier import classify_products, midrank_percentile, percentile


def test_percentile_matches_numpy_linear():
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert percentile(values, 0) == 1.0
    assert percentile(values, 50) == 3.0
    assert percentile(values, 25) == 2.0
    assert percentile(values, 100) == 5.0
    assert percentile([7.0], 85) == 7.0


def test_midrank_ties_share_position():
    values = [5.0, 5.0, 5.0, 10.0]
    assert midrank_percentile(values, 5.0) == 37.5
    assert midrank_percentile(values, 10.0) == 87.5


def test_large_category_uses_all_bands(settings, mk):
    rng = random.Random(42)
    products = [mk(i, preco=round(rng.uniform(10, 500), 2)) for i in range(80)]
    stats = classify_products(products, settings)
    assert stats[0]["metodo"] == "percentil"
    assert all(n > 0 for n in stats[0]["distribuicao"].values())
    assert stats[0]["preco_min"] <= stats[0]["preco_mediana"] <= stats[0]["preco_max"]
    assert set(stats[0]["limites"]) == {"p15", "p35", "p65", "p85"}


def test_categories_are_isolated(settings, mk):
    cheap = [mk(i, "acessorios", preco=10.0 + i) for i in range(20)]
    pricey = [mk(100 + i, "celulares", preco=1000.0 + i * 50) for i in range(20)]
    classify_products(cheap + pricey, settings)
    assert pricey[0].faixa_id == "muito-barato"
    assert cheap[-1].faixa_id == "muito-caro"


def test_uniform_prices_are_mediano(settings, mk):
    products = [mk(i, preco=30.0) for i in range(12)]
    stats = classify_products(products, settings)
    assert stats[0]["metodo"] == "uniforme"
    assert {p.faixa_id for p in products} == {"mediano"}


def test_single_item_and_small_category(settings, mk):
    single = [mk(1, "pet", preco=77.0)]
    small = [mk(10 + i, "beleza", preco=p) for i, p in enumerate([10.0, 20.0, 22.0, 60.0])]
    stats = {s["slug"]: s for s in classify_products(single + small, settings)}
    assert single[0].faixa_id == "mediano"
    assert stats["beleza"]["metodo"] == "razao_mediana"
    assert small[0].faixa_id == "muito-barato" and small[-1].faixa_id == "muito-caro"


def test_tied_prices_always_same_band(settings, mk):
    products = [mk(i, preco=5.0) for i in range(10)] + [mk(50 + i, preco=100.0) for i in range(2)]
    classify_products(products, settings)
    assert len({p.faixa_id for p in products if p.preco_atual == 5.0}) == 1

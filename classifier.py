"""Classificador estatístico de preços, isolado por categoria.

Cada produto é comparado somente com os itens da mesma categoria. Três métodos,
escolhidos automaticamente conforme a amostra da categoria:

1. ``percentil`` (amostra >= MIN_ITEMS_FOR_PERCENTILE): calcula o percentil de
   meio-posto (mid-rank) do preço dentro da categoria e aplica os cortes
   P15/P35/P65/P85. Meio-posto dá o mesmo resultado que comparar o preço com os
   limites Pk, mas trata empates de forma justa: itens com preço idêntico sempre
   caem na mesma faixa, e nenhum limite degenerado (P15 == P35) esvazia faixas
   de forma arbitrária.
2. ``razao_mediana`` (amostra pequena): percentis com 3 ou 4 itens não dizem
   nada, então o preço é comparado com a mediana da categoria (razão preço/mediana).
3. ``uniforme`` (todos os preços iguais): todos ficam em "Mediano".

Nenhum caminho divide por zero: preços <= 0 são descartados antes da coleta
chegar aqui, e a mediana de uma lista de preços positivos é sempre > 0.
"""
from __future__ import annotations

import logging
import math
import statistics
from bisect import bisect_left, bisect_right
from collections import defaultdict
from typing import Any, Iterable

from config import CATEGORIES_BY_SLUG, MEDIAN_RATIO_CUTOFFS, PRICE_BANDS, PriceBand, Settings
from models import Product

log = logging.getLogger("quartil.classifier")

PRICE_EPSILON = 0.005  # meio centavo: diferenças menores contam como empate


def percentile(sorted_values: list[float], p: float) -> float:
    """Percentil com interpolação linear (mesmo método padrão do numpy)."""
    if not sorted_values:
        raise ValueError("lista vazia")
    if len(sorted_values) == 1:
        return sorted_values[0]
    p = max(0.0, min(100.0, p))
    k = (len(sorted_values) - 1) * p / 100.0
    lower = math.floor(k)
    upper = min(lower + 1, len(sorted_values) - 1)
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * (k - lower)


def midrank_percentile(sorted_values: list[float], value: float) -> float:
    """Posição percentual do valor na distribuição; empates recebem a posição média."""
    n = len(sorted_values)
    below = bisect_left(sorted_values, value - PRICE_EPSILON)
    up_to = bisect_right(sorted_values, value + PRICE_EPSILON)
    return (below + (up_to - below) / 2.0) / n * 100.0


def band_from_percentile(pct: float, cutoffs: tuple[float, float, float, float]) -> PriceBand:
    p1, p2, p3, p4 = cutoffs
    if pct < p1:
        return PRICE_BANDS[0]
    if pct < p2:
        return PRICE_BANDS[1]
    if pct <= p3:
        return PRICE_BANDS[2]
    if pct <= p4:
        return PRICE_BANDS[3]
    return PRICE_BANDS[4]


def band_from_ratio(ratio: float) -> PriceBand:
    r1, r2, r3, r4 = MEDIAN_RATIO_CUTOFFS
    if ratio < r1:
        return PRICE_BANDS[0]
    if ratio < r2:
        return PRICE_BANDS[1]
    if ratio <= r3:
        return PRICE_BANDS[2]
    if ratio <= r4:
        return PRICE_BANDS[3]
    return PRICE_BANDS[4]


def _apply_band(product: Product, band: PriceBand, pct: float | None) -> None:
    product.faixa_preco = band.label
    product.faixa_id = band.id
    product.percentil_categoria = round(pct, 1) if pct is not None else None


def classify_products(products: Iterable[Product], settings: Settings) -> list[dict[str, Any]]:
    """Classifica os produtos no lugar e devolve os metadados estatísticos por categoria."""
    groups: dict[str, list[Product]] = defaultdict(list)
    for product in products:
        if product.preco_atual and product.preco_atual > 0:
            groups[product.categoria].append(product)

    stats: list[dict[str, Any]] = []
    order = list(CATEGORIES_BY_SLUG)
    for slug in sorted(groups, key=lambda s: (order.index(s) if s in order else len(order), s)):
        items = groups[slug]
        prices = sorted(p.preco_atual for p in items)
        n = len(prices)
        median = statistics.median(prices)
        p_min, p_max = prices[0], prices[-1]
        cutoffs = settings.price_percentiles

        if p_max - p_min < PRICE_EPSILON:
            method = "uniforme"
            for product in items:
                _apply_band(product, PRICE_BANDS[2], 50.0)
        elif n >= settings.min_items_for_percentile:
            method = "percentil"
            for product in items:
                pct = midrank_percentile(prices, product.preco_atual)
                _apply_band(product, band_from_percentile(pct, cutoffs), pct)
        else:
            method = "razao_mediana"
            for product in items:
                ratio = product.preco_atual / median
                _apply_band(product, band_from_ratio(ratio), midrank_percentile(prices, product.preco_atual))

        distribution = {band.id: 0 for band in PRICE_BANDS}
        for product in items:
            distribution[product.faixa_id] += 1

        category = CATEGORIES_BY_SLUG.get(slug)
        stats.append({
            "slug": slug,
            "nome": category.nome if category else items[0].categoria_nome,
            "total_itens": n,
            "metodo": method,
            "preco_min": round(p_min, 2),
            "preco_mediana": round(median, 2),
            "preco_max": round(p_max, 2),
            "preco_medio": round(statistics.fmean(prices), 2),
            "limites": {f"p{int(c) if float(c).is_integer() else c}": round(percentile(prices, c), 2) for c in cutoffs},
            "distribuicao": distribution,
        })
        log.info(
            "[Classificador] %-22s n=%3d metodo=%-13s min=%.2f mediana=%.2f max=%.2f",
            stats[-1]["nome"], n, method, p_min, median, p_max,
        )
    return stats

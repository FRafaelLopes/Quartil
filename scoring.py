"""Nota de oportunidade (0–100): quais produtos têm mais chance de render comissão.

Uma boa oferta para divulgar precisa de três coisas: parecer um achado (preço
baixo na categoria, desconto, queda real), ter demanda comprovada (vendas,
avaliação) e pagar bem (comissão estimada em R$). A demanda pesa mais: um item que
já vende muito é o mais fácil de converter. Pesos:

    posição de preço na categoria   20%   (percentil baixo = melhor)
    queda real vs. histórico        15%   (só conta com histórico)
    desconto anunciado              10%
    demanda (vendas, escala log)    40%
    comissão estimada em R$         15%   (neutra quando a API não informa)

Multiplicadores: avaliação < 4.0 reduz a nota; "menor preço histórico" dá bônus;
produtos de coleta anterior (desatualizados) são penalizados.
"""
from __future__ import annotations

import math
from typing import Iterable

from models import Product

WEIGHT_PRICE_POSITION = 0.20
WEIGHT_HISTORY_DROP = 0.15
WEIGHT_DISCOUNT = 0.10
WEIGHT_DEMAND = 0.40
WEIGHT_COMMISSION = 0.15

SALES_FOR_MAX_DEMAND = 50_000      # 50 mil vendas = demanda máxima
COMMISSION_FOR_MAX = 15.0          # R$ 15 de comissão por venda = nota máxima
MAX_USEFUL_DISCOUNT = 70           # descontos acima disso costumam ser preço inflado
MAX_USEFUL_DROP = 30               # queda de 30% vs. mediana histórica = nota máxima
NEUTRAL_COMMISSION = 0.35          # quando a comissão é desconhecida
NEUTRAL_HISTORY = 0.30             # quando ainda não há histórico


def estimated_commission(product: Product) -> float | None:
    if product.comissao_percentual is None or product.comissao_percentual <= 0:
        return None
    return round(product.preco_atual * product.comissao_percentual / 100, 2)


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def opportunity_score(product: Product) -> float:
    pct = product.percentil_categoria if product.percentil_categoria is not None else 50.0
    price_position = _clip((100.0 - pct) / 100.0)

    if product.variacao_historica_pct is None:
        history = NEUTRAL_HISTORY
    else:
        history = _clip(-product.variacao_historica_pct / MAX_USEFUL_DROP)

    discount = _clip(min(product.percentual_desconto, MAX_USEFUL_DISCOUNT) / MAX_USEFUL_DISCOUNT)
    demand = _clip(math.log10(product.vendas + 1) / math.log10(SALES_FOR_MAX_DEMAND + 1))

    commission_value = product.comissao_estimada
    if commission_value is None:
        commission = NEUTRAL_COMMISSION
    else:
        commission = _clip(math.log1p(commission_value) / math.log1p(COMMISSION_FOR_MAX))

    score = (
        WEIGHT_PRICE_POSITION * price_position
        + WEIGHT_HISTORY_DROP * history
        + WEIGHT_DISCOUNT * discount
        + WEIGHT_DEMAND * demand
        + WEIGHT_COMMISSION * commission
    ) * 100

    if product.avaliacao is not None and product.avaliacao < 4.0:
        score *= 0.75 if product.avaliacao < 3.5 else 0.9
    if product.preco_variavel and product.preco_maximo:
        # "A partir de": o preço baixo pode valer só para uma variação pouco relevante.
        spread = product.preco_maximo / product.preco_atual
        score *= 0.7 if spread > 3 else 0.85
    if product.menor_preco_historico:
        score += 8
    if product.desatualizado:
        score *= 0.6
    return round(max(0.0, min(100.0, score)), 1)


def score_products(products: Iterable[Product]) -> None:
    for product in products:
        product.comissao_estimada = estimated_commission(product)
        product.score_oportunidade = opportunity_score(product)

"""Alertas de preço: avisa no Telegram quando um produto vigiado fica barato.

Os produtos vigiados ficam em ``alertas.txt`` (na raiz do repositório), uma linha
por produto, no formato::

    <ID ou link do produto>  [preço alvo]

Exemplos::

    22712345678                                  # avisa no menor preço já registrado
    https://shopee.com.br/product/123/22712345678 45,90   # avisa quando chegar a R$ 45,90 ou menos

Linhas vazias e o que vier depois de ``#`` são ignorados. Os alertas valem para os
produtos que estão na vitrine (coletados pelas palavras-chave das categorias).
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from models import Product, is_safe_shopee_url

log = logging.getLogger("quartil.alerts")

ID_PATTERNS = (
    re.compile(r"/product/\d+/(\d+)"),        # https://shopee.com.br/product/<loja>/<item>
    re.compile(r"-i\.\d+\.(\d+)"),            # https://shopee.com.br/nome-do-produto-i.<loja>.<item>
    re.compile(r"^(\d{5,20})$"),              # só o ID
)
PRICE_PATTERN = re.compile(r"^(?:R\$)?\s*(\d{1,7}(?:[.,]\d{1,2})?)$", re.IGNORECASE)
REALERT_DAYS = 30            # depois disso, o mesmo preço pode gerar um novo alerta
REALERT_DROP = 0.01          # dentro do prazo, só avisa de novo se cair mais 1%
MAX_WATCHES = 200


@dataclass(frozen=True)
class Watch:
    item_id: str
    target: float | None
    line: int


def _parse_price(token: str) -> float | None:
    match = PRICE_PATTERN.match(token.strip())
    if not match:
        return None
    value = float(match.group(1).replace(",", "."))
    return value if value > 0 else None


def parse_alerts(text: str) -> list[Watch]:
    watches: dict[str, Watch] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        item_id = None
        for pattern in ID_PATTERNS:
            match = pattern.search(parts[0])
            if match:
                item_id = match.group(1)
                break
        if item_id is None:
            log.warning("[Alertas] Linha %d ignorada: não reconheci o produto em %r.", number, parts[0][:80])
            continue
        target = None
        if len(parts) > 1:
            target = _parse_price(" ".join(parts[1:]))
            if target is None:
                log.warning("[Alertas] Linha %d: preço alvo %r inválido; vou avisar no menor preço.", number, " ".join(parts[1:])[:30])
        watches[item_id] = Watch(item_id, target, number)
        if len(watches) >= MAX_WATCHES:
            log.warning("[Alertas] Limite de %d produtos vigiados atingido; o resto foi ignorado.", MAX_WATCHES)
            break
    return list(watches.values())


def load_alerts(path: Path) -> list[Watch]:
    try:
        return parse_alerts(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    except OSError as exc:
        log.warning("[Alertas] Não consegui ler %s: %s", path, exc)
        return []


def due_alerts(
    products: Iterable[Product],
    watches: Iterable[Watch],
    state: dict[str, dict[str, Any]],
    now: datetime,
) -> list[tuple[Product, Watch]]:
    """Produtos vigiados que atingiram o alvo (ou o menor preço) e ainda não foram avisados."""
    by_id = {p.id: p for p in products if not p.desatualizado and is_safe_shopee_url(p.affiliate_url)}
    due: list[tuple[Product, Watch]] = []
    for watch in watches:
        product = by_id.get(watch.item_id)
        if product is None:
            continue
        hit = product.preco_atual <= watch.target if watch.target else product.menor_preco_historico
        if not hit:
            continue
        last = state.get(state_key(watch.item_id))
        if last:
            try:
                last_price = float(last.get("preco") or 0)
                last_time = datetime.fromisoformat(str(last.get("em")))
                if last_time.tzinfo is None:
                    last_time = last_time.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError):
                last_price, last_time = 0.0, None
            recent = last_time is not None and now - last_time < timedelta(days=REALERT_DAYS)
            if recent and last_price > 0 and product.preco_atual > last_price * (1 - REALERT_DROP):
                continue
        due.append((product, watch))
    return due


def state_key(item_id: str) -> str:
    return f"alerta:{item_id}"

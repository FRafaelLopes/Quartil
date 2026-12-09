"""Histórico de preços: detecta quedas reais, não só descontos anunciados.

O "preço original" exibido pela loja pode ser inflado. O histórico registra o
preço de cada produto uma vez por dia (o menor preço do dia) em
``data/historico_precos.json``, versionado no próprio repositório (custo zero).

Para cada produto coletado são calculados, a partir dos dias ANTERIORES a hoje:
- ``preco_min_historico`` e ``preco_mediana_historico``
- ``variacao_historica_pct``: preço atual vs. mediana histórica (negativo = caiu)
- ``menor_preco_historico``: True se hoje é o menor preço já visto (com histórico suficiente)
- ``dias_monitorado``: quantos dias distintos o produto já foi visto

Formato do arquivo: {"<item_id>": {"t": "título curto", "p": [["2026-12-08", 49.9], ...]}}
"""
from __future__ import annotations

import json
import logging
import os
import re
import statistics
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from models import Product

log = logging.getLogger("quartil.history")

MIN_DAYS_FOR_RECORD = 3          # dias anteriores necessários para afirmar "menor preço"
MIN_DAYS_FOR_VARIATION = 2       # dias anteriores necessários para calcular variação
RECORD_TOLERANCE = 0.005         # 0,5%: centavos de diferença não contam como "novo recorde"
SAFE_SLUG = re.compile(r"^[a-z0-9-]{1,60}$")


class PriceHistory:
    def __init__(self, path: Path, keep_days: int = 60, tz: str = "America/Sao_Paulo", today: date | None = None) -> None:
        self.path = path
        self.keep_days = keep_days
        try:
            zone = ZoneInfo(tz)
        except Exception:  # noqa: BLE001 - fuso inválido cai no padrão
            zone = ZoneInfo("America/Sao_Paulo")
        self.today = today or datetime.now(zone).date()
        self.data: dict[str, dict[str, Any]] = self._load()

    def _load(self) -> dict[str, dict[str, Any]]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            log.warning("Histórico ilegível (%s); começando do zero.", exc)
            return {}
        if not isinstance(raw, dict):
            return {}
        clean: dict[str, dict[str, Any]] = {}
        for item_id, entry in raw.items():
            if not isinstance(entry, dict):
                continue
            points = []
            for point in entry.get("p") or []:
                if isinstance(point, list) and len(point) == 2 and isinstance(point[1], (int, float)) and point[1] > 0:
                    points.append([str(point[0]), float(point[1])])
            if points:
                clean[str(item_id)] = {"t": str(entry.get("t") or ""), "p": sorted(points)}
        return clean

    def _previous_prices(self, item_id: str) -> list[float]:
        today = self.today.isoformat()
        entry = self.data.get(item_id)
        if not entry:
            return []
        return [price for day, price in entry["p"] if day < today]

    def annotate(self, products: Iterable[Product]) -> None:
        """Preenche os campos históricos usando apenas dias anteriores a hoje."""
        for product in products:
            previous = self._previous_prices(product.id)
            product.dias_monitorado = len(previous) + (0 if product.desatualizado else 1)
            if not previous:
                continue
            product.preco_min_historico = round(min(previous), 2)
            median = statistics.median(previous)
            product.preco_mediana_historico = round(median, 2)
            if len(previous) >= MIN_DAYS_FOR_VARIATION and median > 0:
                product.variacao_historica_pct = round((product.preco_atual - median) / median * 100, 1)
            if len(previous) >= MIN_DAYS_FOR_RECORD:
                product.menor_preco_historico = product.preco_atual < min(previous) * (1 - RECORD_TOLERANCE)

    def record(self, products: Iterable[Product]) -> None:
        """Registra o preço de hoje (mantém o menor do dia) e poda dados antigos."""
        today = self.today.isoformat()
        for product in products:
            if product.desatualizado or product.preco_atual <= 0:
                continue
            entry = self.data.setdefault(product.id, {"t": "", "p": []})
            entry["t"] = product.titulo[:60]
            points = entry["p"]
            if points and points[-1][0] == today:
                points[-1][1] = min(points[-1][1], product.preco_atual)
            else:
                points.append([today, product.preco_atual])
        self._prune()

    def _prune(self) -> None:
        cutoff = (self.today - timedelta(days=self.keep_days)).isoformat()
        for item_id in list(self.data):
            points = [p for p in self.data[item_id]["p"] if p[0] >= cutoff]
            if points:
                self.data[item_id]["p"] = points
            else:
                del self.data[item_id]

    def save(self) -> None:
        # Uma linha por produto: diffs pequenos no Git e arquivo enxuto.
        lines = [json.dumps(item_id) + ": " + json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
                 for item_id, entry in sorted(self.data.items())]
        _write_atomic(self.path, "{\n" + ",\n".join(lines) + ("\n" if lines else "") + "}\n")
        log.info("[Histórico] %d produtos com histórico salvo.", len(self.data))

    def export_for_site(self, products: Iterable[Product], folder: Path) -> int:
        """Publica o histórico dos produtos da vitrine, um arquivo por categoria.

        O site só baixa o arquivo da categoria quando alguém abre um produto,
        então o carregamento da vitrine continua leve. Retorna quantos produtos
        tiveram histórico publicado.
        """
        by_category: dict[str, dict[str, list[list[Any]]]] = {}
        for product in products:
            entry = self.data.get(product.id)
            if not entry or not SAFE_SLUG.match(product.categoria):
                continue
            points = [[day, round(price, 2)] for day, price in entry["p"]]
            by_category.setdefault(product.categoria, {})[product.id] = points

        folder.mkdir(parents=True, exist_ok=True)
        for slug, items in by_category.items():
            lines = [json.dumps(item_id) + ":" + json.dumps(points, separators=(",", ":"))
                     for item_id, points in sorted(items.items())]
            _write_atomic(folder / f"{slug}.json", "{\n" + ",\n".join(lines) + "\n}\n")
        for old in folder.glob("*.json"):
            if old.stem not in by_category:
                old.unlink()
        return sum(len(items) for items in by_category.values())


def _write_atomic(path: Path, text: str) -> None:
    """Grava em arquivo temporário e troca de uma vez: ninguém lê um arquivo pela metade."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

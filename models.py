"""Modelo de produto e utilitários de normalização compartilhados pelos coletores."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

SHOPEE_BASE_URL = "https://shopee.com.br"
# Só links para estes domínios (e subdomínios) são publicados na vitrine e no Telegram.
ALLOWED_LINK_HOSTS = ("shopee.com.br", "shope.ee")
VARIABLE_PRICE_TOLERANCE = 1.02  # preço máximo 2%+ acima do mínimo = produto com variações de preço


def is_safe_shopee_url(url: Any) -> bool:
    try:
        parts = urlsplit(str(url or "").strip())
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and any(host == h or host.endswith("." + h) for h in ALLOWED_LINK_HOSTS)


def safe_image_url(url: Any) -> str:
    text = str(url or "").strip()
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    return text if parts.scheme == "https" and parts.hostname else ""


@dataclass
class Product:
    id: str
    titulo: str
    categoria: str
    categoria_nome: str
    preco_atual: float
    preco_original: float | None
    percentual_desconto: int
    vendas: int
    vendas_texto: str
    avaliacao: float | None
    imagem_url: str
    url_limpa: str
    loja: str = ""
    comissao_percentual: float | None = None
    offer_link: str = ""
    fonte: str = ""
    palavra_chave: str = ""
    relevancia: int = 0
    faixa_preco: str = ""
    faixa_id: str = ""
    percentil_categoria: float | None = None
    affiliate_url: str = ""
    copy_divulgacao: str = ""
    coletado_em: str = ""
    desatualizado: bool = False
    comissao_estimada: float | None = None
    dias_monitorado: int = 0
    preco_min_historico: float | None = None
    preco_mediana_historico: float | None = None
    variacao_historica_pct: float | None = None
    menor_preco_historico: bool = False
    score_oportunidade: float = 0.0
    preco_maximo: float | None = None
    link_tipo: str = ""

    @property
    def preco_variavel(self) -> bool:
        return bool(self.preco_maximo and self.preco_maximo > self.preco_atual * VARIABLE_PRICE_TOLERANCE)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("offer_link", None)
        data["preco_variavel"] = self.preco_variavel
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Product | None":
        """Reconstrói um produto de um JSON anterior; devolve None se faltar o essencial."""
        if not is_safe_shopee_url(data.get("url_limpa")):
            return None
        known = {f.name for f in fields(cls)}
        payload = {k: v for k, v in data.items() if k in known}
        required = ("id", "titulo", "categoria", "preco_atual", "url_limpa")
        if any(not payload.get(key) for key in required):
            return None
        payload.setdefault("categoria_nome", payload["categoria"])
        payload.setdefault("preco_original", None)
        payload.setdefault("percentual_desconto", 0)
        payload.setdefault("vendas", 0)
        payload.setdefault("vendas_texto", "")
        payload.setdefault("avaliacao", None)
        payload.setdefault("imagem_url", "")
        price = to_float(payload["preco_atual"])
        if price is None or price <= 0:
            return None
        payload["preco_atual"] = price
        return cls(**payload)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("R$", "").replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def to_int(value: Any) -> int:
    number = to_float(value)
    return int(number) if number is not None else 0


def clean_title(text: Any) -> str:
    title = re.sub(r"\s+", " ", str(text or "")).strip()
    return title[:220]


def build_clean_url(shop_id: str | int, item_id: str | int) -> str:
    return f"{SHOPEE_BASE_URL}/product/{shop_id}/{item_id}"


def strip_query(url: str) -> str:
    return url.split("?", 1)[0].split("#", 1)[0]


def discount_percent(price: float, original: float | None) -> int:
    if not original or original <= price or original <= 0:
        return 0
    return max(0, min(99, round((1 - price / original) * 100)))


def original_from_discount(price: float, discount: int) -> float | None:
    if 0 < discount < 100:
        return round(price / (1 - discount / 100), 2)
    return None


def format_sold_text(sold: int) -> str:
    if sold <= 0:
        return ""
    if sold < 1000:
        return f"{sold} vendido" + ("s" if sold != 1 else "")
    if sold < 1_000_000:
        value = f"{sold / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"{value} mil vendidos"
    value = f"{sold / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{value} mi vendidos"

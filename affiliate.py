"""Camada de afiliado e gerador de copy de divulgação.

Ordem de preferência do link de cada produto:
1. Short-link oficial via ``generateShortLink`` (com sub-ID de rastreamento),
   com cache em disco para não repetir chamadas a cada execução.
2. ``offerLink`` devolvido pela própria API em ``productOfferV2`` (já é link afiliado).
3. Link de rastreamento montado com ``AFFILIATE_URL_TEMPLATE`` + ``SHOPEE_AFFILIATE_TAG``.
4. Sem credenciais nem tag: a URL limpa do produto (com aviso no log).
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote

from config import PRICE_BANDS, Settings
from models import Product, is_safe_shopee_url, utc_now_iso
from shopee_api import ShopeeAffiliateAPI, ShopeeAPIError

log = logging.getLogger("quartil.affiliate")

BAND_BY_ID = {band.id: band for band in PRICE_BANDS}
MAX_TITLE_IN_COPY = 90


def format_brl(value: float) -> str:
    text = f"{value:,.2f}"
    return "R$ " + text.replace(",", "_").replace(".", ",").replace("_", ".")


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,.-")
    return (cut or text[: limit - 1]) + "…"


def build_tracking_url(product: Product, settings: Settings) -> str:
    if not settings.affiliate_tag:
        return product.url_limpa
    return settings.affiliate_url_template.format(
        url=product.url_limpa,
        tag=quote(settings.affiliate_tag, safe=""),
        sub_id=quote(settings.sub_id or "quartil", safe=""),
        product_id=quote(product.id, safe=""),
    )


def build_copy(product: Product) -> str:
    """Texto pronto para WhatsApp/Telegram (*negrito* e ~riscado~ no padrão do WhatsApp)."""
    band = BAND_BY_ID.get(product.faixa_id, PRICE_BANDS[2])
    lines = [f"{band.emoji} *{band.label.upper()}* em {product.categoria_nome}"]
    if product.menor_preco_historico:
        lines.append(f"📉 *Menor preço em {product.dias_monitorado} dias de monitoramento*")
    elif product.variacao_historica_pct is not None and product.variacao_historica_pct <= -10:
        lines.append(f"📉 *{abs(product.variacao_historica_pct):.0f}% abaixo do preço habitual*")
    lines.append("")
    lines.append(f"📦 {_shorten(product.titulo, MAX_TITLE_IN_COPY)}")
    lines.append("")
    price = f"*{format_brl(product.preco_atual)}*"
    if product.preco_variavel:
        # Produto com variações (tamanho, cor, voltagem): o menor preço vale só para alguma delas.
        lines.append(f"💸 A partir de {price} (varia conforme a opção escolhida)")
    elif product.preco_original and product.preco_original > product.preco_atual:
        discount = f" (-{product.percentual_desconto}%)" if product.percentual_desconto else ""
        lines.append(f"💸 De ~{format_brl(product.preco_original)}~ por {price}{discount}")
    else:
        lines.append(f"💸 Por apenas {price}")

    social: list[str] = []
    if product.avaliacao:
        social.append(f"⭐ {product.avaliacao:.1f}".replace(".", ","))
    if product.vendas_texto:
        social.append(f"🛒 {product.vendas_texto}")
    if social:
        lines.append(" · ".join(social))

    lines.extend(["", f"👉 {product.affiliate_url}", "", "_Preço e estoque podem mudar a qualquer momento._"])
    return "\n".join(lines)


class AffiliateLinker:
    def __init__(self, settings: Settings, api_client: ShopeeAffiliateAPI | None = None) -> None:
        self.settings = settings
        self.api = api_client if settings.shortlink_enabled else None
        self.cache_path: Path = settings.shortlink_cache_path
        self.cache: dict[str, dict[str, Any]] = self._load_cache()
        self.calls = 0
        self.failures = 0
        self._dirty = False
        self._warned_no_tag = False

    def _cache_key(self, product: Product) -> str:
        return f"{product.url_limpa}|{self.settings.sub_id}"

    def _load_cache(self) -> dict[str, dict[str, Any]]:
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            log.warning("Cache de short-links ilegível (%s); começando do zero.", exc)
            return {}

    def save_cache(self) -> None:
        if not self._dirty:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.cache_path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(self.cache, handle, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, self.cache_path)
        self._dirty = False

    def link_for(self, product: Product) -> tuple[str, str]:
        """Retorna (url, tipo). Tipos: shortlink, offerlink, rastreio, sem_comissao."""
        key = self._cache_key(product)
        cached = self.cache.get(key)
        if cached and is_safe_shopee_url(cached.get("url")):
            return str(cached["url"]), "shortlink"

        can_call = (
            self.api is not None
            and self.calls < self.settings.shortlink_max_calls
            and self.failures < 5
        )
        if can_call:
            self.calls += 1
            try:
                link = self.api.generate_short_link(product.url_limpa, sub_ids=[self.settings.sub_id, product.categoria])
                self.cache[key] = {"url": link, "criado_em": utc_now_iso()}
                self._dirty = True
                return link, "shortlink"
            except ShopeeAPIError as exc:
                self.failures += 1
                log.warning("generateShortLink falhou para %s: %s", product.id, exc)
                if exc.is_auth_error:
                    self.api = None

        if is_safe_shopee_url(product.offer_link):
            return product.offer_link, "offerlink"

        if not self.settings.affiliate_tag and not self._warned_no_tag:
            log.warning("Sem API e sem SHOPEE_AFFILIATE_TAG: os links NÃO vão gerar comissão.")
            self._warned_no_tag = True
        if not self.settings.affiliate_tag:
            return product.url_limpa, "sem_comissao"
        return build_tracking_url(product, self.settings), "rastreio"

    def apply(self, products: Iterable[Product]) -> None:
        for product in products:
            product.affiliate_url, product.link_tipo = self.link_for(product)
            product.copy_divulgacao = build_copy(product)
        self.save_cache()
        if self.calls:
            log.info("[Afiliado] %d short-links novos gerados (%d falhas).", self.calls - self.failures, self.failures)

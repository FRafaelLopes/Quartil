"""Coletor oficial: Shopee Affiliate Open API (GraphQL) do Shopee Afiliados Brasil.

Autenticação (documentação oficial do Open API):
    Authorization: SHA256 Credential={AppId}, Timestamp={Timestamp}, Signature={Signature}
    Signature = SHA256(AppId + Timestamp + Payload + Secret)   (hex, minúsculo)

``Payload`` é exatamente o corpo JSON enviado. Por isso o corpo é serializado
uma única vez e os mesmos bytes são assinados e enviados.
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import time
from typing import Any, Iterable

import requests

from config import Category, Settings
from models import (
    Product,
    build_clean_url,
    clean_title,
    format_sold_text,
    is_safe_shopee_url,
    original_from_discount,
    safe_image_url,
    strip_query,
    to_float,
    to_int,
    utc_now_iso,
)

log = logging.getLogger("quartil.api")

# sortType do productOfferV2
SORT_RELEVANCE_DESC = 1
SORT_ITEM_SOLD_DESC = 2
SORT_PRICE_DESC = 3
SORT_PRICE_ASC = 4
SORT_COMMISSION_DESC = 5

MAX_PAGE_LIMIT = 50

# Conjunto completo de campos e um conjunto mínimo: se a Shopee remover/renomear
# algum campo opcional, o cliente refaz a consulta com o conjunto mínimo em vez de parar.
FULL_FIELDS = (
    "itemId productName price priceMin priceMax priceDiscountRate sales ratingStar "
    "imageUrl shopName shopId productLink offerLink commissionRate productCatIds"
)
SAFE_FIELDS = "itemId productName priceMin priceMax sales ratingStar imageUrl shopName shopId productLink offerLink"

RATE_LIMIT_CODES = {10030}
AUTH_ERROR_CODES = {10020, 10031, 10032, 10033, 10034, 10035}


class ShopeeAPIError(RuntimeError):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message if code is None else f"[{code}] {message}")
        self.code = code

    @property
    def is_auth_error(self) -> bool:
        text = str(self).lower()
        return self.code in AUTH_ERROR_CODES or any(
            word in text for word in ("signature", "credential", "unauthorized", "invalid appid", "expired")
        )

    @property
    def hint(self) -> str:
        """Orientação em português para os erros mais comuns (códigos confirmados na API real)."""
        hints = {
            10020: "Assinatura inválida: confira SHOPEE_APP_ID e SHOPEE_APP_SECRET (sem espaços) e o relógio do computador.",
            10030: "Limite de requisições atingido: aumente API_MIN_INTERVAL ou reduza ITEMS_PER_KEYWORD.",
            10035: "Sua conta ainda não tem acesso à Open API. No painel affiliate.shopee.com.br, solicite o acesso "
                   "à Open API e aguarde a aprovação; depois confira o AppID e o Secret.",
        }
        if self.code in hints:
            return hints[self.code]
        if self.is_auth_error:
            return "Credenciais recusadas: confira SHOPEE_APP_ID e SHOPEE_APP_SECRET."
        return ""

    @property
    def is_schema_error(self) -> bool:
        text = str(self).lower()
        return "cannot query field" in text or "unknown field" in text or "field" in text and "undefined" in text


def _sanitize_sub_id(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value or "")[:50]


class ShopeeAffiliateAPI:
    """Cliente mínimo e resiliente para o GraphQL do Shopee Afiliados."""

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        endpoint: str,
        timeout: int = 30,
        min_interval: float = 0.6,
        max_retries: int = 4,
    ) -> None:
        if not app_id or not app_secret:
            raise ValueError("SHOPEE_APP_ID e SHOPEE_APP_SECRET são obrigatórios para usar a API.")
        self.app_id = app_id
        self.app_secret = app_secret
        self.endpoint = endpoint
        self.timeout = timeout
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.calls = 0
        self._fields = FULL_FIELDS
        self._last_call = 0.0
        self.session = requests.Session()
        self.session.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "quartil/1.0 (+https://github.com)",
        })

    @classmethod
    def from_settings(cls, settings: Settings) -> "ShopeeAffiliateAPI":
        return cls(
            app_id=settings.app_id,
            app_secret=settings.app_secret,
            endpoint=settings.api_endpoint,
            timeout=settings.api_timeout,
            min_interval=settings.api_min_interval,
        )

    # ------------------------------------------------------------------ core
    def _authorization(self, payload: str) -> str:
        timestamp = str(int(time.time()))
        factor = f"{self.app_id}{timestamp}{payload}{self.app_secret}"
        signature = hashlib.sha256(factor.encode("utf-8")).hexdigest()
        return f"SHA256 Credential={self.app_id}, Timestamp={timestamp}, Signature={signature}"

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_call
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_call = time.monotonic()

    @staticmethod
    def _backoff(attempt: int) -> float:
        return min(60.0, (2 ** attempt) + random.uniform(0.0, 1.0))

    def execute(self, query: str) -> dict[str, Any]:
        payload = json.dumps({"query": query}, ensure_ascii=True, separators=(",", ":"))
        body = payload.encode("utf-8")
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            headers = {"Authorization": self._authorization(payload)}
            try:
                response = self.session.post(self.endpoint, data=body, headers=headers, timeout=self.timeout)
            except requests.RequestException as exc:
                last_error = exc
                wait = self._backoff(attempt)
                log.warning("Falha de rede na API (%s). Nova tentativa em %.1fs.", exc, wait)
                time.sleep(wait)
                continue

            self.calls += 1
            if response.status_code == 429 or response.status_code >= 500:
                wait = self._backoff(attempt + 1)
                last_error = ShopeeAPIError(f"HTTP {response.status_code}")
                log.warning("API respondeu HTTP %s. Nova tentativa em %.1fs.", response.status_code, wait)
                time.sleep(wait)
                continue

            try:
                data = response.json()
            except ValueError as exc:
                raise ShopeeAPIError(f"Resposta não-JSON (HTTP {response.status_code}): {response.text[:200]}") from exc

            errors = data.get("errors") or []
            if errors:
                first = errors[0] if isinstance(errors[0], dict) else {"message": str(errors[0])}
                extensions = first.get("extensions") or {}
                code_raw = extensions.get("code")
                code = int(code_raw) if str(code_raw).isdigit() else None
                message = str(first.get("message") or extensions.get("message") or "erro desconhecido")
                if code in RATE_LIMIT_CODES or "rate limit" in message.lower() or "too many" in message.lower():
                    wait = self._backoff(attempt + 2)
                    last_error = ShopeeAPIError(message, code)
                    log.warning("Limite de requisições da API atingido. Aguardando %.1fs.", wait)
                    time.sleep(wait)
                    continue
                raise ShopeeAPIError(message, code)

            if response.status_code != 200:
                raise ShopeeAPIError(f"HTTP {response.status_code}: {response.text[:200]}")
            return data.get("data") or {}

        raise ShopeeAPIError(f"Tentativas esgotadas: {last_error}")

    # ------------------------------------------------------------ operations
    def product_offers(
        self,
        *,
        keyword: str | None = None,
        cat_id: int | None = None,
        sort_type: int = SORT_ITEM_SOLD_DESC,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Consulta ``productOfferV2``. Retorna (nodes, has_next_page)."""
        args = [f"sortType: {int(sort_type)}", f"page: {int(page)}", f"limit: {max(1, min(MAX_PAGE_LIMIT, int(limit)))}"]
        if keyword:
            args.append(f"keyword: {json.dumps(keyword, ensure_ascii=True)}")
        if cat_id:
            args.append(f"productCatId: {int(cat_id)}")

        def build(selection: str) -> str:
            return (
                "{ productOfferV2(" + ", ".join(args) + ") { nodes { " + selection
                + " } pageInfo { page limit hasNextPage } } }"
            )

        try:
            data = self.execute(build(self._fields))
        except ShopeeAPIError as exc:
            if self._fields != SAFE_FIELDS and exc.is_schema_error:
                log.warning("API recusou algum campo opcional (%s). Usando conjunto mínimo de campos.", exc)
                self._fields = SAFE_FIELDS
                data = self.execute(build(self._fields))
            else:
                raise

        block = data.get("productOfferV2") or {}
        nodes = [n for n in (block.get("nodes") or []) if isinstance(n, dict)]
        has_next = bool((block.get("pageInfo") or {}).get("hasNextPage"))
        return nodes, has_next

    def generate_short_link(self, origin_url: str, sub_ids: Iterable[str] = ()) -> str:
        """Converte qualquer URL da Shopee em short-link oficial rastreável (s.shopee.com.br)."""
        clean_subs = [s for s in (_sanitize_sub_id(x) for x in sub_ids) if s][:5]
        sub_part = ""
        if clean_subs:
            sub_part = ", subIds: [" + ", ".join(json.dumps(s) for s in clean_subs) + "]"
        query = (
            "mutation { generateShortLink(input: { originUrl: "
            + json.dumps(origin_url, ensure_ascii=True) + sub_part + " }) { shortLink } }"
        )
        data = self.execute(query)
        link = str((data.get("generateShortLink") or {}).get("shortLink") or "").strip()
        if not is_safe_shopee_url(link):
            raise ShopeeAPIError(f"shortLink inválido para {origin_url}")
        return link


# ---------------------------------------------------------------------------
# Conversão API -> Product
# ---------------------------------------------------------------------------
def node_to_product(node: dict[str, Any], category: Category, keyword: str) -> Product | None:
    item_id = str(node.get("itemId") or "").strip()
    if not item_id.isdigit():
        return None

    price = to_float(node.get("priceMin")) or to_float(node.get("price")) or to_float(node.get("priceMax"))
    if price is None or price <= 0:
        return None
    price_max = to_float(node.get("priceMax"))

    discount = max(0, min(95, to_int(node.get("priceDiscountRate"))))
    original = original_from_discount(price, discount)

    shop_id = str(node.get("shopId") or "").strip()
    product_link = str(node.get("productLink") or "").strip()
    if shop_id.isdigit():
        url_limpa = build_clean_url(shop_id, item_id)
    elif is_safe_shopee_url(product_link):
        url_limpa = strip_query(product_link)
    else:
        return None

    offer_link = str(node.get("offerLink") or "").strip()
    if not is_safe_shopee_url(offer_link):
        offer_link = ""

    # A API devolve a taxa como fração ("0.07" = 7%).
    commission = to_float(node.get("commissionRate"))
    if commission is not None:
        commission = round(commission * 100, 2) if commission < 1 else round(commission, 2)
        if not 0 < commission <= 100:
            commission = None

    rating = to_float(node.get("ratingStar"))
    sales = to_int(node.get("sales"))

    return Product(
        id=item_id,
        titulo=clean_title(node.get("productName")),
        categoria=category.slug,
        categoria_nome=category.nome,
        preco_atual=round(price, 2),
        preco_original=original,
        percentual_desconto=discount,
        vendas=sales,
        vendas_texto=format_sold_text(sales),
        avaliacao=round(rating, 2) if rating else None,
        imagem_url=safe_image_url(node.get("imageUrl")),
        url_limpa=url_limpa,
        loja=str(node.get("shopName") or "")[:80],
        comissao_percentual=commission,
        offer_link=offer_link,
        preco_maximo=round(price_max, 2) if price_max and price_max > price else None,
        fonte="api",
        palavra_chave=keyword,
        coletado_em=utc_now_iso(),
    )


def collect_category(client: ShopeeAffiliateAPI, category: Category, settings: Settings) -> list[Product]:
    """Coleta os mais vendidos de uma categoria combinando suas palavras-chave."""
    found: dict[str, Product] = {}
    # (rótulo, palavra-chave, id da categoria, ordenação, alvo de itens)
    queries: list[tuple[str, str | None, int | None, int, int]] = []
    # Consultas extras ordenadas por comissão: trazem itens que pagam melhor.
    # A demanda continua filtrada por MIN_SALES e pesa na nota de oportunidade.
    commission_target = max(5, settings.items_per_keyword // 2)
    reserved_for_commission = commission_target * min(settings.api_commission_queries, len(category.keywords))
    sales_cap = max(1, settings.max_items_per_category - reserved_for_commission)

    # A cota de mais vendidos é dividida igualmente entre as buscas: assim a
    # primeira palavra-chave não ocupa a categoria inteira sozinha.
    sales_queries = len(category.keywords) + (1 if category.shopee_cat_id else 0)
    share = max(5, min(settings.items_per_keyword, -(-sales_cap // max(1, sales_queries))))
    if category.shopee_cat_id:
        queries.append((f"cat:{category.shopee_cat_id}", None, category.shopee_cat_id, SORT_ITEM_SOLD_DESC, share))
    queries.extend((kw, kw, None, SORT_ITEM_SOLD_DESC, share) for kw in category.keywords)
    queries.extend(
        (f"{kw} [comissão]", kw, None, SORT_COMMISSION_DESC, commission_target)
        for kw in category.keywords[: settings.api_commission_queries]
    )

    for label, keyword, cat_id, sort_type, target in queries:
        cap = settings.max_items_per_category if sort_type == SORT_COMMISSION_DESC else sales_cap
        if len(found) >= cap:
            continue
        page = 1
        gathered = 0
        while gathered < target:
            try:
                nodes, has_next = client.product_offers(
                    keyword=keyword,
                    cat_id=cat_id,
                    sort_type=sort_type,
                    page=page,
                    limit=min(MAX_PAGE_LIMIT, target),
                )
            except ShopeeAPIError as exc:
                if exc.is_auth_error:
                    raise
                log.warning("[%s] Consulta '%s' falhou: %s", category.slug, label, exc)
                break
            for node in nodes:
                product = node_to_product(node, category, label)
                if product is None or product.vendas < settings.min_sales or product.id in found:
                    continue
                found[product.id] = product
                gathered += 1
                if gathered >= target or len(found) >= cap:
                    break
            if not has_next or not nodes or len(found) >= cap or page >= 5:
                break
            page += 1

    products = sorted(found.values(), key=lambda p: p.vendas, reverse=True)
    for rank, product in enumerate(products, start=1):
        product.relevancia = rank
    log.info("[API] %-22s %3d produtos", category.nome, len(products))
    return products


def collect_with_api(settings: Settings, categories: Iterable[Category]) -> tuple[list[Product], ShopeeAffiliateAPI]:
    client = ShopeeAffiliateAPI.from_settings(settings)
    products: list[Product] = []
    for category in categories:
        products.extend(collect_category(client, category, settings))
    log.info("[API] Coleta concluída: %d produtos em %d chamadas.", len(products), client.calls)
    return products, client

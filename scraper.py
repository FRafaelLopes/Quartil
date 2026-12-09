"""Coletor fallback: Playwright + playwright-stealth no seu IP residencial.

Estratégia anti-quebra: em vez de depender de seletores CSS, o scraper escuta as
respostas JSON internas que a própria página da Shopee baixa (``/api/v4/...``)
e procura nelas, de forma recursiva, qualquer objeto com cara de produto
(``itemid`` + ``shopid`` + nome/preço). Mudanças de layout não quebram a coleta.

Economia de memória: imagens, fontes, mídia e rastreadores são abortados via
``route.abort()``. Comportamento humano: rolagem gradual e atrasos aleatórios.

Sessão persistente: a Shopee costuma exigir login para buscar. Rode
``python main.py --login`` uma vez, faça login na janela que abrir, e os cookies
ficam salvos em ``SCRAPER_USER_DATA_DIR`` para as próximas execuções headless.
"""
from __future__ import annotations

import logging
import random
import time
from typing import Any, Iterable, Iterator
from urllib.parse import quote

from config import Category, Settings
from models import (
    Product,
    build_clean_url,
    clean_title,
    discount_percent,
    format_sold_text,
    original_from_discount,
    safe_image_url,
    to_float,
    to_int,
    utc_now_iso,
)

log = logging.getLogger("quartil.scraper")

SHOPEE_BASE = "https://shopee.com.br"
IMAGE_CDN = "https://down-br.img.susercontent.com/file/"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
BLOCKED_RESOURCE_TYPES = {"image", "media", "font"}
BLOCKED_URL_PARTS = (
    "google-analytics.com", "googletagmanager.com", "doubleclick.net", "facebook.net",
    "connect.facebook", "hotjar", "tiktok.com/i18n/pixel", "criteo", "clarity.ms",
)
JSON_ENDPOINT_PARTS = ("/api/v4/", "/api/v2/")
LOGIN_MARKERS = ("/buyer/login", "/buyer/signup")
CHALLENGE_MARKERS = ("/verify/traffic", "/verify/captcha", "anti_bot", "/verify/")


class LoginRequiredError(RuntimeError):
    """A Shopee redirecionou para a tela de login."""


class BlockedError(RuntimeError):
    """A Shopee apresentou verificação anti-robô (captcha / tráfego)."""


# ---------------------------------------------------------------------------
# Stealth: compatível com playwright-stealth 1.x e 2.x
# ---------------------------------------------------------------------------
def _apply_stealth(page: Any) -> None:
    try:
        from playwright_stealth import Stealth  # versão 2.x

        Stealth().apply_stealth_sync(page)
        return
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001 - stealth é um extra, nunca deve derrubar a coleta
        log.debug("Stealth 2.x falhou: %s", exc)
    try:
        from playwright_stealth import stealth_sync  # versão 1.x

        stealth_sync(page)
    except ImportError:
        log.warning("playwright-stealth não instalado; seguindo sem camuflagem.")
    except Exception as exc:  # noqa: BLE001
        log.debug("Stealth 1.x falhou: %s", exc)


# ---------------------------------------------------------------------------
# Extração genérica a partir do JSON interno
# ---------------------------------------------------------------------------
def _looks_like_item(node: dict[str, Any]) -> bool:
    has_ids = ("itemid" in node or "item_id" in node) and ("shopid" in node or "shop_id" in node)
    if not has_ids:
        return False
    return any(key in node for key in ("name", "price", "item_card_displayed_asset", "item_card_display_price"))


def iter_raw_items(node: Any, depth: int = 0) -> Iterator[dict[str, Any]]:
    if depth > 14:
        return
    if isinstance(node, dict):
        if _looks_like_item(node):
            yield node
            return
        for value in node.values():
            yield from iter_raw_items(value, depth + 1)
    elif isinstance(node, list):
        for value in node:
            yield from iter_raw_items(value, depth + 1)


def _scale_price(value: Any) -> float | None:
    """Preços internos da Shopee vêm multiplicados por 100000 (R$ 19,90 -> 1990000)."""
    number = to_float(value)
    if number is None or number <= 0:
        return None
    if number >= 1000:
        number = number / 100000
    # Abaixo de R$ 0,10 é quase certamente escala errada (valor já em reais dividido de novo).
    if number < 0.10:
        return None
    return round(number, 2)


def _parse_discount(value: Any) -> int:
    if value is None:
        return 0
    text = str(value).replace("%", "").replace("-", "").strip()
    return max(0, min(95, to_int(text)))


def raw_item_to_product(raw: dict[str, Any], category: Category, keyword: str) -> Product | None:
    item_id = str(raw.get("itemid") or raw.get("item_id") or "").strip()
    shop_id = str(raw.get("shopid") or raw.get("shop_id") or "").strip()
    if not item_id.isdigit() or not shop_id.isdigit():
        return None

    asset = raw.get("item_card_displayed_asset") or {}
    price_block = raw.get("item_card_display_price") or {}
    sold_block = raw.get("item_card_display_sold_count") or {}
    if not isinstance(asset, dict):
        asset = {}
    if not isinstance(price_block, dict):
        price_block = {}
    if not isinstance(sold_block, dict):
        sold_block = {}

    title = clean_title(raw.get("name") or asset.get("name"))
    if not title:
        return None

    price = _scale_price(raw.get("price")) or _scale_price(price_block.get("price")) or _scale_price(raw.get("price_min"))
    if price is None:
        return None
    price_max = _scale_price(raw.get("price_max")) or _scale_price(price_block.get("price_max"))

    original = (
        _scale_price(raw.get("price_before_discount"))
        or _scale_price(price_block.get("strikethrough_price"))
        or _scale_price(raw.get("price_min_before_discount"))
    )
    if original is not None and original <= price:
        original = None

    discount = discount_percent(price, original)
    if discount == 0:
        discount = _parse_discount(raw.get("raw_discount")) or _parse_discount(raw.get("discount")) \
            or _parse_discount(price_block.get("discount"))
        if discount and original is None:
            original = original_from_discount(price, discount)

    sold = (
        to_int(raw.get("historical_sold"))
        or to_int(sold_block.get("historical_sold_count"))
        or to_int(raw.get("sold"))
        or to_int(sold_block.get("monthly_sold_count"))
    )
    sold_text = str(
        sold_block.get("historical_sold_count_text") or sold_block.get("display_sold_count_text") or ""
    ).strip() or format_sold_text(sold)

    rating_block = raw.get("item_rating") or {}
    rating = to_float(rating_block.get("rating_star") if isinstance(rating_block, dict) else None)
    if rating is None:
        rating = to_float(raw.get("rating_star"))

    image = str(raw.get("image") or asset.get("image") or "").strip()
    if image and not image.startswith("http"):
        image = IMAGE_CDN + quote(image, safe="")
    image = safe_image_url(image)

    return Product(
        id=item_id,
        titulo=title,
        categoria=category.slug,
        categoria_nome=category.nome,
        preco_atual=price,
        preco_original=original,
        percentual_desconto=discount,
        vendas=sold,
        vendas_texto=sold_text,
        avaliacao=round(rating, 2) if rating else None,
        imagem_url=image,
        url_limpa=build_clean_url(shop_id, item_id),
        loja=str(raw.get("shop_name") or asset.get("shop_name") or "")[:80],
        preco_maximo=price_max if price_max and price_max > price else None,
        fonte="scraper",
        palavra_chave=keyword,
        coletado_em=utc_now_iso(),
    )


# Erros que a API interna da Shopee devolve no lugar dos resultados.
SHOPEE_BLOCK_ERRORS = {90309999, 90309998, 90300011}


def detect_block_signal(payload: Any) -> str | None:
    """Reconhece a resposta de bloqueio da Shopee.

    Exemplo real (sem login): {"is_login": false, "error": 90309999, "redirect_to_error_page": true}
    Retorna "login", "blocked" ou None.
    """
    if not isinstance(payload, dict):
        return None
    error = payload.get("error")
    if not payload.get("redirect_to_error_page") and error not in SHOPEE_BLOCK_ERRORS:
        return None
    return "login" if payload.get("is_login") is False else "blocked"


# ---------------------------------------------------------------------------
# Navegador
# ---------------------------------------------------------------------------
class ShopeeScraper:
    def __init__(self, settings: Settings, headless: bool | None = None) -> None:
        self.settings = settings
        self.headless = settings.scraper_headless if headless is None else headless
        self._pw: Any = None
        self._context: Any = None
        self.page: Any = None
        self._payloads: list[Any] = []
        self._signal: str | None = None
        self._warmed_up = False

    def __enter__(self) -> "ShopeeScraper":
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Modo scraper (experimental) precisa do Playwright. Rode: pip install -r requirements-scraper.txt && python -m playwright install chromium"
            ) from exc

        self.settings.scraper_user_data_dir.mkdir(parents=True, exist_ok=True)
        self._pw = sync_playwright().start()
        self._context = self._pw.chromium.launch_persistent_context(
            user_data_dir=str(self.settings.scraper_user_data_dir),
            headless=self.headless,
            locale="pt-BR",
            timezone_id="America/Sao_Paulo",
            user_agent=USER_AGENT,
            viewport={"width": 1366, "height": 900},
            extra_http_headers={"Accept-Language": "pt-BR,pt;q=0.9,en;q=0.6"},
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--disable-extensions",
                "--no-first-run",
                "--no-default-browser-check",
                "--mute-audio",
            ],
        )
        self._context.set_default_timeout(self.settings.scraper_timeout_ms)
        self._context.route("**/*", self._route)
        self.page = self._context.pages[0] if self._context.pages else self._context.new_page()
        _apply_stealth(self.page)
        self.page.on("response", self._on_response)
        return self

    def __exit__(self, *exc_info: object) -> None:
        try:
            if self._context is not None:
                self._context.close()
        finally:
            if self._pw is not None:
                self._pw.stop()

    # ---------------------------------------------------------------- hooks
    @staticmethod
    def _route(route: Any) -> None:
        request = route.request
        if request.resource_type in BLOCKED_RESOURCE_TYPES or any(p in request.url for p in BLOCKED_URL_PARTS):
            route.abort()
        else:
            route.continue_()

    def _on_response(self, response: Any) -> None:
        """Lê o corpo na hora: se a Shopee redirecionar a página, corpos antigos deixam de existir."""
        url = response.url
        if not any(part in url for part in JSON_ENDPOINT_PARTS):
            return
        if response.request.resource_type not in ("xhr", "fetch"):
            return
        try:
            payload = response.json()
        except Exception:  # noqa: BLE001 - respostas não-JSON ou já descartadas são ignoradas
            return
        signal = detect_block_signal(payload)
        if signal and "/api/v4/search/" in url:
            self._signal = signal
        self._payloads.append(payload)

    # -------------------------------------------------------------- helpers
    def _jitter(self, scale: float = 1.0) -> None:
        low, high = self.settings.scraper_min_delay, self.settings.scraper_max_delay
        time.sleep(random.uniform(low, high) * scale)

    def _check_page_state(self) -> None:
        url = self.page.url
        signal, self._signal = self._signal, None
        if signal == "login" or any(marker in url for marker in LOGIN_MARKERS) or (
            "/verify/" in url and "is_logged_in=false" in url
        ):
            raise LoginRequiredError(
                "A Shopee pediu login. Rode 'python main.py --login', entre na sua conta e tente de novo."
            )
        if signal == "blocked" or any(marker in url for marker in CHALLENGE_MARKERS):
            raise BlockedError("A Shopee exibiu verificação anti-robô. Aguarde algumas horas antes de tentar de novo.")

    def _human_scroll(self) -> None:
        for _ in range(self.settings.scraper_scroll_steps):
            self.page.mouse.move(random.randint(200, 1100), random.randint(150, 750))
            self.page.mouse.wheel(0, random.randint(550, 1100))
            self.page.wait_for_timeout(random.randint(700, 1600))
        self.page.wait_for_timeout(random.randint(800, 1500))

    def _drain_items(self) -> list[dict[str, Any]]:
        payloads, self._payloads = self._payloads, []
        items: list[dict[str, Any]] = []
        for payload in payloads:
            items.extend(iter_raw_items(payload))
        return items

    def warm_up(self) -> None:
        if self._warmed_up:
            return
        self.page.goto(SHOPEE_BASE, wait_until="domcontentloaded")
        self._jitter(0.6)
        self._check_page_state()
        self._payloads.clear()
        self._warmed_up = True

    # ------------------------------------------------------------------ api
    def search(self, category: Category, keyword: str) -> list[Product]:
        self.warm_up()
        self._payloads.clear()
        self._signal = None
        url = f"{SHOPEE_BASE}/search?keyword={quote(keyword)}&sortBy=sales"
        self.page.goto(url, wait_until="domcontentloaded")
        self._check_page_state()
        try:
            self.page.wait_for_response(
                lambda r: "/api/v4/search/" in r.url, timeout=min(20000, self.settings.scraper_timeout_ms)
            )
        except Exception:  # noqa: BLE001 - a rolagem abaixo ainda pode disparar as requisições
            log.debug("Nenhuma resposta de busca imediata para '%s'.", keyword)
        self._human_scroll()
        self._check_page_state()

        products: list[Product] = []
        seen: set[str] = set()
        for raw in self._drain_items():
            product = raw_item_to_product(raw, category, keyword)
            if product is None or product.id in seen:
                continue
            seen.add(product.id)
            products.append(product)
        return products


def collect_with_scraper(settings: Settings, categories: Iterable[Category]) -> list[Product]:
    all_products: list[Product] = []
    with ShopeeScraper(settings) as scraper:
        for category in categories:
            found: dict[str, Product] = {}
            for keyword in category.keywords:
                if len(found) >= settings.max_items_per_category:
                    break
                try:
                    results = scraper.search(category, keyword)
                except (LoginRequiredError, BlockedError) as exc:
                    log.error("[Scraper] %s", exc)
                    all_products.extend(_finalize(found))
                    return all_products
                except Exception as exc:  # noqa: BLE001 - uma palavra-chave com erro não derruba a categoria
                    log.warning("[Scraper] '%s' falhou: %s", keyword, exc)
                    scraper._jitter()
                    continue
                added = 0
                for product in sorted(results, key=lambda p: p.vendas, reverse=True):
                    if product.vendas < settings.min_sales or product.id in found:
                        continue
                    found[product.id] = product
                    added += 1
                    if added >= settings.items_per_keyword or len(found) >= settings.max_items_per_category:
                        break
                log.debug("[Scraper] '%s': %d novos", keyword, added)
                scraper._jitter()
            finalized = _finalize(found)
            log.info("[Scraper] %-22s %3d produtos", category.nome, len(finalized))
            all_products.extend(finalized)
            scraper._jitter(1.5)
    return all_products


def _finalize(found: dict[str, Product]) -> list[Product]:
    products = sorted(found.values(), key=lambda p: p.vendas, reverse=True)
    for rank, product in enumerate(products, start=1):
        product.relevancia = rank
    return products


def open_login_browser(settings: Settings) -> None:
    """Abre um navegador visível para você fazer login uma vez; a sessão fica salva."""
    with ShopeeScraper(settings, headless=False) as scraper:
        scraper.page.goto(f"{SHOPEE_BASE}/buyer/login", wait_until="domcontentloaded")
        print("\n>>> Faça login na Shopee na janela aberta (e resolva qualquer verificação).")
        input(">>> Quando a página inicial aparecer logada, volte aqui e pressione ENTER... ")
    print("Sessão salva em", settings.scraper_user_data_dir)

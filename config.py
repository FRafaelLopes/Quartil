"""Configuração central do Quartil.

Tudo que é ajustável vem do arquivo ``.env`` (execução local) ou de variáveis de
ambiente / GitHub Secrets (GitHub Actions). As categorias monitoradas ficam aqui,
em código, para que mudanças nelas passem por revisão no Git.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)

PROJECT_NAME = "Quartil"
PROJECT_TAGLINE = "Ofertas medidas, comissões no automático."
SCHEMA_VERSION = 1


# ---------------------------------------------------------------------------
# Leitura tolerante de variáveis de ambiente
# ---------------------------------------------------------------------------
def _env_str(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None:
        return default
    value = value.strip()
    return value if value else default


def _env_int(name: str, default: int, minimum: int | None = None) -> int:
    raw = _env_str(name)
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    if minimum is not None and value < minimum:
        value = minimum
    return value


def _env_float(name: str, default: float, minimum: float | None = None) -> float:
    raw = _env_str(name).replace(",", ".")
    try:
        value = float(raw) if raw else default
    except ValueError:
        value = default
    if minimum is not None and value < minimum:
        value = minimum
    return value


def _env_bool(name: str, default: bool) -> bool:
    raw = _env_str(name).lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "sim", "s", "on"}


def _env_path(name: str, default: str) -> Path:
    path = Path(_env_str(name, default))
    return path if path.is_absolute() else BASE_DIR / path


# ---------------------------------------------------------------------------
# Categorias monitoradas
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Category:
    """Uma categoria da vitrine.

    ``keywords`` são as buscas usadas para encontrar os mais vendidos (ordenadas
    por vendas). ``shopee_cat_id`` é opcional: se você souber o ID numérico da
    categoria na Shopee Brasil, a API também consulta por categoria.
    """

    slug: str
    nome: str
    keywords: tuple[str, ...]
    shopee_cat_id: int | None = None


CATEGORIES: tuple[Category, ...] = (
    Category("eletronicos", "Eletrônicos", (
        "fone de ouvido bluetooth", "smartwatch", "caixa de som bluetooth", "carregador turbo usb c",
        "fone sem fio", "camera wifi", "lampada inteligente", "microfone lapela", "controle gamer",
    )),
    Category("informatica", "Informática", (
        "mouse sem fio", "teclado mecanico", "ssd", "hub usb c", "suporte notebook",
        "headset gamer", "webcam full hd", "pendrive", "mousepad gamer", "roteador wifi",
    )),
    Category("celulares-acessorios", "Celulares e Acessórios", (
        "capinha celular", "pelicula 3d", "cabo usb c", "power bank",
        "carregador sem fio", "suporte celular mesa", "fone com fio", "ring light", "cartao de memoria",
    )),
    Category("casa-cozinha", "Casa e Cozinha", (
        "organizador de cozinha", "jogo de panelas", "garrafa termica", "potes hermeticos", "utensilios de silicone",
        "air fryer acessorios", "jogo de facas", "mixer portatil", "escorredor de louca",
    )),
    Category("casa-decoracao", "Casa e Decoração", (
        "luminaria led", "fita led", "tapete sala", "organizador guarda roupa",
        "cortina blackout", "jogo de cama", "quadro decorativo", "espelho decorativo", "almofada decorativa",
    )),
    Category("moda-feminina", "Moda Feminina", (
        "vestido feminino", "conjunto feminino", "bolsa feminina", "cropped feminino",
        "calca jeans feminina", "biquini", "sandalia feminina", "legging", "blusa feminina",
    )),
    Category("moda-masculina", "Moda Masculina", (
        "camiseta masculina", "bermuda masculina", "tenis masculino", "relogio masculino",
        "calca masculina", "moletom masculino", "carteira masculina", "chinelo masculino", "camisa polo",
    )),
    Category("beleza", "Beleza e Cuidados", (
        "skincare", "perfume feminino", "maquiagem", "secador de cabelo", "escova alisadora",
        "perfume masculino", "protetor solar", "prancha de cabelo", "kit pinceis maquiagem", "hidratante corporal",
    )),
    Category("ferramentas", "Ferramentas", (
        "parafusadeira", "jogo de chaves", "trena laser", "kit ferramentas", "furadeira",
        "lanterna led", "alicate", "nivel a laser", "lavadora alta pressao",
    )),
    Category("esporte-fitness", "Esporte e Fitness", (
        "garrafa academia", "elastico exercicio", "tapete yoga", "corda de pular",
        "halteres", "luva academia", "roupa de academia", "bicicleta acessorios", "bola de futebol",
    )),
    Category("bebes-infantil", "Bebês e Infantil", (
        "brinquedo educativo", "roupa bebe", "mordedor bebe", "brinquedo infantil",
        "lego", "boneca", "mochila infantil", "body bebe", "fralda de pano",
    )),
    Category("pet", "Pet Shop", (
        "brinquedo cachorro", "cama pet", "arranhador gato", "comedouro pet",
        "coleira", "roupa pet", "fonte para gatos", "tapete higienico", "caixa de transporte pet",
    )),
    Category("automotivo", "Automotivo", (
        "suporte celular carro", "aspirador automotivo", "capa banco carro", "carregador veicular",
        "camera de re", "organizador porta malas", "lampada led farol", "tapete automotivo", "cheirinho carro",
    )),
)
CATEGORIES_BY_SLUG: dict[str, Category] = {c.slug: c for c in CATEGORIES}


# ---------------------------------------------------------------------------
# Faixas de preço
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PriceBand:
    id: str
    label: str
    emoji: str
    cor: str


PRICE_BANDS: tuple[PriceBand, ...] = (
    PriceBand("muito-barato", "Muito Barato", "🔥", "#0f9d58"),
    PriceBand("barato", "Barato", "💚", "#5bb318"),
    PriceBand("mediano", "Mediano", "🟡", "#e0a100"),
    PriceBand("caro", "Caro", "🟠", "#f0700a"),
    PriceBand("muito-caro", "Muito Caro", "🔴", "#d93025"),
)

DEFAULT_PERCENTILES: tuple[float, float, float, float] = (15.0, 35.0, 65.0, 85.0)

# Usado quando a categoria tem poucos itens para percentis confiáveis:
# razão preço / mediana da categoria. < 0.60 Muito Barato, < 0.85 Barato,
# <= 1.15 Mediano, <= 1.50 Caro, acima disso Muito Caro.
MEDIAN_RATIO_CUTOFFS: tuple[float, float, float, float] = (0.60, 0.85, 1.15, 1.50)


def _parse_percentiles(raw: str) -> tuple[float, float, float, float]:
    """Lê ``15,35,65,85``; se inválido (fora de 0–100 ou fora de ordem), usa o padrão."""
    if not raw:
        return DEFAULT_PERCENTILES
    try:
        values = tuple(float(part.strip()) for part in raw.split(","))
    except ValueError:
        return DEFAULT_PERCENTILES
    if len(values) != 4:
        return DEFAULT_PERCENTILES
    if not all(0.0 < v < 100.0 for v in values):
        return DEFAULT_PERCENTILES
    if not all(a < b for a, b in zip(values, values[1:])):
        return DEFAULT_PERCENTILES
    return values  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
VALID_MODES = ("api", "scraper", "auto")

DEFAULT_AFFILIATE_TEMPLATE = (
    "{url}?utm_source=an_{tag}&utm_medium=affiliates&utm_campaign=id_{sub_id}&utm_content={product_id}"
)


@dataclass(frozen=True)
class Settings:
    collector_mode: str
    app_id: str
    app_secret: str
    affiliate_tag: str
    sub_id: str
    api_endpoint: str
    api_timeout: int
    api_min_interval: float
    items_per_keyword: int
    max_items_per_category: int
    min_sales: int
    price_percentiles: tuple[float, float, float, float]
    min_items_for_percentile: int
    shortlink_enabled: bool
    shortlink_max_calls: int
    affiliate_url_template: str
    scraper_headless: bool
    scraper_min_delay: float
    scraper_max_delay: float
    scraper_scroll_steps: int
    scraper_timeout_ms: int
    scraper_user_data_dir: Path
    output_path: Path
    shortlink_cache_path: Path
    timezone: str
    log_level: str
    api_commission_queries: int
    history_path: Path
    history_days: int
    site_url: str
    seo_pages_enabled: bool
    telegram_bot_token: str
    telegram_chat_id: str
    telegram_max_posts: int
    telegram_min_score: float
    telegram_bands: tuple[str, ...]
    telegram_repost_days: int
    telegram_max_per_category: int
    telegram_state_path: Path
    telegram_alert_chat_id: str
    alerts_path: Path

    @property
    def has_api_credentials(self) -> bool:
        return bool(self.app_id and self.app_secret)

    @property
    def has_telegram(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


def load_settings(**overrides: object) -> Settings:
    """Monta as configurações a partir do ambiente. ``overrides`` vence o ambiente."""
    mode = _env_str("COLLECTOR_MODE", "api").lower()
    if mode not in VALID_MODES:
        mode = "api"

    min_delay = _env_float("SCRAPER_MIN_DELAY", 2.5, minimum=0.0)
    max_delay = _env_float("SCRAPER_MAX_DELAY", 6.0, minimum=0.0)
    if max_delay < min_delay:
        min_delay, max_delay = max_delay, min_delay

    template = _env_str("AFFILIATE_URL_TEMPLATE", DEFAULT_AFFILIATE_TEMPLATE)
    if "{url}" not in template:
        template = DEFAULT_AFFILIATE_TEMPLATE

    settings = Settings(
        collector_mode=mode,
        app_id=_env_str("SHOPEE_APP_ID"),
        app_secret=_env_str("SHOPEE_APP_SECRET"),
        affiliate_tag=_env_str("SHOPEE_AFFILIATE_TAG"),
        sub_id=_env_str("SHOPEE_SUB_ID", "quartil"),
        api_endpoint=_env_str("SHOPEE_API_URL", "https://open-api.affiliate.shopee.com.br/graphql"),
        api_timeout=_env_int("API_TIMEOUT_SECONDS", 30, minimum=5),
        api_min_interval=_env_float("API_MIN_INTERVAL", 0.6, minimum=0.0),
        items_per_keyword=_env_int("ITEMS_PER_KEYWORD", 30, minimum=1),
        max_items_per_category=_env_int("MAX_ITEMS_PER_CATEGORY", 120, minimum=1),
        min_sales=_env_int("MIN_SALES", 0, minimum=0),
        price_percentiles=_parse_percentiles(_env_str("PRICE_PERCENTILES")),
        min_items_for_percentile=_env_int("MIN_ITEMS_FOR_PERCENTILE", 8, minimum=3),
        shortlink_enabled=_env_bool("SHORTLINK_ENABLED", True),
        shortlink_max_calls=_env_int("SHORTLINK_MAX_CALLS", 400, minimum=0),
        affiliate_url_template=template,
        scraper_headless=_env_bool("SCRAPER_HEADLESS", True),
        scraper_min_delay=min_delay,
        scraper_max_delay=max_delay,
        scraper_scroll_steps=_env_int("SCRAPER_SCROLL_STEPS", 6, minimum=1),
        scraper_timeout_ms=_env_int("SCRAPER_TIMEOUT_MS", 45000, minimum=5000),
        scraper_user_data_dir=_env_path("SCRAPER_USER_DATA_DIR", ".browser_profile"),
        output_path=_env_path("OUTPUT_PATH", "docs/data/produtos.json"),
        shortlink_cache_path=_env_path("SHORTLINK_CACHE_PATH", "data/shortlink_cache.json"),
        timezone=_env_str("TIMEZONE", "America/Sao_Paulo"),
        log_level=_env_str("LOG_LEVEL", "INFO").upper(),
        api_commission_queries=_env_int("API_COMMISSION_QUERIES", 2, minimum=0),
        history_path=_env_path("HISTORY_PATH", "data/historico_precos.json"),
        history_days=_env_int("HISTORY_DAYS", 60, minimum=7),
        site_url=_env_str("SITE_URL").rstrip("/"),
        seo_pages_enabled=_env_bool("SEO_PAGES_ENABLED", True),
        telegram_bot_token=_env_str("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=_env_str("TELEGRAM_CHAT_ID"),
        telegram_max_posts=_env_int("TELEGRAM_MAX_POSTS", 5, minimum=0),
        telegram_min_score=_env_float("TELEGRAM_MIN_SCORE", 55.0, minimum=0.0),
        telegram_bands=tuple(
            b for b in (x.strip() for x in _env_str("TELEGRAM_BANDS", "muito-barato,barato").split(","))
            if b in {band.id for band in PRICE_BANDS}
        ) or ("muito-barato", "barato"),
        telegram_repost_days=_env_int("TELEGRAM_REPOST_DAYS", 7, minimum=1),
        telegram_max_per_category=_env_int("TELEGRAM_MAX_PER_CATEGORY", 2, minimum=1),
        telegram_state_path=_env_path("TELEGRAM_STATE_PATH", "data/telegram_postados.json"),
        telegram_alert_chat_id=_env_str("TELEGRAM_ALERT_CHAT_ID"),
        alerts_path=_env_path("ALERTS_PATH", "alertas.txt"),
    )
    clean = {k: v for k, v in overrides.items() if v is not None}
    return replace(settings, **clean) if clean else settings

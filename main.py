"""Quartil: orquestrador do pipeline.

    coleta (API ou scraper) -> deduplicação -> reaproveitamento de categorias vazias
    -> classificação por categoria -> links de afiliado + copy -> docs/data/produtos.json

Exemplos:
    python main.py                       # usa COLLECTOR_MODE do .env
    python main.py --mode scraper        # força o scraper (IP residencial)
    python main.py --categories pet,beleza --dry-run
    python main.py --login               # abre o navegador para salvar o login da Shopee
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from config import (
    CATEGORIES,
    CATEGORIES_BY_SLUG,
    PRICE_BANDS,
    PROJECT_NAME,
    PROJECT_TAGLINE,
    SCHEMA_VERSION,
    VALID_MODES,
    Category,
    Settings,
    load_settings,
)
from affiliate import AffiliateLinker
from alerts import load_alerts
from classifier import classify_products
from history import PriceHistory
from models import Product
from scoring import score_products
from shopee_api import ShopeeAPIError
from site_builder import build_site
from telegram_bot import TelegramPublisher

log = logging.getLogger("quartil")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"{PROJECT_NAME}: {PROJECT_TAGLINE}")
    parser.add_argument("--mode", choices=VALID_MODES, help="sobrescreve COLLECTOR_MODE")
    parser.add_argument("--categories", help="slugs separados por vírgula (padrão: todas)")
    parser.add_argument("--output", help="caminho do JSON de saída (padrão: OUTPUT_PATH)")
    parser.add_argument("--dry-run", action="store_true", help="executa tudo mas não grava arquivos")
    parser.add_argument("--headful", action="store_true", help="scraper com janela visível (depuração)")
    parser.add_argument("--login", action="store_true", help="abre o navegador para login manual na Shopee")
    parser.add_argument("--list-categories", action="store_true", help="lista as categorias configuradas")
    parser.add_argument("--no-telegram", action="store_true", help="não publica no Telegram nesta execução")
    parser.add_argument("--telegram-test", action="store_true", help="envia uma mensagem de teste ao Telegram")
    return parser.parse_args(argv)


def setup_logging(level: str) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )


def select_categories(raw: str | None) -> tuple[Category, ...]:
    if not raw:
        return CATEGORIES
    slugs = [s.strip() for s in raw.split(",") if s.strip()]
    unknown = [s for s in slugs if s not in CATEGORIES_BY_SLUG]
    if unknown:
        raise SystemExit(f"Categorias desconhecidas: {', '.join(unknown)}. Use --list-categories.")
    return tuple(CATEGORIES_BY_SLUG[s] for s in slugs)


def load_previous(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("JSON anterior ilegível (%s); ignorando.", exc)
        return None


# ---------------------------------------------------------------------------
# Coleta
# ---------------------------------------------------------------------------
def _run_api(settings: Settings, categories: tuple[Category, ...]) -> tuple[list[Product], Any]:
    from shopee_api import collect_with_api

    return collect_with_api(settings, categories)


def _run_scraper(settings: Settings, categories: tuple[Category, ...]) -> list[Product]:
    from scraper import collect_with_scraper

    return collect_with_scraper(settings, categories)


def _api_client_for_links(settings: Settings) -> Any:
    if not settings.has_api_credentials:
        return None
    from shopee_api import ShopeeAffiliateAPI

    return ShopeeAffiliateAPI.from_settings(settings)


def collect(settings: Settings, categories: tuple[Category, ...]) -> tuple[list[Product], str, Any]:
    """Retorna (produtos, fonte_usada, cliente_api_ou_None)."""
    mode = settings.collector_mode

    if mode == "api":
        if not settings.has_api_credentials:
            raise SystemExit("COLLECTOR_MODE=api exige SHOPEE_APP_ID e SHOPEE_APP_SECRET.")
        products, client = _run_api(settings, categories)
        return products, "api", client

    if mode == "auto" and settings.has_api_credentials:
        try:
            products, client = _run_api(settings, categories)
            if products:
                return products, "api", client
            log.warning("API não retornou produtos; tentando o scraper.")
        except ShopeeAPIError as exc:
            log.error("Falha na API (%s); tentando o scraper.", exc)
            if exc.hint:
                log.error("Como resolver: %s", exc.hint)
            if exc.is_auth_error:
                # Credenciais recusadas: não adianta tentar gerar short-links com elas.
                return _run_scraper(settings, categories), "scraper", None
        except Exception as exc:  # noqa: BLE001 - no modo auto qualquer falha da API aciona o fallback
            log.error("Falha na API (%s); tentando o scraper.", exc)
        return _run_scraper(settings, categories), "scraper", _api_client_for_links(settings)

    if mode == "auto":
        log.info("Sem credenciais da API: usando o scraper.")
    return _run_scraper(settings, categories), "scraper", _api_client_for_links(settings)


# ---------------------------------------------------------------------------
# Pós-processamento
# ---------------------------------------------------------------------------
def dedupe(products: list[Product]) -> list[Product]:
    """Um produto aparece uma única vez: na primeira categoria em que foi coletado."""
    seen: set[str] = set()
    unique: list[Product] = []
    for product in products:
        if product.id in seen or not product.titulo or product.preco_atual <= 0:
            continue
        seen.add(product.id)
        unique.append(product)
    return unique


def carry_over(
    products: list[Product],
    previous: dict[str, Any] | None,
    categories: tuple[Category, ...],
) -> tuple[list[Product], list[str]]:
    """Categorias que voltaram vazias nesta execução mantêm os itens da execução anterior."""
    if not previous:
        return products, []
    present = {p.categoria for p in products}
    ids = {p.id for p in products}
    wanted = {c.slug for c in categories}
    missing = wanted - present
    carried_slugs: set[str] = set()
    for raw in previous.get("produtos") or []:
        if not isinstance(raw, dict) or raw.get("categoria") not in missing:
            continue
        product = Product.from_dict(raw)
        if product is None or product.id in ids:
            continue
        product.desatualizado = True
        products.append(product)
        ids.add(product.id)
        carried_slugs.add(product.categoria)
    return products, sorted(carried_slugs)


def build_payload(
    products: list[Product],
    stats: list[dict[str, Any]],
    source: str,
    settings: Settings,
    carried: list[str],
) -> dict[str, Any]:
    try:
        tz = ZoneInfo(settings.timezone)
    except Exception:  # noqa: BLE001 - fuso inválido no .env não deve parar o pipeline
        tz = ZoneInfo("America/Sao_Paulo")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    ordered = sorted(products, key=lambda p: (p.categoria, p.relevancia or 10**9, -p.vendas))
    return {
        "projeto": PROJECT_NAME,
        "tagline": PROJECT_TAGLINE,
        "versao_schema": SCHEMA_VERSION,
        "gerado_em": now.isoformat(),
        "gerado_em_local": now.astimezone(tz).isoformat(),
        "fonte": source,
        "total_produtos": len(ordered),
        "categorias_reaproveitadas": carried,
        "faixas": [{"id": b.id, "label": b.label, "emoji": b.emoji, "cor": b.cor} for b in PRICE_BANDS],
        "percentis": list(settings.price_percentiles),
        "categorias": stats,
        "produtos": [p.to_dict() for p in ordered],
    }


def compact_json(payload: dict[str, Any]) -> str:
    """JSON sem espaços, com cada item de lista em sua própria linha.

    Fica bem menor que o JSON indentado e, como cada produto ocupa uma linha,
    o Git guarda só as linhas que mudaram entre uma atualização e outra.
    """

    def dump(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    parts = []
    for key, value in payload.items():
        if isinstance(value, list) and value:
            body = "[\n" + ",\n".join(dump(item) for item in value) + "\n]"
        else:
            body = dump(value)
        parts.append(dump(key) + ":" + body)
    return "{\n" + ",\n".join(parts) + "\n}\n"


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Grava em arquivo temporário e troca de uma vez: o site nunca vê um JSON pela metade."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(compact_json(payload))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------------------
# Entrada
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    overrides: dict[str, Any] = {"collector_mode": args.mode}
    if args.output:
        overrides["output_path"] = Path(args.output).resolve()
    if args.headful:
        overrides["scraper_headless"] = False
    settings = load_settings(**overrides)
    setup_logging(settings.log_level)

    if args.list_categories:
        for category in CATEGORIES:
            print(f"{category.slug:24} {category.nome:26} {', '.join(category.keywords)}")
        return 0

    if args.login:
        from scraper import open_login_browser

        open_login_browser(settings)
        return 0

    if args.telegram_test:
        if not settings.has_telegram:
            log.error("Defina TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID no .env.")
            return 1
        TelegramPublisher(settings).send_test()
        log.info("Mensagem de teste enviada para %s.", settings.telegram_chat_id)
        return 0

    categories = select_categories(args.categories)
    started = time.monotonic()
    log.info("%s | modo=%s | %d categorias", PROJECT_NAME, settings.collector_mode, len(categories))

    if settings.collector_mode == "api" and not settings.has_api_credentials:
        log.error("O Quartil precisa da Shopee Affiliate Open API (gratuita, na sua conta do Shopee Afiliados).")
        log.error("Configure as chaves com: configurar.bat (Windows) ou python configurar.py")
        log.error("Ainda sem acesso? Solicite em %s → Open API e aguarde a aprovação.", "https://affiliate.shopee.com.br")
        return 1

    previous = load_previous(settings.output_path)
    try:
        products, source, api_client = collect(settings, categories)
    except ShopeeAPIError as exc:
        log.error("API da Shopee recusou a coleta: %s", exc)
        if exc.hint:
            log.error("Como resolver: %s", exc.hint)
        log.error("O JSON publicado NÃO foi alterado.")
        return 1
    except Exception as exc:  # noqa: BLE001 - falha inesperada não pode publicar dados pela metade
        log.exception("Falha inesperada na coleta (%s). O JSON publicado NÃO foi alterado.", exc)
        return 1
    products = dedupe(products)
    fresh = len(products)
    if fresh == 0:
        log.error("Nenhum produto coletado. O JSON publicado NÃO foi alterado.")
        return 1

    products, carried = carry_over(products, previous, categories)
    if carried:
        log.warning("Categorias sem dados novos (mantidos os anteriores): %s", ", ".join(carried))

    stats = classify_products(products, settings)

    history = PriceHistory(settings.history_path, settings.history_days, settings.timezone)
    history.annotate(products)
    score_products(products)

    linker = AffiliateLinker(settings, api_client)
    if args.dry_run:
        linker.save_cache = lambda: None  # type: ignore[method-assign]
    linker.apply(products)

    payload = build_payload(products, stats, source, settings, carried)
    elapsed = time.monotonic() - started

    counts = {band.label: sum(1 for p in products if p.faixa_id == band.id) for band in PRICE_BANDS}
    summary = " | ".join(f"{label}: {n}" for label, n in counts.items())
    drops = sum(1 for p in products if p.menor_preco_historico)
    if args.dry_run:
        log.info("[dry-run] %d produtos (%d novos) em %.0fs. %s", len(products), fresh, elapsed, summary)
        _log_top(products)
        return 0

    write_json_atomic(settings.output_path, payload)
    history.record(products)
    history.save()
    exported = history.export_for_site(products, settings.output_path.parent / "historico")
    log.info("[Histórico] gráfico de preço publicado para %d produtos.", exported)
    log.info("Gravado %s: %d produtos (%d novos) em %.0fs.", settings.output_path, len(products), fresh, elapsed)
    log.info("%s | menor preço histórico: %d", summary, drops)
    _log_top(products)

    if settings.seo_pages_enabled:
        try:
            build_site(products, stats, payload, settings)
        except OSError as exc:
            log.warning("Falha ao gerar páginas de categoria: %s", exc)

    if settings.has_telegram and not args.no_telegram:
        try:
            publisher = TelegramPublisher(settings)
            publisher.publish(products)
            publisher.send_alerts(products, load_alerts(settings.alerts_path))
        except Exception as exc:  # noqa: BLE001 - falha no Telegram nunca deve derrubar a vitrine
            log.warning("[Telegram] Publicação falhou: %s", exc)
    return 0


def _log_top(products: list[Product], n: int = 5) -> None:
    top = sorted((p for p in products if not p.desatualizado), key=lambda p: p.score_oportunidade, reverse=True)[:n]
    for product in top:
        commission = f" | comissão ~R$ {product.comissao_estimada:.2f}" if product.comissao_estimada else ""
        log.info("  ★ %5.1f  %-12s R$ %8.2f  %s%s", product.score_oportunidade, product.faixa_preco,
                 product.preco_atual, product.titulo[:55], commission)


if __name__ == "__main__":
    sys.exit(main())

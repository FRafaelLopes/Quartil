"""Publicação automática das melhores ofertas num canal/grupo do Telegram (gratuito).

Configuração (.env ou GitHub Secrets):
    TELEGRAM_BOT_TOKEN   token do @BotFather
    TELEGRAM_CHAT_ID     @nome_do_canal (canal público) ou ID numérico (ex.: -1001234567890)

Regras de seleção (evitam spam e repetição):
- só faixas de TELEGRAM_BANDS (padrão: Muito Barato e Barato) e nota >= TELEGRAM_MIN_SCORE;
- nunca dados desatualizados;
- no máximo TELEGRAM_MAX_PER_CATEGORY por categoria em cada rodada;
- não repete um produto por TELEGRAM_REPOST_DAYS dias, a menos que o preço tenha caído 5%+ desde o último post.
O estado fica em data/telegram_postados.json (versionado, custo zero).
"""
from __future__ import annotations

import html
import json
import logging
import os
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

import requests

from affiliate import format_brl
from alerts import Watch, due_alerts, state_key
from config import PRICE_BANDS, Settings
from models import Product, is_safe_shopee_url

log = logging.getLogger("quartil.telegram")

API_BASE = "https://api.telegram.org/bot{token}/{method}"
CAPTION_LIMIT = 1024
REPOST_PRICE_DROP = 0.05
STATE_RETENTION_DAYS = 60
BAND_BY_ID = {band.id: band for band in PRICE_BANDS}


class TelegramError(RuntimeError):
    pass


def build_caption(product: Product) -> str:
    """Legenda em HTML do Telegram (o Telegram não usa a sintaxe *negrito* do WhatsApp)."""
    band = BAND_BY_ID.get(product.faixa_id, PRICE_BANDS[2])
    esc = html.escape
    lines = [f"{band.emoji} <b>{esc(band.label.upper())}</b> em {esc(product.categoria_nome)}"]
    if product.menor_preco_historico:
        lines.append(f"📉 <b>Menor preço em {product.dias_monitorado} dias de monitoramento</b>")
    elif product.variacao_historica_pct is not None and product.variacao_historica_pct <= -10:
        lines.append(f"📉 <b>{abs(product.variacao_historica_pct):.0f}% abaixo do preço habitual</b>")
    lines.append("")
    title = product.titulo if len(product.titulo) <= 120 else product.titulo[:119].rsplit(" ", 1)[0] + "…"
    lines.append(f"📦 {esc(title)}")
    lines.append("")
    price = f"<b>{esc(format_brl(product.preco_atual))}</b>"
    if product.preco_variavel:
        lines.append(f"💸 A partir de {price} (varia conforme a opção)")
    elif product.preco_original and product.preco_original > product.preco_atual:
        lines.append(f"💸 De <s>{esc(format_brl(product.preco_original))}</s> por {price} (-{product.percentual_desconto}%)")
    else:
        lines.append(f"💸 Por {price}")
    social = []
    if product.avaliacao:
        social.append(f"⭐ {product.avaliacao:.1f}".replace(".", ","))
    if product.vendas_texto:
        social.append(f"🛒 {esc(product.vendas_texto)}")
    if social:
        lines.append(" · ".join(social))
    lines.append("")
    lines.append(f'👉 <a href="{esc(product.affiliate_url, quote=True)}">Ver oferta na Shopee</a>')
    lines.append("<i>Preço e estoque podem mudar a qualquer momento.</i>")
    caption = "\n".join(lines)
    return caption[:CAPTION_LIMIT]


def build_alert_caption(product: Product, watch: Watch) -> str:
    esc = html.escape
    title = product.titulo if len(product.titulo) <= 120 else product.titulo[:119].rsplit(" ", 1)[0] + "…"
    lines = ["🔔 <b>Alerta de preço</b>", "", f"📦 {esc(title)}", ""]
    price = f"<b>{esc(format_brl(product.preco_atual))}</b>"
    if watch.target:
        lines.append(f"💸 Agora por {price} (seu alvo: {esc(format_brl(watch.target))})")
    else:
        lines.append(f"💸 Agora por {price}, o menor preço em {product.dias_monitorado} dias")
    if product.preco_min_historico and not product.menor_preco_historico:
        lines.append(f"📉 Menor preço já registrado: {esc(format_brl(product.preco_min_historico))}")
    lines.append("")
    lines.append(f'👉 <a href="{esc(product.affiliate_url, quote=True)}">Ver na Shopee</a>')
    return "\n".join(lines)[:CAPTION_LIMIT]


class TelegramPublisher:
    def __init__(self, settings: Settings, session: requests.Session | None = None, now: datetime | None = None) -> None:
        self.settings = settings
        self.session = session or requests.Session()
        self.now = now or datetime.now(timezone.utc)
        self.state_path: Path = settings.telegram_state_path
        self.state: dict[str, dict[str, Any]] = self._load_state()

    # ----------------------------------------------------------------- state
    def _load_state(self) -> dict[str, dict[str, Any]]:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            log.warning("Estado do Telegram ilegível (%s); começando do zero.", exc)
            return {}

    def save_state(self) -> None:
        cutoff = self.now - timedelta(days=STATE_RETENTION_DAYS)
        self.state = {k: v for k, v in self.state.items() if _parse_time(v.get("em")) >= cutoff}
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.state_path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(self.state, handle, ensure_ascii=False, indent=1, sort_keys=True)
            handle.write("\n")
        os.replace(tmp, self.state_path)

    # ------------------------------------------------------------- selection
    def _recently_posted(self, product: Product) -> bool:
        entry = self.state.get(product.id)
        if not entry:
            return False
        posted_at = _parse_time(entry.get("em"))
        if self.now - posted_at >= timedelta(days=self.settings.telegram_repost_days):
            return False
        last_price = float(entry.get("preco") or 0)
        return not (last_price > 0 and product.preco_atual <= last_price * (1 - REPOST_PRICE_DROP))

    def select(self, products: Iterable[Product]) -> list[Product]:
        candidates = [
            p for p in products
            if not p.desatualizado
            and p.faixa_id in self.settings.telegram_bands
            and p.score_oportunidade >= self.settings.telegram_min_score
            and is_safe_shopee_url(p.affiliate_url)
            and p.link_tipo != "sem_comissao"
            and not self._recently_posted(p)
        ]
        candidates.sort(key=lambda p: p.score_oportunidade, reverse=True)
        chosen: list[Product] = []
        per_category: dict[str, int] = {}
        for product in candidates:
            if len(chosen) >= self.settings.telegram_max_posts:
                break
            if per_category.get(product.categoria, 0) >= self.settings.telegram_max_per_category:
                continue
            per_category[product.categoria] = per_category.get(product.categoria, 0) + 1
            chosen.append(product)
        return chosen

    # -------------------------------------------------------------- sending
    def _call(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = API_BASE.format(token=self.settings.telegram_bot_token, method=method)
        for attempt in range(1, 4):
            try:
                response = self.session.post(url, json=payload, timeout=30)
            except requests.RequestException as exc:
                if attempt == 3:
                    # A URL contém o token do bot: nunca deixe ele chegar ao log.
                    message = str(exc).replace(self.settings.telegram_bot_token, "***")
                    raise TelegramError(f"falha de rede: {message}") from None
                time.sleep(2 * attempt)
                continue
            try:
                data = response.json()
            except ValueError as exc:
                raise TelegramError(f"resposta inválida (HTTP {response.status_code})") from exc
            if data.get("ok"):
                return data.get("result") or {}
            retry_after = (data.get("parameters") or {}).get("retry_after")
            if response.status_code == 429 and retry_after and attempt < 3:
                time.sleep(min(60, int(retry_after)) + 1)
                continue
            raise TelegramError(f"{method}: {data.get('description', 'erro desconhecido')}")
        raise TelegramError(f"{method}: tentativas esgotadas")

    def send_product(self, product: Product) -> None:
        caption = build_caption(product)
        keyboard = {"inline_keyboard": [[{"text": "🛒 Ver oferta", "url": product.affiliate_url}]]}
        base = {"chat_id": self.settings.telegram_chat_id, "parse_mode": "HTML", "reply_markup": keyboard}
        if product.imagem_url.startswith("http"):
            try:
                self._call("sendPhoto", {**base, "photo": product.imagem_url, "caption": caption})
                return
            except TelegramError as exc:
                log.debug("sendPhoto falhou (%s); enviando só texto.", exc)
        self._call("sendMessage", {**base, "text": caption, "disable_web_page_preview": False})

    def send_test(self) -> None:
        self._call("sendMessage", {
            "chat_id": self.settings.telegram_chat_id,
            "text": "✅ Quartil conectado! As melhores ofertas vão aparecer aqui automaticamente.",
        })

    def send_alerts(self, products: Iterable[Product], watches: Iterable[Watch]) -> int:
        """Avisa os produtos vigiados em alertas.txt que ficaram baratos."""
        due = due_alerts(products, watches, self.state, self.now)
        if not due:
            return 0
        chat_id = self.settings.telegram_alert_chat_id or self.settings.telegram_chat_id
        sent = 0
        for product, watch in due:
            caption = build_alert_caption(product, watch)
            keyboard = {"inline_keyboard": [[{"text": "🛒 Ver na Shopee", "url": product.affiliate_url}]]}
            try:
                self._call("sendMessage", {"chat_id": chat_id, "parse_mode": "HTML", "text": caption,
                                           "reply_markup": keyboard, "disable_web_page_preview": False})
            except TelegramError as exc:
                log.warning("[Alertas] Falha ao avisar %s: %s", product.id, exc)
                continue
            self.state[state_key(product.id)] = {"em": self.now.isoformat(), "preco": product.preco_atual}
            sent += 1
            time.sleep(1.1)
        self.save_state()
        log.info("[Alertas] %d alerta(s) de preço enviados.", sent)
        return sent

    def publish(self, products: Iterable[Product]) -> int:
        chosen = self.select(products)
        if not chosen:
            log.info("[Telegram] Nenhuma oferta nova acima da nota mínima.")
            return 0
        sent = 0
        for product in chosen:
            try:
                self.send_product(product)
            except TelegramError as exc:
                log.warning("[Telegram] Falha ao postar %s: %s", product.id, exc)
                if "chat not found" in str(exc).lower() or "unauthorized" in str(exc).lower():
                    break
                continue
            self.state[product.id] = {"em": self.now.isoformat(), "preco": product.preco_atual}
            sent += 1
            time.sleep(3.2)  # limite do Telegram: ~20 mensagens/minuto por grupo
        self.save_state()
        log.info("[Telegram] %d ofertas publicadas.", sent)
        return sent


def _parse_time(value: Any) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.fromtimestamp(0, tz=timezone.utc)

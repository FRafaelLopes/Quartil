from datetime import datetime, timedelta, timezone

from alerts import due_alerts, parse_alerts, state_key
from telegram_bot import TelegramPublisher, build_alert_caption

NOW = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)
LINK = "https://s.shopee.com.br/abc"


def test_parse_alerts_accepts_ids_links_and_targets():
    text = """
    # comentário
    22712345678
    https://shopee.com.br/product/123/33300011122 45,90   # com alvo
    https://shopee.com.br/Fone-Bluetooth-i.555.44400011122 R$ 99.5
    isto não é um produto
    55500011122 barato
    """
    watches = {w.item_id: w for w in parse_alerts(text)}
    assert set(watches) == {"22712345678", "33300011122", "44400011122", "55500011122"}
    assert watches["22712345678"].target is None
    assert watches["33300011122"].target == 45.9
    assert watches["44400011122"].target == 99.5
    assert watches["55500011122"].target is None  # alvo inválido vira "menor preço"


def test_due_alerts_target_record_and_no_repeat(mk):
    watches = parse_alerts("10001 50\n10002\n10003 10\n10004")
    products = [
        mk(10001, preco=49.9, affiliate_url=LINK),                               # abaixo do alvo
        mk(10002, preco=30.0, affiliate_url=LINK, menor_preco_historico=True),   # menor preço
        mk(10003, preco=20.0, affiliate_url=LINK),                               # acima do alvo
        mk(10004, preco=20.0, affiliate_url=LINK, menor_preco_historico=False),  # sem recorde
    ]
    due = due_alerts(products, watches, {}, NOW)
    assert sorted(p.id for p, _ in due) == ["10001", "10002"]

    # Já avisado no mesmo preço há pouco tempo: não repete.
    state = {state_key("10001"): {"em": (NOW - timedelta(days=1)).isoformat(), "preco": 49.9}}
    assert "10001" not in [p.id for p, _ in due_alerts(products, watches, state, NOW)]
    # Caiu mais: avisa de novo.
    cheaper = [mk(10001, preco=45.0, affiliate_url=LINK)]
    assert [p.id for p, _ in due_alerts(cheaper, watches, state, NOW)] == ["10001"]
    # Depois de 30 dias, o mesmo preço pode avisar de novo.
    old = {state_key("10001"): {"em": (NOW - timedelta(days=31)).isoformat(), "preco": 49.9}}
    assert [p.id for p, _ in due_alerts(products[:1], watches, old, NOW)] == ["10001"]


def test_due_alerts_ignores_stale_and_unsafe(mk):
    watches = parse_alerts("10001 100\n10002 100")
    products = [mk(10001, preco=10.0, affiliate_url=LINK, desatualizado=True), mk(10002, preco=10.0, affiliate_url="https://evil.com/x")]
    assert due_alerts(products, watches, {}, NOW) == []


def test_send_alerts_uses_alert_chat_and_records_state(settings, mk, monkeypatch):
    calls = []
    settings = settings.__class__(**{**settings.__dict__, "telegram_bot_token": "123:abc", "telegram_chat_id": "@canal",
                                     "telegram_alert_chat_id": "987654"})
    publisher = TelegramPublisher(settings, now=NOW)
    monkeypatch.setattr(publisher, "_call", lambda method, payload: calls.append((method, payload)) or {})
    monkeypatch.setattr("telegram_bot.time.sleep", lambda s: None)
    product = mk(10007, preco=39.9, affiliate_url=LINK, titulo="Fone <b>Bluetooth</b>")
    sent = publisher.send_alerts([product], parse_alerts("10007 40"))
    assert sent == 1
    method, payload = calls[0]
    assert method == "sendMessage" and payload["chat_id"] == "987654"
    assert "Fone &lt;b&gt;Bluetooth&lt;/b&gt;" in payload["text"] and "seu alvo: R$ 40,00" in payload["text"]
    assert publisher.state[state_key("10007")]["preco"] == 39.9
    assert publisher.send_alerts([product], parse_alerts("10007 40")) == 0  # não repete


def test_alert_caption_without_target(mk):
    product = mk(10008, preco=30.0, affiliate_url=LINK, menor_preco_historico=True, dias_monitorado=12)
    caption = build_alert_caption(product, parse_alerts("10008")[0])
    assert "menor preço em 12 dias" in caption and LINK in caption

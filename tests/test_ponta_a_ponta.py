"""Ponta a ponta: o programa inteiro contra uma API da Shopee simulada (sem internet)."""
import hashlib
import http.server
import json
import threading

import pytest

import main
from tests import fake_shopee_api as fake


@pytest.fixture
def fake_api(settings, monkeypatch):
    fake.STATS.update({"offers": 0, "shortlinks": 0, "rate_limited": 0, "bad_signature": 0})
    fake._rate_once["done"] = False
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), fake.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("SHOPEE_API_URL", f"http://127.0.0.1:{server.server_address[1]}/graphql")
    monkeypatch.setenv("SHOPEE_APP_ID", fake.APP_ID)
    monkeypatch.setenv("SHOPEE_APP_SECRET", fake.SECRET)
    monkeypatch.setenv("API_MIN_INTERVAL", "0")
    yield settings
    server.shutdown()


def test_pipeline_completo_com_api_simulada(fake_api, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "maria/quartil")
    status_path = fake_api.output_path.parent / "status.json"
    assert main.main(["--no-telegram", "--categories", "pet,beleza"]) == 0
    assert json.loads(status_path.read_text(encoding="utf-8"))["estado"] == "ok"

    data = json.loads(fake_api.output_path.read_text(encoding="utf-8"))
    products = data["produtos"]
    assert {p["categoria"] for p in products} == {"pet", "beleza"}
    assert len(products) == 240
    assert all(p["affiliate_url"].startswith("https://s.shopee.com.br/") for p in products)
    assert all(p["affiliate_url"] in p["copy_divulgacao"] for p in products)
    assert {p["faixa_id"] for p in products} == {"muito-barato", "barato", "mediano", "caro", "muito-caro"}
    assert fake.STATS["rate_limited"] == 1 and fake.STATS["bad_signature"] == 0
    assert fake.SECRET not in fake_api.output_path.read_text(encoding="utf-8")
    history_dir = fake_api.output_path.parent / "historico"
    assert sorted(f.stem for f in history_dir.glob("*.json")) == ["beleza", "pet"]

    # Chave errada: para com erro e não altera a vitrine publicada.
    before = hashlib.sha256(fake_api.output_path.read_bytes()).hexdigest()
    monkeypatch.setenv("SHOPEE_APP_SECRET", "segredo-errado")
    assert main.main(["--no-telegram", "--categories", "pet"]) == 1
    assert hashlib.sha256(fake_api.output_path.read_bytes()).hexdigest() == before
    status = json.loads(status_path.read_text(encoding="utf-8"))
    assert status["estado"] == "chave_invalida" and status["repo"] == "maria/quartil"
    assert fake.SECRET not in status_path.read_text(encoding="utf-8")

def test_secret_never_written_to_any_file_or_log(fake_api, caplog):
    """Varre tudo o que a busca grava (site, histórico, caches, status) e o log: o Secret nunca aparece."""
    caplog.set_level("DEBUG")
    assert main.main(["--no-telegram", "--categories", "pet"]) == 0
    root = fake_api.output_path.parents[2]
    written = [path for path in root.rglob("*") if path.is_file()]
    assert len(written) > 3
    for path in written:
        assert fake.SECRET.encode() not in path.read_bytes(), path
    assert fake.SECRET not in caplog.text

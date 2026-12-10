"""status.json: o aviso da vitrine diz exatamente o que falta para a busca funcionar."""
import json

import pytest

import run_status
from shopee_api import ShopeeAPIError


def test_write_status_only_rewrites_when_state_changes(tmp_path):
    path = tmp_path / "status.json"
    assert run_status.write_status("sem_chave", path, repo="maria/quartil", now="2026-12-10T12:00:00Z")
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "estado": "sem_chave", "repo": "maria/quartil", "desde": "2026-12-10T12:00:00Z"}

    # Mesma situação: não mexe no arquivo (sem commit a cada execução).
    assert not run_status.write_status("sem_chave", path, repo="maria/quartil", now="2026-12-11T12:00:00Z")
    assert json.loads(path.read_text(encoding="utf-8"))["desde"] == "2026-12-10T12:00:00Z"

    assert run_status.write_status("ok", path, repo="maria/quartil")
    assert json.loads(path.read_text(encoding="utf-8"))["estado"] == "ok"


def test_write_status_rejects_unknown_state(tmp_path):
    with pytest.raises(ValueError):
        run_status.write_status("qualquer", tmp_path / "status.json", repo="")


@pytest.mark.parametrize(("error", "state"), [
    (ShopeeAPIError("no access", 10035), "sem_acesso"),
    (ShopeeAPIError("rate", 10030), "limite"),
    (ShopeeAPIError("Invalid Signature", 10020), "chave_invalida"),
    (ShopeeAPIError("HTTP 502"), "erro"),
])
def test_api_errors_become_states(error, state):
    assert run_status.state_from_api_error(error) == state


def test_record_only_inside_github_actions(tmp_path, monkeypatch):
    output = tmp_path / "produtos.json"
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    run_status.record("ok", output)
    assert not (tmp_path / "status.json").exists()

    monkeypatch.setenv("GITHUB_REPOSITORY", "maria/quartil")
    run_status.record("ok", output)
    assert json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))["repo"] == "maria/quartil"

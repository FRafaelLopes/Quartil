"""Situação da última busca, para o aviso da vitrine dizer exatamente o que falta.

Grava docs/data/status.json com um código de estado, o repositório e desde quando está assim.
Só regrava quando a situação muda, para não gerar um commit a cada execução.
Nunca grava chaves nem mensagens da API. Só usa a biblioteca padrão: o workflow roda este
arquivo mesmo quando as dependências nem foram instaladas.

Uso no workflow: python3 run_status.py sem_chave
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

STATES = ("ok", "sem_chave", "chave_invalida", "sem_acesso", "limite", "sem_produtos", "erro")
DEFAULT_PATH = Path(__file__).resolve().parent / "docs" / "data" / "status.json"


def state_from_api_error(exc: Exception) -> str:
    """Traduz um ShopeeAPIError (ou parecido) num estado que o site sabe explicar."""
    code = getattr(exc, "code", None)
    if code == 10035:
        return "sem_acesso"
    if code == 10030:
        return "limite"
    if getattr(exc, "is_auth_error", False):
        return "chave_invalida"
    return "erro"


def write_status(state: str, path: Path = DEFAULT_PATH, *, repo: str | None = None, now: str | None = None) -> bool:
    """Grava o estado se ele mudou. Devolve True quando o arquivo foi alterado."""
    if state not in STATES:
        raise ValueError(f"Estado desconhecido: {state}")
    repo = os.environ.get("GITHUB_REPOSITORY", "") if repo is None else repo
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    if isinstance(previous, dict) and previous.get("estado") == state and previous.get("repo") == repo:
        return False
    payload = {
        "estado": state,
        "repo": repo,
        "desde": now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def record(state: str, output_path: Path) -> None:
    """Chamado pelo main.py: só registra quando roda no GitHub Actions (com repositório conhecido)."""
    if os.environ.get("GITHUB_REPOSITORY"):
        write_status(state, output_path.parent / "status.json")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STATES:
        sys.exit(f"Uso: python3 run_status.py <{'|'.join(STATES)}>")
    write_status(sys.argv[1])

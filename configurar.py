"""Assistente de configuração do Quartil.

Uso:
    python configurar.py           # passo a passo: chaves -> teste real da API -> (opcional) Telegram e GitHub
    python configurar.py --check   # só testa as chaves que já estão no .env

O Quartil funciona com a Shopee Affiliate Open API, gratuita, liberada na sua
própria conta do Shopee Afiliados. Este assistente grava as chaves no arquivo
.env (que nunca vai para o Git) e confirma que a Shopee aceita as credenciais.
"""
from __future__ import annotations

import argparse
import getpass
import os
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
ENV_EXAMPLE = BASE_DIR / ".env.example"

PANEL_URL = "https://affiliate.shopee.com.br"
DEFAULT_API_URL = "https://open-api.affiliate.shopee.com.br/graphql"
INVISIBLE_CHARS = "﻿​‌‍⁠ "


# ---------------------------------------------------------------------------
# .env
# ---------------------------------------------------------------------------
def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def write_env(path: Path, updates: dict[str, str]) -> None:
    """Atualiza só as chaves informadas, preservando comentários e o resto do arquivo."""
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
    elif ENV_EXAMPLE.exists():
        lines = ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
    else:
        lines = []
    pending = dict(updates)
    for index, line in enumerate(lines):
        if "=" in line and not line.lstrip().startswith("#"):
            key = line.split("=", 1)[0].strip()
            if key in pending:
                lines[index] = f"{key}={pending.pop(key)}"
    lines.extend(f"{key}={value}" for key, value in pending.items())
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def mask(value: str) -> str:
    if not value:
        return "(vazio)"
    return value[:3] + "•" * max(4, len(value) - 6) + value[-3:] if len(value) > 8 else "•" * len(value)


# ---------------------------------------------------------------------------
# Entrada do usuário
# ---------------------------------------------------------------------------
def ask(prompt: str, current: str = "", *, secret: bool = False, pattern: str | None = None,
        required: bool = True, hint: str = "") -> str:
    shown = mask(current) if secret else (current or "(vazio)")
    while True:
        label = f"{prompt} [{shown}]: " if current else f"{prompt}: "
        # getpass esconde a digitação, mas só funciona num terminal de verdade.
        raw = getpass.getpass(label) if secret and sys.stdin.isatty() else input(label)
        # Remove caracteres invisíveis comuns ao copiar de páginas web (BOM, espaço de largura zero).
        value = raw.strip().strip(INVISIBLE_CHARS).strip() or current
        if not value and not required:
            return ""
        if not value:
            print("  ✗ Obrigatório.")
            continue
        if "\n" in value or "\r" in value or " " in value:
            print("  ✗ Não pode conter espaços nem quebras de linha.")
            continue
        if pattern and not re.fullmatch(pattern, value):
            print(f"  ✗ Formato inválido. {hint}".rstrip())
            continue
        return value


def confirm(prompt: str, default: bool = False) -> bool:
    suffix = " [S/n]: " if default else " [s/N]: "
    answer = input(prompt + suffix).strip().lower()
    if not answer:
        return default
    return answer in {"s", "sim", "y", "yes"}


# ---------------------------------------------------------------------------
# Testes reais
# ---------------------------------------------------------------------------
def test_api(app_id: str, secret: str) -> bool:
    from affiliate import format_brl
    from models import to_float
    from shopee_api import ShopeeAffiliateAPI, ShopeeAPIError

    print("\nTestando a API da Shopee (1 consulta)...")
    # Mesmo endereço que o programa principal usa (SHOPEE_API_URL no ambiente ou no .env).
    endpoint = (os.environ.get("SHOPEE_API_URL") or read_env(ENV_PATH).get("SHOPEE_API_URL") or DEFAULT_API_URL).strip()
    client = ShopeeAffiliateAPI(app_id, secret, endpoint, max_retries=2)
    try:
        nodes, _ = client.product_offers(keyword="fone bluetooth", limit=3)
    except ShopeeAPIError as exc:
        print(f"  ✗ A Shopee recusou: {exc}")
        if exc.hint:
            print(f"  → {exc.hint}")
        return False
    except Exception as exc:  # noqa: BLE001 - qualquer falha de rede vira mensagem legível
        print(f"  ✗ Não foi possível falar com a API: {exc}")
        return False
    print(f"  ✓ API funcionando! Exemplo de resultado ({len(nodes)} itens):")
    for node in nodes[:3]:
        price = to_float(node.get("priceMin")) or to_float(node.get("price"))
        print(f"    • {str(node.get('productName', ''))[:60]} — {format_brl(price) if price else 'preço indisponível'}")
    return True


def test_telegram(token: str, chat_id: str) -> bool:
    import requests

    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": "✅ Quartil conectado! As melhores ofertas vão aparecer aqui."},
            timeout=20,
        )
        data = response.json()
    except Exception:  # noqa: BLE001 - não exibe a exceção: a URL contém o token
        print("  ✗ Falha de rede ao falar com o Telegram.")
        return False
    if data.get("ok"):
        print("  ✓ Mensagem de teste enviada.")
        return True
    print(f"  ✗ Telegram recusou: {data.get('description', 'erro desconhecido')}")
    print("  → Confira o token e se o bot é ADMINISTRADOR do canal/grupo.")
    return False


# ---------------------------------------------------------------------------
# GitHub Secrets (opcional, via GitHub CLI gratuito)
# ---------------------------------------------------------------------------
REPO_PATTERN = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}"
GH_CLI_URL = "https://cli.github.com"


def repo_from_git() -> str:
    """Repositório (dono/nome) de onde esta pasta foi clonada; vazio se veio em ZIP ou sem Git."""
    if not shutil.which("git"):
        return ""
    result = subprocess.run(["git", "remote", "get-url", "origin"], capture_output=True, text=True, cwd=BASE_DIR)
    if result.returncode != 0:
        return ""
    match = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", result.stdout.strip())
    return match.group(1) if match and re.fullmatch(REPO_PATTERN, match.group(1)) else ""


def gh_logged_in() -> bool:
    if not shutil.which("gh"):
        return False
    return subprocess.run(["gh", "auth", "status"], capture_output=True, text=True).returncode == 0


def secrets_url(repo: str) -> str:
    return f"https://github.com/{repo}/settings/secrets/actions/new"


def push_github_secrets(values: dict[str, str], repo: str) -> bool:
    ok = True
    for name, value in values.items():
        if not value:
            continue
        # O valor vai pela entrada padrão: nunca aparece na linha de comando nem no histórico do terminal.
        result = subprocess.run(["gh", "secret", "set", name, "--repo", repo], input=value, text=True,
                                capture_output=True, cwd=BASE_DIR)
        ok = ok and result.returncode == 0
        print(f"  {'✓' if result.returncode == 0 else '✗'} {name}"
              + ("" if result.returncode == 0 else f": {result.stderr.strip()[:200]}"))
    return ok


def setup_github(values: dict[str, str], api_ok: bool, saved_repo: str = "") -> None:
    """Guarda as chaves nos Secrets do repositório: sozinho (GitHub CLI) ou mostrando a página certa."""
    repo = repo_from_git()
    if not repo:
        print("\nPara a busca rodar sozinha, as chaves também precisam ficar no seu repositório do GitHub.\n"
              "Esta pasta não veio do Git (por exemplo, foi baixada em ZIP), então diga qual é o repositório.")
        repo = ask("Seu repositório no GitHub (ex.: seu-usuario/quartil; Enter para pular)", saved_repo,
                   pattern=REPO_PATTERN, required=False, hint="Use o formato dono/nome, como aparece no endereço do GitHub.")
        if repo:
            write_env(ENV_PATH, {"GITHUB_REPO": repo})

    if repo and gh_logged_in():
        if confirm(f"\nEnviar estas chaves para os Secrets de {repo} (para rodar sozinho 3x/dia)?", default=api_ok):
            if push_github_secrets(values, repo):
                return

    names = [name for name, value in values.items() if value]
    print("\nCadastre as chaves nos Secrets do GitHub (é feito uma vez só):")
    if repo:
        print(f"  1. Abra: {secrets_url(repo)}")
    else:
        print("  1. No seu repositório: Settings → Secrets and variables → Actions → New repository secret")
    print("  2. Crie um secret para cada nome abaixo. Em Secret, cole o mesmo valor que você colou aqui:")
    for name in names:
        print(f"       • {name}")
    if not shutil.which("gh"):
        print(f"  Dica: com o GitHub CLI (grátis, {GH_CLI_URL}) conectado por 'gh auth login',\n"
              "  este assistente envia as chaves sozinho na próxima vez.")
    elif not gh_logged_in():
        print("  Dica: rode 'gh auth login' uma vez e este assistente envia as chaves sozinho na próxima vez.")
    if repo and confirm("Abrir essa página no navegador agora?", default=True):
        webbrowser.open(secrets_url(repo))


# ---------------------------------------------------------------------------
# Fluxos
# ---------------------------------------------------------------------------
def run_check() -> int:
    env = read_env(ENV_PATH)
    app_id, secret = env.get("SHOPEE_APP_ID", ""), env.get("SHOPEE_APP_SECRET", "")
    if not app_id or not secret:
        print("O .env ainda não tem SHOPEE_APP_ID e SHOPEE_APP_SECRET. Rode: python configurar.py")
        return 1
    return 0 if test_api(app_id, secret) else 1


def run_wizard() -> int:
    print("=" * 66)
    print(" QUARTIL · Configuração")
    print("=" * 66)
    print(
        "\nO Quartil usa a Shopee Affiliate Open API, que é GRATUITA e fica na sua\n"
        f"própria conta do Shopee Afiliados ({PANEL_URL}).\n"
        "Você precisa de: AppID, Secret (aba Open API do painel) e seu ID de afiliado.\n"
        "Ainda não tem? Solicite o acesso à Open API no painel e volte quando for aprovado.\n"
        "As chaves ficam só no arquivo .env deste computador (ele nunca vai para o Git).\n"
    )
    env = read_env(ENV_PATH)

    app_id = ask("AppID", env.get("SHOPEE_APP_ID", ""), pattern=r"[A-Za-z0-9]{4,40}", hint="Copie o AppID exatamente como está no painel.")
    secret = ask("Secret (não aparece ao digitar)", env.get("SHOPEE_APP_SECRET", ""), secret=True,
                 pattern=r"\S{8,256}", hint="Copie o Secret exatamente como está no painel.")
    tag = ask("ID de afiliado (número do seu perfil; Enter para pular)", env.get("SHOPEE_AFFILIATE_TAG", ""),
              pattern=r"[A-Za-z0-9]{3,40}", required=False, hint="Use só letras e números.")

    updates = {"SHOPEE_APP_ID": app_id, "SHOPEE_APP_SECRET": secret,
               "SHOPEE_AFFILIATE_TAG": tag}
    write_env(ENV_PATH, updates)
    print(f"\n✓ Chaves salvas em {ENV_PATH.name}.")

    api_ok = test_api(app_id, secret)

    telegram: dict[str, str] = {}
    if confirm("\nConfigurar o bot do Telegram agora? (opcional, gratuito)"):
        token = ask("Token do bot (@BotFather)", env.get("TELEGRAM_BOT_TOKEN", ""), secret=True,
                    pattern=r"\d{5,15}:[A-Za-z0-9_-]{30,}", hint="Formato: 123456789:AAE...")
        chat = ask("Canal/grupo (@nome_do_canal ou -100...)", env.get("TELEGRAM_CHAT_ID", ""),
                   pattern=r"@[A-Za-z0-9_]{4,}|-?\d{5,20}", hint="Use @nome ou o ID numérico.")
        telegram = {"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_CHAT_ID": chat}
        write_env(ENV_PATH, telegram)
        test_telegram(token, chat)

    setup_github({"SHOPEE_APP_ID": app_id, "SHOPEE_APP_SECRET": secret, "SHOPEE_AFFILIATE_TAG": tag, **telegram},
                 api_ok, env.get("GITHUB_REPO", ""))

    print("\n" + "=" * 66)
    if api_ok:
        print(" Pronto! Próximos passos:")
        print("   python main.py --dry-run   → mostra as 5 melhores ofertas sem publicar nada")
        print("   python main.py             → gera a vitrine em docs/")
    else:
        print(" As chaves foram salvas, mas a API ainda não aceitou.")
        print(" Resolva o aviso acima e teste de novo com: python configurar.py --check")
    print("=" * 66)
    return 0 if api_ok else 1


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(BASE_DIR))
    parser = argparse.ArgumentParser(description="Configura as chaves da Shopee (e opcionalmente Telegram/GitHub).")
    parser.add_argument("--check", action="store_true", help="só testa as chaves que já estão no .env")
    args = parser.parse_args()
    try:
        return run_check() if args.check else run_wizard()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.")
        return 130


if __name__ == "__main__":
    sys.exit(main())

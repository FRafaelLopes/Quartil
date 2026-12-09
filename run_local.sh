#!/usr/bin/env bash
# ======================================================================
#  Quartil: execução local no Linux/macOS (IP residencial)
#  Uso:  ./run_local.sh            -> API oficial (padrão, recomendado)
#        ./run_local.sh scraper    -> modo experimental sem API
#        ./run_local.sh auto       -> API com fallback para o scraper
#  Log:  logs/run_local.log
#  Cron: 23 8,13,20 * * * /caminho/para/quartil/run_local.sh
# ======================================================================
set -euo pipefail

cd "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")"
mkdir -p logs
LOG="logs/run_local.log"
MODE="${1:-api}"
export PYTHONUTF8=1

exec > >(tee -a "$LOG") 2>&1

# Evita duas execuções simultâneas (ex.: cron disparando com a anterior ainda rodando)
exec 9>"logs/.run_local.lock"
if command -v flock >/dev/null 2>&1; then
  if ! flock -n 9; then
    echo "[Quartil] Outra execução em andamento; saindo."
    exit 0
  fi
fi

echo
echo "==================== $(date '+%Y-%m-%d %H:%M:%S') (modo $MODE) ===================="

PYTHON_BIN="$(command -v python3.11 || command -v python3 || true)"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "[erro] Python 3.11+ não encontrado."
  exit 2
fi

if [[ ! -x ".venv/bin/python" ]]; then
  echo "[setup] Criando ambiente virtual..."
  "$PYTHON_BIN" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi

if [[ "$MODE" != "api" ]] && ! .venv/bin/python -c "import playwright" 2>/dev/null; then
  echo "[setup] Instalando o modo experimental scraper..."
  .venv/bin/python -m pip install -r requirements-scraper.txt
  .venv/bin/python -m playwright install chromium
fi

command -v git >/dev/null 2>&1 || { echo "[erro] git não encontrado."; exit 5; }

echo "[git] Sincronizando com o remoto..."
git pull --rebase --autostash || { echo "[erro] git pull falhou. Resolva manualmente."; exit 6; }

echo "[pipeline] Rodando main.py --mode $MODE"
if ! .venv/bin/python main.py --mode "$MODE"; then
  echo "[erro] Pipeline falhou; nada será publicado."
  exit 7
fi

git add docs data
if git diff --cached --quiet; then
  echo "[git] Nada mudou; sem commit."
  exit 0
fi

git commit -m "chore(dados): ofertas atualizadas localmente ($MODE)"
git push || { echo "[erro] git push falhou. Verifique suas credenciais do GitHub."; exit 9; }
echo "[ok] Vitrine publicada."

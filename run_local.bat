@echo off
REM ======================================================================
REM  Quartil: execução local no Windows (IP residencial)
REM  Uso:  run_local.bat            -> modo scraper (padrão deste script)
REM        run_local.bat api        -> modo API
REM        run_local.bat auto       -> API com fallback para o scraper
REM  Log:  logs\run_local.log
REM ======================================================================
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

if not exist logs mkdir logs
set "LOG=logs\run_local.log"
set "PYTHONUTF8=1"
set "MODE=%~1"
if "%MODE%"=="" set "MODE=api"

call :main >> "%LOG%" 2>&1
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" (
  echo [Quartil] Concluido com sucesso. Detalhes em %LOG%
) else (
  echo [Quartil] Falhou com codigo %RC%. Veja %LOG%
)
exit /b %RC%

:main
echo.
echo ==================== %DATE% %TIME% (modo %MODE%) ====================

if not exist ".venv\Scripts\python.exe" (
  echo [setup] Criando ambiente virtual...
  py -3.11 -m venv .venv 2>nul || python -m venv .venv
  if errorlevel 1 (
    echo [erro] Nao foi possivel criar o ambiente virtual. Instale o Python 3.11+.
    exit /b 2
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 exit /b 3
)

if not "%MODE%"=="api" (
  ".venv\Scripts\python.exe" -c "import playwright" 2>nul
  if errorlevel 1 (
    echo [setup] Instalando o modo experimental scraper...
    ".venv\Scripts\python.exe" -m pip install -r requirements-scraper.txt
    if errorlevel 1 exit /b 3
    ".venv\Scripts\python.exe" -m playwright install chromium
    if errorlevel 1 exit /b 4
  )
)

where git >nul 2>nul
if errorlevel 1 (
  echo [erro] Git nao encontrado no PATH.
  exit /b 5
)

echo [git] Sincronizando com o remoto...
git pull --rebase --autostash
if errorlevel 1 (
  echo [erro] git pull falhou. Resolva manualmente e rode de novo.
  exit /b 6
)

echo [pipeline] Rodando main.py --mode %MODE%
".venv\Scripts\python.exe" main.py --mode %MODE%
if errorlevel 1 (
  echo [erro] Pipeline falhou; nada sera publicado.
  exit /b 7
)

git add docs data
git diff --cached --quiet
if not errorlevel 1 (
  echo [git] Nada mudou; sem commit.
  exit /b 0
)

git commit -m "chore(dados): ofertas atualizadas localmente (%MODE%)"
if errorlevel 1 exit /b 8
git push
if errorlevel 1 (
  echo [erro] git push falhou. Verifique suas credenciais do GitHub.
  exit /b 9
)
echo [ok] Vitrine publicada.
exit /b 0

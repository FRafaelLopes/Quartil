@echo off
REM Quartil: assistente de configuracao (Windows). De dois cliques ou rode no terminal.
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"

if not exist ".venv\Scripts\python.exe" (
  echo Preparando o ambiente pela primeira vez...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  if errorlevel 1 (
    echo.
    echo Python nao encontrado. Instale gratis em https://www.python.org/downloads/
    echo Marque a opcao "Add python.exe to PATH" durante a instalacao.
    pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Falha ao instalar as dependencias. Verifique sua internet.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" configurar.py %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%

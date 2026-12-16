@echo off
REM Локальный запуск Festivo на Windows: двойной клик, дальше работает само.
setlocal
cd /d "%~dp0"

if not exist .venv (
  python -m venv .venv || goto :err
)
call .venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt || goto :err

if not exist .env (
  copy .env.example .env >nul
  echo Создал .env. Впиши BOT_TOKEN и OWNER_IDS, потом запусти снова.
  pause
  exit /b 0
)

if not exist miniapp\dist (
  echo Собираю Mini App, один раз...
  pushd miniapp
  call npm ci || goto :err
  call npm run build || goto :err
  popd
)

set PYTHONPATH=%CD%\backend;%CD%
python -m app.run
goto :eof

:err
echo Ошибка запуска. Проверь, что установлены Python 3.11+ и Node.js.
pause

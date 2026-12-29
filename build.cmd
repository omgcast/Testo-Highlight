@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=venv\Scripts\python.exe"
"%PY%" -c "from lupa.lua51 import LuaRuntime" || exit /b 1
"%PY%" -m unittest discover || exit /b 1
"%PY%" -m PyInstaller --clean --noconfirm --onefile --windowed --name "Testo Highlight" --log-level WARN main.py || exit /b 1
"%PY%" package_release.py || exit /b 1

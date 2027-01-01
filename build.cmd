@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=venv\Scripts\python.exe"
"%PY%" -c "from lupa.lua51 import LuaRuntime" || exit /b 1
"%PY%" -m unittest discover || exit /b 1
"%PY%" -m PyInstaller --clean --noconfirm --distpath "dist\3.0.5" --log-level WARN "Testo Highlight.spec" || exit /b 1
"%PY%" package_release.py || exit /b 1

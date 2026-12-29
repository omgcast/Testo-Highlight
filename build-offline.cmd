@echo off
cd /d "%~dp0"
venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --exclude-module keys --exclude-module firestorm --exclude-module highlight --name "Testo Highlight Profiles" --log-level WARN offline.py
if errorlevel 1 exit /b 1
"dist\Testo Highlight Profiles.exe" --smoke || exit /b 1

@echo off
setlocal
set "REPORT=%TEMP%\Testo-Highlight-%RANDOM%-%RANDOM%.json"
echo Testo Highlight offline diagnostics. No game connection; nothing is uploaded.
if not exist "%~dp0Testo Highlight.exe" (
  echo Missing Testo Highlight.exe. Extract the entire release ZIP before running this tool.
  pause
  exit /b 2
)
start "" /wait "%~dp0Testo Highlight.exe" --diagnose "%REPORT%"
set "RC=%ERRORLEVEL%"
if exist "%REPORT%" (
  type "%REPORT%"
  echo.
  echo Report: "%REPORT%"
) else (
  echo No report produced. Windows or the application could not start the diagnostic.
  echo Verify that this is 64-bit Windows and the full release ZIP was extracted.
)
echo Exit code: %RC%
pause
exit /b %RC%

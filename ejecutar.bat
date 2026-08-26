@echo off
setlocal
if exist ".venv\Scripts\pythonw.exe" (
  start "Survey GINF" ".venv\Scripts\pythonw.exe" main.py
) else (
  where pythonw >nul 2>&1
  if %errorlevel%==0 (
    start "Survey GINF" pythonw main.py
  ) else (
    python main.py
  )
)
endlocal

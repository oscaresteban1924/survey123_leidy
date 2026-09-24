$ErrorActionPreference = "Stop"
Write-Host "Survey GINF V7.10.0 - instalacion React" -ForegroundColor Cyan
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw "Python no esta disponible en PATH. Use Python 3.13/3.14 o Conda."
}
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -e ".[web]"
Write-Host "Instalado. Active con: .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
Write-Host "CLI: survey-ginf --help" -ForegroundColor Green
Write-Host "Interfaz React: survey-ginf-gui" -ForegroundColor Green
Write-Host "ArcGIS API for Python: se recomienda instalar arcgis=2.4.3 desde conda -c esri." -ForegroundColor Yellow

"""Empaqueta código y React compilado, wheel y lanzador Windows con SHA-256."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import shutil
import sys
from tempfile import TemporaryDirectory
import zipfile

root = Path(__file__).resolve().parents[1]
version = (root / 'VERSION').read_text().strip()
# Construir desde una copia mínima impide incluir assets residuales de build/lib.
with TemporaryDirectory(prefix='ginf-build-') as temporary:
    source = Path(temporary)
    for name in ('pyproject.toml', 'README.md'):
        shutil.copy2(root / name, source / name)
    shutil.copytree(root / 'survey_ginf', source / 'survey_ginf', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    subprocess.run([sys.executable, '-m', 'build', '--wheel', '--outdir', str(root / 'dist')], cwd=source, check=True)
wheel = root / 'dist' / f'survey_ginf-{version}-py3-none-any.whl'
with zipfile.ZipFile(wheel) as archive:
    actual = {name for name in archive.namelist() if name.startswith('survey_ginf/web_dist/')}
    expected = {path.relative_to(root).as_posix() for path in (root / 'survey_ginf/web_dist').rglob('*') if path.is_file()}
    if actual != expected:
        raise RuntimeError('Los assets del wheel no corresponden exactamente al frontend actual')
digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
info = {'version': version, 'wheel': wheel.name, 'sha256': digest,
        'built_utc': datetime.now(timezone.utc).isoformat(),
        'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
        'working_tree_dirty': bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=root, text=True).strip())}
installer = r'''param([string]$Python = "")
$ErrorActionPreference = "Stop"
if (-not $Python) {
    $Python = & py -3.13 -c "import sys; print(sys.executable)"
    if ($LASTEXITCODE -ne 0 -or -not $Python) { throw 'Instale Python 3.13 de 64 bits para conectar ArcGIS.' }
}
$release = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'release.json') -Raw | ConvertFrom-Json
$wheel = Join-Path $PSScriptRoot $release.wheel
if ((Get-FileHash -LiteralPath $wheel -Algorithm SHA256).Hash.ToLower() -ne $release.sha256) { throw 'El paquete no coincide con su huella.' }
& $Python -c "import sys; assert sys.version_info[:2] == (3,13), 'La conexión ArcGIS requiere Python 3.13'"
if ($LASTEXITCODE -ne 0) { throw 'Python no compatible' }
$installPath = Join-Path $env:LOCALAPPDATA ('SurveyGINF\' + $release.version)
& $Python -m venv $installPath
if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno' }
$runtime = Join-Path $installPath 'Scripts\python.exe'
& $runtime -m pip install --upgrade 'pip>=26.2'
if ($LASTEXITCODE -ne 0) { throw 'Fallo al actualizar el instalador seguro' }
& $runtime -m pip install ($wheel + '[web,arcgis]')
if ($LASTEXITCODE -ne 0) { throw 'Fallo al instalar dependencias' }
Write-Host 'Instalado. Ejecute iniciar.bat. Los datos se guardan en LOCALAPPDATA\SurveyGINF\datos.'
'''
launcher = rf'''@echo off
set "GINF_DATA=%LOCALAPPDATA%\SurveyGINF\datos"
if not exist "%GINF_DATA%" mkdir "%GINF_DATA%"
cd /d "%GINF_DATA%"
"%LOCALAPPDATA%\SurveyGINF\{version}\Scripts\survey-ginf-gui.exe"
if errorlevel 1 pause
'''
readme = rf'''Survey GINF {version}

1. Instale Python 3.13 de 64 bits para Windows.
2. Extraiga este ZIP completo. Abra PowerShell en la carpeta y ejecute .\instalar.ps1
3. Abra iniciar.bat.

Se necesita Internet para instalar dependencias. No requiere Node ni pnpm.
La aplicación se instala por usuario, sin privilegios de administrador.
El wheel tiene SHA-256 en release.json y SHA256SUMS.txt; no es una firma digital.
Los datos se conservan en %LOCALAPPDATA%\SurveyGINF\datos entre versiones.
La instalación no copia ni elimina resultados de instalaciones anteriores del proyecto.
Para consultar esos resultados, mantenga su ubicación original o abra el proyecto anterior.
El conector ArcGIS API for Python se incluye en la instalación. No necesita ArcPy. Se realizaron pruebas sintéticas parciales en portal;
esto no certifica captura móvil, operación sin conexión ni cumplimiento distrital.
'''
archive = root / 'dist' / f'survey-ginf-{version}-windows.zip'
with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
    z.write(wheel, wheel.name)
    z.writestr('release.json', json.dumps(info, indent=2))
    z.writestr('instalar.ps1', installer)
    z.writestr('iniciar.bat', launcher.replace('\n', '\r\n'))
    z.writestr('LEEME.txt', readme)
    for guide in ('GESTION_METADATOS.md', 'GUIA_USUARIO.md', 'SISTEMA_DISENO.md', 'CREACION_ROBUSTA.md', 'MODULOS_Y_CORRESPONDENCIA.md', 'CONSTRUCTOR_CONNECT.md', 'CREADOR_7_22.md', 'CREADOR_7_23.md', 'CREADOR_7_24.md', 'CREADOR_7_25.md', 'CREADOR_7_26.md', 'CREADOR_7_27.md', 'PLANTILLAS_7_28.md', 'IMPORTAR_SURVEY123.md', 'DICCIONARIO_OFICIAL.md'):
        z.write(root / 'docs' / guide, 'documentacion/' + guide)
    z.writestr('SHA256SUMS.txt', f'{digest}  {wheel.name}\n')
checksums = {wheel.name: digest, archive.name: hashlib.sha256(archive.read_bytes()).hexdigest()}
(root / 'dist' / f'SHA256SUMS-{version}.txt').write_text(''.join(f'{v}  {k}\n' for k, v in checksums.items()))
(root / 'dist' / f'BUILD_INFO-{version}.json').write_text(json.dumps(info, indent=2))
print(archive)

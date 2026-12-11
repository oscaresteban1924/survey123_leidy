"""Create a self-contained source backup and ArcGIS Pro toolbox, without credentials."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from survey_ginf.cli import build_parser

def build(destination):
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    version = (ROOT / 'VERSION').read_text().strip()
    for name in ['SurveyGINF.pyt', 'runner.py', 'native_tools.py', 'LEEME.md']:
        shutil.copy2(ROOT / 'arcgis_toolbox' / name, destination / name)
    shutil.copy2(ROOT / 'VERSION', destination / 'VERSION')
    shutil.copytree(ROOT / 'survey_ginf', destination / 'aplicacion/survey_ginf',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copytree(ROOT / 'docs', destination / 'documentacion', ignore=shutil.ignore_patterns('previews'))
    for name in ['pyproject.toml', 'README.md', 'CHANGELOG.md']:
        shutil.copy2(ROOT / name, destination / 'aplicacion' / name)
    # Include editable frontend, tests and build scripts, not only compiled assets.
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode('utf-8').split('\0')
    for name in tracked:
        if not name:
            continue
        if (name.startswith(('web/src/', 'web/e2e/', 'scripts/', 'tests/', 'arcgis_toolbox/', '.github/'))
            or name in {'main.py', 'selftest.py', 'VERSION', '.gitignore', 'web/package.json',
                        'web/pnpm-lock.yaml', 'web/vite.config.js', 'web/playwright.config.js', 'web/index.html'}
            or name.startswith('requirements-')):
            source = ROOT / name
            if source.is_file():
                target = destination / 'aplicacion' / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    release = ROOT / 'dist' / f'survey-ginf-{version}-windows.zip'
    if not release.is_file():
        raise FileNotFoundError('Construya primero scripts/build_release.py')
    with zipfile.ZipFile(release) as archive:
        for name in ['instalar.ps1', 'iniciar.bat', 'release.json', f'survey_ginf-{version}-py3-none-any.whl']:
            (destination / name).write_bytes(archive.read(name))
    parser = build_parser()
    subparsers = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    helps = {a.dest: a.help for a in subparsers._choices_actions}
    tools = []
    for name, command in subparsers.choices.items():
        if name == 'review-apply':
            continue  # Legacy bypass is intentionally not promoted as a normal Pro tool.
        args = []
        for action in command._actions:
            if action.dest in {'help', 'username'}:
                continue
            flag = action.option_strings[-1] if action.option_strings else ''
            boolean = isinstance(action, argparse._StoreTrueAction)
            multi = action.nargs in {'+', '*'} or isinstance(action, argparse._AppendAction)
            default = action.default if isinstance(action.default, (str, int, float, bool)) else None
            datatype = 'GPBoolean' if boolean else 'GPLong' if action.type is int else 'GPDouble' if action.type is float else 'GPString'
            args.append(dict(label=(action.help or action.dest.replace('_', ' ')), flag=flag,
                             type=datatype, required=action.required or not flag, multi=multi,
                             boolean=boolean, append=isinstance(action, argparse._AppendAction),
                             choices=list(action.choices or []), default=default))
        tools.append(dict(command=name, label=helps[name], description=helps[name], args=args))
    (destination / 'herramientas.json').write_text(json.dumps(tools, ensure_ascii=False, indent=2), encoding='utf-8')
    from survey_ginf.survey_builder import SurveyDesign
    (destination / 'DISENO_SCHEMA.json').write_text(json.dumps(SurveyDesign.model_json_schema(), ensure_ascii=False, indent=2), encoding='utf-8')
    files = {p.relative_to(destination).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(destination.rglob('*')) if p.is_file()}
    manifest = dict(version=version, commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                    files_sha256=files, credentials_included=False, user_data_included=False,
                    coverage='Herramientas de geoprocesamiento para crear, adaptar, unificar, metadatos, Online y controles CLI; sin navegador.')
    (destination / 'MANIFIESTO.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    archive = destination.with_suffix('.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as package:
        for path in sorted(destination.rglob('*')):
            if path.is_file():
                package.write(path, destination.name + '/' + path.relative_to(destination).as_posix())
    archive.with_suffix('.sha256.txt').write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + '  ' + archive.name, encoding='utf-8')
    print(json.dumps({'folder': str(destination), 'zip': str(archive), 'cli_tools': len(tools)}, ensure_ascii=False))

if __name__ == '__main__':
    build(sys.argv[1])

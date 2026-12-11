"""Isolated application runtime; ArcGIS Pro's Python environment is not modified."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'aplicacion'))
# Isolated Python (-I) ignores PYTHONIOENCODING. Set the IPC encoding explicitly
# so Windows' legacy console code page cannot corrupt accents in JSON or paths.
for stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(stream, 'reconfigure'):
        stream.reconfigure(encoding='utf-8')

def main():
    mode = sys.argv[1]
    if mode == 'native':
        from survey_ginf.pro_native import execute
        try:
            result = execute(json.load(sys.stdin))
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 2
        except Exception:
            print('No se confirmó la operación. Revise entradas, permisos y resultados parciales.', file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False))
        return 0
    if mode == 'cli':
        from survey_ginf.cli import main as cli
        return cli(sys.argv[2:])
    if mode == 'doctor':
        import importlib
        failures = []
        for name in ['fastapi', 'pandas', 'openpyxl', 'lxml', 'pyproj', 'arcgis', 'survey_ginf.web_api']:
            try:
                importlib.import_module(name)
                print(name + ': disponible')
            except ImportError:
                failures.append(name)
                print(name + ': falta instalar')
        return 1 if failures else 0
    if mode == 'seal':
        from survey_ginf.metadata_management import finish_package
        folder = Path(sys.argv[2])
        digest = finish_package(folder / 'resultados', {'id': folder.name, 'mode': 'xml', 'status': 'completed'})
        print(json.dumps({'zip': str(folder / 'resultado.zip'), 'sha256': digest}))
        return 0
    raise ValueError('Operación desconocida')

if __name__ == '__main__':
    raise SystemExit(main())

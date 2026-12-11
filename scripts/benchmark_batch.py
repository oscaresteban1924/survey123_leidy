"""Medición reproducible con datos sintéticos; no modifica datos de usuarios."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

parser = argparse.ArgumentParser()
parser.add_argument('--rows', type=int, default=1000)
parser.add_argument('--files', type=int, default=2)
parser.add_argument('--workers', type=int, default=1)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--child-root', type=Path)
args = parser.parse_args()
if min(args.rows, args.files, args.workers) < 1:
    parser.error('rows, files y workers deben ser positivos')
if args.child_root:
    import pandas as pd
    from survey_ginf.batch import process_batch
    from survey_ginf.territory import TerritoryResolver
    paths = []
    for index in range(args.files):
        path = args.child_root / f'input{index}.csv'
        pd.DataFrame({'GlobalID': [f'{index}-{i:08d}' for i in range(args.rows)],
                      'Comuna': 'Popular', 'Barrio': 'Santo Domingo', 'longitud': -75.56,
                      'latitud': 6.24, 'CreationDate': '2026-08-25 10:00:00', 'observ': 'Carga sintética'}).to_csv(path, index=False)
        paths.append(path)
    started = time.perf_counter()
    _, manifest, _ = process_batch(paths, args.child_root / 'run', TerritoryResolver(),
                                   require_approved_recipe=False, workers=args.workers)
    result = json.loads(manifest.read_text())
    args.output.write_text(json.dumps({'pipeline_seconds': time.perf_counter() - started,
                                      'processed': result['procesados'], 'blocked': result['bloqueados_error']}))
else:
    import psutil
    with TemporaryDirectory(prefix='ginf-benchmark-') as temporary:
        child_result = Path(temporary) / 'result.json'
        command = [sys.executable, str(Path(__file__).resolve()), '--rows', str(args.rows), '--files', str(args.files),
                   '--workers', str(args.workers), '--child-root', temporary, '--output', str(child_result)]
        started = time.perf_counter()
        process = subprocess.Popen(command)
        monitor = psutil.Process(process.pid)
        peak = 0
        while process.poll() is None:
            try:
                # En Windows el python.exe del venv puede ser un lanzador de otro proceso.
                processes = [monitor, *monitor.children(recursive=True)]
                peak = max(peak, sum(item.memory_info().rss for item in processes))
            except psutil.NoSuchProcess:
                break
            time.sleep(.1)
        if process.wait() != 0:
            raise SystemExit('Falló el benchmark')
        result = json.loads(child_result.read_text())
        result.update(synthetic=True, rows_per_file=args.rows, files=args.files, workers=args.workers,
                      peak_rss_mib=round(peak / 1024**2, 1), wall_seconds=round(time.perf_counter()-started, 2),
                      platform=platform.platform(), python=platform.python_version())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2))
        print(json.dumps(result))

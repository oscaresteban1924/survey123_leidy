"""Isolated ArcGIS Pro process. Only fixed application code is executed."""
from pathlib import Path
import hashlib
import json
import sys
import csv
import re

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from survey_ginf.metadata_engine.sincronizar import run, inventory, resolve


def snapshot(gdb, selection):
    import arcpy
    paths = inventory(arcpy, gdb)
    if selection:
        key, path = resolve(paths, selection)
        paths = {key: path}
    return {key: hashlib.sha256((arcpy.metadata.Metadata(path).xml or '').encode()).hexdigest()
            for key, path in sorted(paths.items())}


def execute(config):
    if config['mode'] in {'inspect', 'xml'}:
        return read_geodatabase(config)
    before = snapshot(config['gdb'], config['selection'])
    if config['mode'] == 'apply':
        expected = json.loads(Path(config['snapshot']).read_text(encoding='utf-8'))
        if before != expected:
            raise ValueError('La geodatabase cambió después de la simulación. Vuelva a simular antes de aplicar.')
    modes = {'export': 'ArcGIS Pro a Excel', 'simulate': 'Simular Excel a ArcGIS Pro',
             'apply': 'Excel a ArcGIS Pro'}
    result = run(modes[config['mode']], config['book'], config['gdb'], config['output'],
                 config['selection'], notify=lambda message: None)
    if config['mode'] == 'simulate':
        if snapshot(config['gdb'], config['selection']) != before:
            raise ValueError('La geodatabase cambió durante la simulación. Repita la revisión.')
        Path(config['snapshot']).write_text(json.dumps(before), encoding='utf-8')
    return result


def read_geodatabase(config):
    """Read existing catalog metadata without synchronizing or modifying the source."""
    import arcpy
    paths = inventory(arcpy, config['gdb'])
    if config['mode'] == 'inspect':
        layers = []
        for name, path in sorted(paths.items()):
            try:
                metadata = arcpy.metadata.Metadata(path)
                layers.append(dict(name=name, title=metadata.title or name,
                                   has_metadata=bool((metadata.xml or '').strip()), error=''))
            except Exception as error:
                layers.append(dict(name=name, title=name, has_metadata=False, error=str(error)))
        return {'layers': layers}
    selected = config.get('layers', [])
    if not selected or len(selected) != len(set(selected)):
        raise ValueError('Seleccione al menos una capa, sin repetirla.')
    if any(name not in paths for name in selected):
        raise ValueError('Una capa seleccionada ya no existe. Vuelva a conectar la geodatabase.')
    directory = Path(config['output'])
    xml_dir = directory / 'XML'
    xml_dir.mkdir()
    manifest = []
    failures = 0
    with (directory / 'resultado.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['Capa', 'Estado', 'Campo o detalle', 'Antes', 'Después'])
        for index, name in enumerate(selected, 1):
            try:
                metadata = arcpy.metadata.Metadata(paths[name])
                if not (metadata.xml or '').strip():
                    writer.writerow([name, 'Sin metadatos', 'No se generó un XML vacío.', '', ''])
                    continue
                stem = re.sub(r'[^\w.-]', '_', name, flags=re.UNICODE)[:100]
                target = xml_dir / f'{index:04d}_{stem}.xml'
                metadata.saveAsXML(str(target), 'EXACT_COPY')
                manifest.append(dict(layer=name, file=target.relative_to(directory).as_posix(),
                                     sha256=hashlib.sha256(target.read_bytes()).hexdigest()))
                writer.writerow([name, 'XML exportado', target.name, '', ''])
            except Exception as error:
                failures += 1
                writer.writerow([name, 'Error', str(error), '', ''])
    (directory / 'INDICE_XML.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    if failures:
        raise ValueError(f'{failures} capa(s) no pudieron exportarse. Revise los resultados parciales.')
    return {'xml_files': manifest}


if __name__ == '__main__':
    config = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    try:
        value = execute(config)
        result = {'ok': True, **(value if isinstance(value, dict) else {'directory': value})}
    except Exception as error:
        result = {'ok': False, 'error': str(error)}
    Path(config['response']).write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')

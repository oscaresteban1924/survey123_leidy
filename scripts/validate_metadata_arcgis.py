"""Run with ArcGIS Pro's Python. Creates only a new, isolated test geodatabase."""
from pathlib import Path
import argparse
import csv
import json
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from survey_ginf.metadata_management import asset
from survey_ginf.metadata_worker import execute
from survey_ginf.metadata_engine.libro import Book
from survey_ginf.metadata_engine.modelo import get, parse, SCALE, TITLE


def main(output):
    import arcpy
    root = Path(output).resolve() / ('ensayo_metadatos_' + uuid.uuid4().hex[:8])
    root.mkdir(parents=True)
    demo = root / 'ejemplo.xlsx'
    demo.write_bytes(asset('example'))
    template = root / 'plantilla.xlsx'
    template.write_bytes(asset('template'))
    name, bundle = next(Book(demo).bundles())
    gdb = str(arcpy.management.CreateFileGDB(str(root), 'Ensayo.gdb')[0])
    layer = str(arcpy.management.CreateFeatureclass(gdb, name, 'POLYGON', spatial_reference=arcpy.SpatialReference(9377))[0])
    for field in bundle[4]: arcpy.management.AddField(layer, field['B'], 'TEXT', field_length=100)
    config = dict(gdb=gdb, selection='', book=str(demo), output=str(root), snapshot=str(root / 'snapshot.json'))
    execute(dict(config, mode='simulate'))
    execute(dict(config, mode='apply'))
    native = parse(arcpy.metadata.Metadata(layer).xml)
    assert get(native, SCALE) == '2000'
    assert get(native, TITLE) == bundle[0]['B']
    exported = Path(execute(dict(config, mode='export', book=str(template)))) / 'Metadatos_exportados.xlsx'
    _, returned = next(Book(exported).bundles())
    assert len(returned[5]) == 5
    final = Path(execute(dict(config, mode='simulate', book=str(exported))))
    with (final / 'resultado.csv').open(encoding='utf-8-sig', newline='') as handle:
        states = {row['Estado'] for row in csv.DictReader(handle)}
    assert 'Sin cambios' in states and 'Diferencia' not in states
    # An intervening change must invalidate the simulation before any write.
    item = arcpy.metadata.Metadata(layer)
    item.title = 'Edición posterior a la simulación'
    item.save()
    try:
        execute(dict(config, mode='apply', book=str(exported)))
    except ValueError as error:
        assert 'cambió después' in str(error)
    else:
        raise AssertionError('No se detectó el cambio posterior en la geodatabase.')
    assert arcpy.metadata.Metadata(layer).title == 'Edición posterior a la simulación'
    (root / 'validacion.json').write_text(json.dumps(dict(version=arcpy.GetInstallInfo()['Version'],
        roundtrip='Sin cambios', domains=5, conflict_blocked=True, institutional_approval=False), indent=2), encoding='utf-8')
    print('Prueba completada:', root)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True)
    main(parser.parse_args().output)

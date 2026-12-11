"""Prepare the existing validation XLSForm for synthetic portal submission only."""
import argparse
import shutil
from pathlib import Path

from openpyxl import load_workbook
from survey_ginf.xlsform_pages import normalize_pages


def prepare(path: Path):
    workbook = load_workbook(path)
    settings = workbook['settings']
    columns = {cell.value: cell.column for cell in settings[1]}
    if settings.cell(2, columns['form_id']).value != 'encuesta_23182fb8cd64':
        raise ValueError('Only the explicitly identified validation fixture is supported')
    backup = path.with_suffix('.before-synthetic.xlsx')
    if not backup.exists():
        shutil.copy2(path, backup)
    survey = workbook['survey']
    fields = {cell.value: cell.column for cell in survey[1]}
    changes = {
        'ubicacion_gps': {'default': '6.25 -75.57 0 5',
                         'label': 'Punto SINTETICO de prueba; no es la ubicacion del dispositivo',
                         'hint': 'Coordenadas fijas exclusivamente para validacion tecnica.',
                         'constraint': '', 'constraint_message': ''},
        'design_introduction': {'label': 'PRUEBA SINTETICA. Datos ficticios; no usar en produccion.'},
        'observ': {'default': 'GINF_E2E_20260928_SYNTHETIC'},
        'ginf_ctrl': {'calculation': "'SYNTHETIC_TEST_ONLY|FIXED_POINT'"},
        'q_text': {'default': 'GINF_E2E_20260928_SYNTHETIC'},
    }
    for row in range(2, survey.max_row + 1):
        name = survey.cell(row, fields['name']).value
        for field, value in changes.get(name, {}).items():
            survey.cell(row, fields[field]).value = value
    settings.cell(2, columns['form_title'], 'Validacion SINTETICA GINF - no produccion')
    normalize_pages(survey)
    settings.cell(2, columns['version'], '2026092804')
    workbook.save(path)
    print(f'Synthetic fixture prepared; original preserved at {backup}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', type=Path)
    prepare(parser.parse_args().workbook)

import json
import zipfile

import pandas as pd
import pytest

from survey_ginf.district_policy import CONTROL, prepare_form_dossier, require_product, require_archive


def product(root):
    form = root / 'form.xlsx'
    pd.DataFrame([{'type': 'text', 'name': 'q_name', 'label': 'Nombre'}]).to_excel(form, sheet_name='survey', index=False)
    return prepare_form_dossier(root, form, 'Prueba', 'test-1')


def test_mandatory_dossier_includes_real_schema_and_never_approves(tmp_path):
    state = product(tmp_path)
    assert state['mandatory'] is True
    assert state['official_delivery_allowed'] is False
    assert require_product(tmp_path)['status'] == 'PENDIENTE_REVISION_DISTRITAL'
    dictionary = pd.read_csv(tmp_path / 'EXPEDIENTE_DISTRITAL/DICCIONARIO_XLSFORM.csv')
    assert dictionary.loc[0, 'name'] == 'q_name'


@pytest.mark.parametrize('change', ['delete', 'modify', 'extra', 'approved'])
def test_dossier_cannot_be_skipped_or_approved_by_editing_status(tmp_path, change):
    product(tmp_path)
    target = tmp_path / 'EXPEDIENTE_DISTRITAL/INFORME_CALIDAD.json'
    if change == 'delete': target.unlink()
    if change == 'modify': target.write_text('{}')
    if change == 'extra': (target.parent / 'not_registered.txt').write_text('untracked')
    if change == 'approved':
        control = json.loads((tmp_path / CONTROL).read_text(encoding='utf-8'))
        control['official_delivery_allowed'] = True
        (tmp_path / CONTROL).write_text(json.dumps(control))
    with pytest.raises(ValueError, match='CONTROL_DISTRITAL'):
        require_product(tmp_path)


def test_old_packages_without_dossier_are_rejected(tmp_path):
    with zipfile.ZipFile(tmp_path / 'old.zip', 'w') as archive:
        archive.writestr('form.xlsx', b'old')
    with zipfile.ZipFile(tmp_path / 'old.zip') as archive, pytest.raises(ValueError, match='CONTROL_DISTRITAL'):
        require_archive(archive)


def test_zip_requires_all_dossier_documents(tmp_path):
    product(tmp_path)
    archive_path = tmp_path / 'complete.zip'
    with zipfile.ZipFile(archive_path, 'w') as archive:
        for p in (tmp_path / 'EXPEDIENTE_DISTRITAL').rglob('*'):
            if p.is_file(): archive.write(p, p.relative_to(tmp_path).as_posix())
    with zipfile.ZipFile(archive_path) as archive:
        assert require_archive(archive)['mandatory'] is True


def test_release_verification_rejects_missing_district_control(tmp_path):
    from test_deep_audit import release_fixture
    from survey_ginf.release import verify_release_candidate
    _, candidate = release_fixture(tmp_path)
    (candidate.directory / CONTROL).unlink()
    result = verify_release_candidate(candidate.directory)
    assert result['ok'] is False
    assert 'CONTROL_DISTRITAL_OBLIGATORIO' in result['failures']


def test_legacy_publication_cannot_bypass_district_gate():
    from survey_ginf.arcgis_service import Survey123Service
    with pytest.raises(RuntimeError, match='CONTROL_DISTRITAL_OBLIGATORIO'):
        Survey123Service().create_standardized_copy('source', None, unsafe_bypass_governance=True)

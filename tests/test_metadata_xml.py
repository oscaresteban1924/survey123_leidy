import json
import sys
from types import SimpleNamespace
from pathlib import Path
import pytest
from survey_ginf import metadata_worker as worker


def test_xml_export_preserves_source_and_records_missing_metadata(tmp_path, monkeypatch):
    xml='<metadata><dataIdInfo><idCitation><resTitle>Ejemplo</resTitle></idCitation></dataIdInfo><custom>Conservar</custom></metadata>'
    class Metadata:
        def __init__(self,path):
            self.xml=xml if path=='existing' else ''
            self.title='Ejemplo'
        def saveAsXML(self,path,mode):
            assert mode=='EXACT_COPY'
            Path(path).write_text(self.xml,encoding='utf-8')
        def save(self):
            pytest.fail('La exportación no debe modificar los metadatos originales')
    monkeypatch.setitem(sys.modules,'arcpy',SimpleNamespace(metadata=SimpleNamespace(Metadata=Metadata)))
    monkeypatch.setattr(worker,'inventory',lambda *args:{'dataset/capa':'existing','vacía':'empty'})
    connected=worker.execute(dict(mode='inspect',gdb='unused'))
    assert len(connected['layers'])==2
    assert connected['layers'][1]['has_metadata'] is False
    result=worker.execute(dict(mode='xml',gdb='unused',layers=['dataset/capa','vacía'],output=str(tmp_path)))
    assert len(result['xml_files'])==1
    entry=result['xml_files'][0]
    assert (tmp_path/entry['file']).read_text(encoding='utf-8')==xml
    assert entry['layer']=='dataset/capa'
    assert 'Sin metadatos' in (tmp_path/'resultado.csv').read_text(encoding='utf-8-sig')
    assert json.loads((tmp_path/'INDICE_XML.json').read_text(encoding='utf-8'))==result['xml_files']


def test_xml_export_rejects_stale_layer_selection(tmp_path,monkeypatch):
    monkeypatch.setitem(sys.modules,'arcpy',SimpleNamespace())
    monkeypatch.setattr(worker,'inventory',lambda *args:{'existing':'path'})
    with pytest.raises(ValueError,match='ya no existe'):
        worker.execute(dict(mode='xml',gdb='unused',layers=['removed'],output=str(tmp_path)))
    assert not list(tmp_path.iterdir())

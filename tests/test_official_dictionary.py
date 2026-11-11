from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
import json
import pytest
from lxml import etree as ET
from openpyxl import load_workbook, Workbook
from survey_ginf.official_dictionary import write_dictionary, from_xlsform, validate_dictionary, source, NS, FILENAME, REPORT


def test_official_parts_headers_and_large_tables_preserved(tmp_path):
    fields = [{"name": f"q_{n}", "type": "Texto/String", "description": "=Texto literal", "nullable": True} for n in range(70)]
    domains = [{"name": "opciones", "code": str(i), "label": f"Opción {i}"} for i in range(40)]
    result = write_dictionary(tmp_path, [{"name": "encuesta", "fields": fields}], domains)
    content = (tmp_path/FILENAME).read_bytes()
    assert result['field_count'] == 70
    assert result['domain_value_count'] == 40
    assert result['official_delivery_allowed'] is False
    assert any(p['cell'] == 'F8' for p in result['pending'])
    assert any(p['cell'] == 'J8' for p in result['pending'])
    with ZipFile(BytesIO(source()[0])) as original, ZipFile(BytesIO(content)) as output:
        assert original.read('xl/worksheets/sheet6.xml') == output.read('xl/worksheets/sheet6.xml')
        original_styles = ET.fromstring(original.read('xl/styles.xml'))
        output_styles = ET.fromstring(output.read('xl/styles.xml'))
        assert ET.tostring(original_styles.find('s:fonts',NS)) == ET.tostring(output_styles.find('s:fonts',NS))
        table = ET.fromstring(output.read('xl/tables/table1.xml'))
        assert table.get('ref') == 'B7:Y77'
        data = ET.fromstring(output.read('xl/worksheets/sheet1.xml'))
        assert 'E8:E77' in [r.text for r in data.xpath('.//xm:sqref', namespaces=NS)]
    with pytest.warns(UserWarning, match='Data Validation extension'):
        book = load_workbook(BytesIO(content))
    assert book['DiccionarioDatos']['S8'].value == '=Texto literal'
    assert book['DiccionarioDatos']['S8'].data_type == 's'
    assert book['DiccionarioDatos']['O77'].value == 'q_69'
    assert book['Dominios']['F47'].value == '39'
    assert book['Instructivo']['C10'].data_type == 'f'
    assert validate_dictionary(content, 70)


@pytest.mark.parametrize('part,old,new', [
    ('xl/worksheets/sheet1.xml', b'E8:E50', b'E8:E49'),
    ('xl/worksheets/sheet1.xml', b'$A$2:$A$6', b'$A$2:$A$3'),
    ('xl/worksheets/sheet6.xml', b'VLOOKUP', b'HLOOKUP'),
])
def test_original_controls_cannot_be_lost(tmp_path, part, old, new):
    write_dictionary(tmp_path, [{'name':'x','fields':[{'name':'campo'}]}])
    buffer = BytesIO()
    with ZipFile(tmp_path/FILENAME) as original, ZipFile(buffer, 'w', ZIP_DEFLATED) as modified:
        for item in original.infolist():
            value = original.read(item.filename)
            modified.writestr(item, value.replace(old, new) if item.filename == part else value)
    with pytest.raises(ValueError):
        validate_dictionary(buffer.getvalue(), 1)


def test_xlsform_domains_repeats_and_nonstored_helpers(tmp_path):
    book = Workbook();sheet = book.active;sheet.title = 'survey'
    sheet.append(['type','name','label','bind::esri:fieldType'])
    sheet.append(['geopoint','location','Ubicación',None])
    sheet.append(['select_one estado','estado','Estado del lugar',None])
    sheet.append(['calculate','tmp','Auxiliar','null'])
    sheet.append(['begin repeat','personas','Personas',None])
    sheet.append(['integer','edad','Edad',None])
    sheet.append(['end repeat',None,None,None])
    sheet=book.create_sheet('choices');sheet.append(['list_name','name','label']);sheet.append(['estado','1','Bueno'])
    path=tmp_path/'form.xlsx';book.save(path)
    result = from_xlsform(path,tmp_path,'Prueba','test')
    assert result['field_count']==2
    assert result['domain_value_count']==1
    with pytest.warns(UserWarning):
        generated=load_workbook(tmp_path/FILENAME)
    sheet=generated['DiccionarioDatos']
    assert sheet['E8'].value=='Punto'
    assert sheet['C9'].value=='test/personas'
    assert sheet['S8'].value=='Estado del lugar'
    assert generated['Dominios']['G8'].value=='Bueno'
    assert json.loads((tmp_path/REPORT).read_text(encoding='utf-8'))['structure_valid']

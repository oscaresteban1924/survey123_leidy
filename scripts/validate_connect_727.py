"""Build synthetic fixtures through the production exporter, without publishing."""
import argparse
import json
from pathlib import Path

from survey_ginf.survey_builder import Question, SurveyDesign, SurveyModule, build_pilot


def fixture():
    return SurveyDesign(
        title='Validacion GINF 7.27', author='Prueba tecnica',
        purpose='DATOS FICTICIOS. Validacion local de controles; no usar en produccion.',
        capture_target='FIELD', accuracy=1000, accuracy_reason='Prueba local del editor',
        manzana_reason='No aplica a esta prueba', instance_name="concat('Prueba ', ${q_codigo})",
        modules=[SurveyModule(id='m_controls',label='Controles nuevos'),
                 SurveyModule(id='m_table',label='Tabla de estado',presentation='table-list'),
                 SurveyModule(id='m_repeat',label='Registros de prueba',kind='repeat',allow_adds=True,allow_updates=True,load_existing=True)],
        questions=[
            Question(id='q_codigo',label='Codigo de cuatro digitos',module='m_controls',input_mask='0000',field_alias='Codigo del activo',required=False),
            Question(id='q_numero',label='Cantidad con calculadora',kind='integer',module='m_controls',appearance='calculator',required=False,default='2'),
            Question(id='q_required',label='Obligatoria cuando cantidad supera 3',module='m_controls',required=False,required_expression='${q_numero} > 3'),
            Question(id='q_readonly',label='Solo lectura cuando cantidad supera 3',module='m_controls',required=False,readonly_expression='${q_numero} > 3'),
            Question(id='q_visible',label='Visible cuando cantidad supera 3; conserva el dato',module='m_controls',required=False,visible_expression='${q_numero} > 3',default='DATO_CONSERVADO'),
            Question(id='q_warning',label='Advertencia de ubicacion de prueba',kind='geopoint',field_type='null',default='6 -75',appearance='press-to-locate',module='m_controls',required=False,warning_expression='1 = 0',warning_message='PRUEBA: revise la ubicacion.'),
            Question(id='q_address',label='Buscar direccion de prueba',module='m_controls',appearance='geocode',required=False),
            Question(id='q_images',label='Varias imagenes con anotaciones',kind='image',module='m_controls',appearance='annotate multiline',required=False),
            Question(id='q_file',label='Documento PDF o DOCX',kind='file',module='m_controls',accepted_files='.pdf,.docx',required=False),
            Question(id='q_audio',label='Audio de hasta 5 segundos',kind='audio',module='m_controls',audio_max_seconds=5,attachment_max_mb=5,required=False),
            Question(id='q_door',label='Puerta',kind='select_one',module='m_table',choices=['Bueno','Malo'],choice_codes=['GOOD','BAD'],choice_list='estado',required=False),
            Question(id='q_window',label='Ventana',kind='select_one',module='m_table',choices=['Bueno','Malo'],choice_codes=['GOOD','BAD'],choice_list='estado',required=False),
            Question(id='q_item',label='Nombre ficticio del registro',module='m_repeat',required=False),
        ])


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path('.git/connect-727'))
    args=parser.parse_args()
    design=fixture()
    result=build_pilot(design,args.output)
    directory=args.output/result['id']
    (directory/'design.json').write_text(design.model_dump_json(indent=2),encoding='utf-8')
    print(json.dumps({'directory':str(directory.resolve()),'questions':len(design.questions),'published':False}))

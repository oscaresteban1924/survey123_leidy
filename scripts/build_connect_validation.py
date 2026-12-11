"""Generate a reproducible local Connect test; does not publish or contact ArcGIS."""
import argparse
import base64
from pathlib import Path

from survey_ginf.connect_controls import APPEARANCES, CHOICE_KINDS, GEOMETRY_KINDS
from survey_ginf.design_extensions import Resource
from survey_ginf.survey_builder import Question, SurveyDesign, SurveyModule, build_pilot


def validation_design(media_directory=None):
    design = SurveyDesign(
        title='Validación integral Connect', purpose='Datos ficticios para validar el exportador',
        author='Prueba técnica', capture_target='FIELD', accuracy=1000,
        accuracy_reason='Prueba local de controles, no captura de producción', manzana_reason='No aplica',
        modules=[SurveyModule(id='m_logic', label='Lógica y recursos', page=True),
                 SurveyModule(id='m_catalog', label='Catálogo completo', page=True)],
        resources=[{'name': 'user_double.js', 'content': base64.b64encode(
            b'function double(value) { return Number(value) * 2; }').decode()}],
        questions=[
            Question(id='q_input', label='Cantidad de prueba (0 a 10)', kind='integer',
                     module='m_logic', default='3', minimum=0, maximum=10),
            Question(id='q_double', label='Cálculo visible: debe mostrar 6', kind='decimal',
                     module='m_logic', calculation='${q_input} * 2', readonly=True),
            Question(id='q_script', label='JavaScript visible: debe mostrar 6', kind='decimal',
                     module='m_logic', readonly=True,
                     calculation="pulldata('@javascript','user_double.js','double',${q_input})"),
            Question(id='q_condition', label='Solo visible con cantidad mayor a 3',
                     module='m_logic', required=False, relevant='${q_input} > 3'),
        ],
    )
    for kind in Question.model_fields['kind'].annotation.__args__:
        extra = {}
        module = 'm_catalog'
        if kind in CHOICE_KINDS:
            extra['choices'] = ['Primera opción', 'Segunda opción', 'Tercera opción']
        if kind == 'calculate':
            extra['calculation'] = '2 + 3'
        if kind == 'range':
            extra.update(minimum=0, maximum=10, range_step=0.5)
        if kind in GEOMETRY_KINDS:
            module = 'm_' + kind
            design.modules.append(SurveyModule(id=module, label=kind, kind='repeat'))
        design.questions.append(Question(id='q_' + kind.lower(), label=kind, kind=kind,
                                         required=False, module=module, **extra))
    design.modules.append(SurveyModule(id='m_appearances', label='Apariencias', page=True))
    for kind, appearances in APPEARANCES.items():
        for appearance in sorted(appearances - {''}):
            if kind in GEOMETRY_KINDS:
                continue  # Separate geometry layers are already in the catalogue.
            extra = {'choices': ['Uno', 'Dos']} if kind in CHOICE_KINDS else {}
            if kind == 'range':
                extra.update(minimum=0, maximum=10)
            design.questions.append(Question(
                id=f'q_view_{len(design.questions)}', label=f'{kind}: {appearance}',
                kind=kind, appearance=appearance, required=False, module='m_appearances', **extra))
    if media_directory:
        for extension in ('png', 'mp3'):
            name = 'user_sample.' + extension
            design.resources.append(Resource(name=name, content=base64.b64encode(
                (media_directory / name).read_bytes()).decode()))
        design.questions.append(Question(id='q_media', label='Recursos de prueba', kind='note',
            module='m_logic', required=False, media_image='user_sample.png',
            media_audio='user_sample.mp3'))
    design.questions.sort(key=lambda q: [m.id for m in design.modules].index(q.module))
    return design


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('.git/connect-validation'))
    parser.add_argument('--media-directory', type=Path)
    args = parser.parse_args()
    design = validation_design(args.media_directory)
    result = build_pilot(design, args.output)
    directory = args.output / result['id']
    (directory / 'design.json').write_text(design.model_dump_json(indent=2), encoding='utf-8')
    print(directory.resolve())

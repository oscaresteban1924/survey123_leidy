"""Traceability distinguishes district requirements from application checks."""
STANDARD_URL = 'https://www.medellin.gov.co/Isolucion/BancoConocimiento4AlcaldiaMedellin/8/84bac758571845d1872bda4ac53f7fd9/DE-GINF-018EstndaresbsicosparamanejodeInformacinGeogrfica_V4.docx'


def annotate(checks, design):
    district = {'ACCURACY', 'MANZANA', 'CATALOG', 'CATALOG_EXCLUSIONS', 'SUPERVISOR',
                'GENERATED_GPS', 'GENERATED_TERRITORY', 'GENERATED_AUTO', 'DELIVERY', 'PILOT',
                'DELIVERY_STRUCTURE', 'DELIVERY_METADATA', 'DELIVERY_QUALITY'}
    for check in checks:
        code = check['code']
        institutional = code in district
        check['traceability'] = {
            'basis': 'Requisito distrital y comprobación de apoyo' if institutional else 'Control propio de la aplicación',
            'document': 'DE-GINF-018, versión 4, 15/11/2025' if institutional else 'Reglas del editor guiado',
            'section': {'DELIVERY': '5, 7 y 15', 'DELIVERY_STRUCTURE': '11.1 y 11.2',
                        'DELIVERY_METADATA': '13.1 y 13.2', 'DELIVERY_QUALITY': '14 y 14.2'}.get(
                            code, '10.4, páginas impresas 22–23' if institutional else 'Diseño y compatibilidad'),
            'source': STANDARD_URL if institutional else None,
            'method': 'Revisión humana pendiente' if check['status'] == 'PENDING' else 'Comprobación automática del diseño; no acredita resultados de campo',
            'responsible': 'Supervisor o interventor' if code in {'SUPERVISOR', 'DELIVERY', 'ACCURACY'} else 'Responsable del diseño y equipo de campo',
            'evidence': check['action'] or 'Regla comprobada en el diseño guardado',
            'applicability': 'No aplica, con justificación' if code == 'MANZANA' and not design.manzana and design.manzana_reason else 'Por revisar' if code == 'MANZANA' and not design.manzana else 'Aplica',
            'justification': design.manzana_reason if code == 'MANZANA' and not design.manzana else '',
        }
    return checks


TEST_CASES = [
    {'id': 'location', 'title': 'Ubicación y permisos', 'instruction': 'Abra el piloto con permisos de ubicación desactivados e intente enviar una respuesta.', 'expected': 'No debe enviarse una posición vacía. Active los permisos y compruebe la captura.'},
    {'id': 'accuracy', 'title': 'Precisión de captura', 'instruction': 'Pruebe una posición fuera del límite de precisión y otra que lo cumpla.', 'expected': 'El envío debe respetar el límite definido para esta versión.'},
    {'id': 'territory', 'title': 'Comuna y barrio', 'instruction': 'Seleccione un barrio y después cambie de comuna. Revise la respuesta exportada.', 'expected': 'Las opciones y códigos deben corresponder a la comuna elegida, sin conservar un barrio incompatible.'},
    {'id': 'coordinates', 'title': 'Coordenadas', 'instruction': 'Compare las coordenadas exportadas con una referencia conocida y documente la diferencia.', 'expected': 'X/Y deben corresponder al sistema de referencia y a la tolerancia aprobada para el proyecto.'},
    {'id': 'metadata', 'title': 'Identificación, fecha y dispositivo', 'instruction': 'Capture una respuesta y revise su identificador, fecha, horas y dispositivo.', 'expected': 'Los campos automáticos deben estar completos y corresponder a la captura.'},
    {'id': 'logic', 'title': 'Preguntas y condiciones', 'instruction': 'Recorra cada opción que activa preguntas, cambie las respuestas y pruebe límites y campos obligatorios.', 'expected': 'Solo deben exigirse las preguntas visibles; las condiciones y rangos deben funcionar.'},
    {'id': 'send', 'title': 'Guardar, reabrir y enviar', 'instruction': 'Guarde un borrador, ciérrelo, reábralo y envíelo. Exporte la respuesta recibida.', 'expected': 'No deben perderse respuestas ni cambiar la identidad del registro.'},
    {'id': 'authorization', 'title': 'Revisión del responsable', 'instruction': 'Solicite revisión de los resultados, pendientes y justificación de precisión. Adjunte la decisión.', 'expected': 'Debe existir una decisión institucional explícita; registrar un archivo no equivale a autorizar.'},
]

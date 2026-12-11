# Validación de cobertura de Survey123 Connect

Fecha: 2026-09-28. Versión revisada: 7.26.0, commit d189301.

Este documento conserva el diagnóstico inicial. Las correcciones posteriores y las limitaciones que continúan abiertas se describen en [la guía de 7.27](CREADOR_7_27.md).

## Dictamen

El constructor representa los 27 tipos básicos de pregunta de su catálogo, además de grupos y repeticiones. No incluye todas las opciones de Survey123 Connect. La existencia de un tipo y la correspondencia del XLSForm no garantizan una experiencia idéntica ni el funcionamiento en todos los clientes.

## Evidencia ejecutada

86 pruebas aprobadas en 43,09 segundos:

```powershell
.venv/Scripts/python.exe -m pytest tests/test_connect_controls.py tests/test_design_modules.py tests/test_builder_limits.py tests/test_design_extensions.py tests/test_design_recovery.py tests/test_survey_builder.py -q
```

Dos advertencias de obsolescencia de dependencias de pruebas (Starlette/httpx y AnyIO). No hubo fallos. La prueba `test_connect_catalog_exports_every_type_and_resources` construye un XLSForm con los tipos del catálogo y comprueba su correspondencia y recursos. Las demás cubren restricciones, módulos, extensiones y recuperación. Esta ejecución no abrió Survey123 Connect ni publicó o envió respuestas reales.

## Cobertura y carencias confirmadas

| Área | Resultado observado | Evidencia local |
| --- | --- | --- |
| Tipos básicos | 27 tipos representados; grupos y repeticiones en un modelo separado | `survey_ginf/survey_builder.py`: Question y SurveyModule |
| Creación sencilla | Ocho formatos comunes; el resto requiere el catálogo y propiedades avanzadas | `web/src/QuestionPalette.jsx`, `web/src/ConnectControls.jsx` |
| Presentaciones | Subconjunto cerrado. Faltan, por ejemplo, dirección con geocode, calculadora, table-list y combinaciones como annotate + multiline | `survey_ginf/connect_controls.py`: APPEARANCES; `survey_builder.py`: assess |
| Reglas | Cálculos, condiciones y restricciones disponibles; required y readonly son booleanos, sin expresiones condicionales propias | `survey_ginf/survey_builder.py`: Question |
| Propiedades por pregunta | No hay controles propios para máscara de entrada, extensiones de archivo aceptadas, advertencias ni visibilidad que conserve valores ocultos | Question no admite body::esri:inputMask, body::accept, bind::esri:warning o body::esri:visible; propiedades extra rechazadas |
| Parámetros | El exportador de preguntas propias genera parámetros de rango; no ofrece configuración general de parámetros de captura o edición de repeticiones | `survey_ginf/survey_builder.py`: generación de parameters y SurveyModule |
| Opciones de respuesta | Códigos generados o1, o2…; sin códigos institucionales configurables ni listas compartidas en el modelo de creación | `survey_ginf/survey_builder.py`: escritura de choices y CSV |
| Configuración de encuesta | Título, identificador generado, versión inicial, idioma y páginas; no se exponen instance_name ni submission_url en SurveyDesign | SurveyDesign y generación de settings |
| Vista previa | Orientativa. No ejecuta expresiones XLSForm ni comprueba adjuntos, mapas o envío real | `web/src/SurveyPreview.jsx` |

Las carencias se refieren al módulo **Crear encuesta**. No significan que otros procesos del repositorio sean incapaces de conservar columnas existentes. Tampoco se debe confundir una columna generada automáticamente para campos institucionales con una opción configurable para cada pregunta.

## Prioridad para completar el módulo

1. Mostrar la cobertura y las limitaciones junto a cada formato, según el cliente de destino. Evitar presentar la vista previa como validación del motor real.
2. Ampliar mediante controles comprensibles las presentaciones, máscaras, archivos admitidos y reglas condicionales. Mantener una correspondencia explícita entre cada control y su columna XLSForm.
3. Permitir códigos estables de respuesta y listas reutilizables antes de conectar diseños a esquemas institucionales existentes.
4. Completar parámetros de adjuntos, repeticiones y configuración de encuesta con validación específica.
5. Validar en Connect y en cada cliente elegido: conversión, visualización, publicación restringida, captura, envío y datos almacenados. Incluir cálculos, repeticiones, geometrías, adjuntos y funcionamiento sin conexión cuando corresponda.

No se asigna un porcentaje global: contar tipos no mide cobertura de combinaciones, parámetros ni comportamiento real. Esta revisión identifica carencias confirmadas; no constituye una enumeración exhaustiva de todas las funciones de Esri.

## Fuentes oficiales consultadas

- [Tipos de pregunta](https://doc.arcgis.com/en/survey123/create/main/question-types-overview.htm)
- [Columnas XLSForm](https://doc.arcgis.com/en/survey123/create/main/xlsformessentials.htm)
- [Presentaciones y compatibilidad por cliente](https://doc.arcgis.com/en/survey123/create/main/xlsformsappearance.htm)
- [Parámetros](https://doc.arcgis.com/en/survey123/create/main/xlsformparameters.htm)
- [Configuración de encuesta](https://doc.arcgis.com/en/survey123/create/main/xlsformsettings.htm)

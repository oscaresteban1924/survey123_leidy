# Auditoría de errores — Survey GINF 7.4.0

Fecha: 24 de septiembre de 2026. Revisión del árbol local con cambios sin confirmar. No se modificó el código de la aplicación ni se publicó en GitHub/ArcGIS. Las reproducciones utilizan directorios temporales y no alteran encuestas del usuario.

## Hallazgos reproducidos

### P1 — El GPS añadido omite el control de precisión solicitado

Ubicación: `survey_ginf/xlsform.py:447`; verificador: `survey_ginf/prospective.py:30`.

Cuando el formulario original no tiene geopoint, la rama que lo agrega fija required/readonly/default, pero no aplica la precisión ni la restricción de envío. Esas instrucciones están únicamente en la rama de geopoint preexistente. El verificador prospectivo comprueba los argumentos accuracy/accuracy_block, no que la restricción exista en el XLSForm final.

Reproducción: original con comuna y barrio obligatorios, sin GPS; preparar con límite 5 m, bloqueo de precisión y strict_prospective=True. Resultado: constraint=null, body::accuracyThreshold=null, blockers=[], candidato READY.

Impacto: el flujo de adaptación puede habilitar revisión/publicación de una copia sin la protección GPS solicitada. No afecta este caso específico al creador nuevo porque su plantilla ya incluye un geopoint antes del parche.

Corrección propuesta: aplicar la configuración GPS después de resolver o crear el geopoint y comprobar las propiedades efectivas del formulario final, no solo las opciones recibidas.

### P1 — El límite GPS reemplaza la restricción original del formulario

Ubicación: `survey_ginf/xlsform.py:440`.

La asignación de constraint sustituye una condición existente cuando se activa gps_accuracy_block. No se conserva, combina ni informa su eliminación.

Reproducción: un GPS con constraint `pulldata('@geopoint',.,'x') < -75.5`. Al adaptar con precisión máxima 5 m, queda exclusivamente `pulldata('@geopoint',.,'horizontalAccuracy') <= 5.0`; blockers=[] y candidato READY.

Impacto: pueden desaparecer restricciones geográficas o reglas de negocio que el formulario original necesitaba cumplir.

Corrección propuesta: preservar y combinar las condiciones compatibles con paréntesis; bloquear con explicación aquellas cuya combinación no se pueda demostrar segura.

### P2 — Los límites numéricos del creador cambian al exportar

Ubicación: `survey_ginf/survey_builder.py:182–184`.

El formato `:g` utiliza seis cifras significativas por defecto. El diseñador valida los números originales, pero los transforma con pérdida de precisión al construir las expresiones del XLSForm.

Reproducción: mínimo 1.234567 y máximo 1.234568. La restricción generada es `. >= 1.23457 and . <= 1.23457`. Se produce un paquete sin bloqueo, aunque el intervalo exportado ya no coincide con el solicitado.

Impacto: rechazo de respuestas válidas o admisión de valores fuera del intervalo definido; también afecta enteros grandes.

Corrección propuesta: serialización numérica sin pérdida y validación del intervalo compilado, con regresiones para decimales próximos e enteros de más de seis cifras.

### P2 — Un recibo corrupto bloquea la recuperación y el guardado del diseño

Ubicación: `survey_ginf/web_api.py:516–524`.

get_design decodifica todos los recibos candidatos sin manejo individual de errores. save_design llama a get_design para obtener la revisión, por lo que el error de un paquete se propaga también al guardado. Los recibos se escriben directamente y pueden quedar incompletos tras una interrupción.

Reproducción: guardar un diseño válido, generar piloto y truncar solo su receipt.json a `{`. GET /designer devuelve 500 y PUT /designer?revision=1 también devuelve 500; el borrador principal sigue intacto.

Impacto: el usuario no puede abrir ni guardar su trabajo desde el creador aunque el diseño no esté dañado.

Corrección propuesta: aislar y advertir recibos dañados, validar su esquema, desacoplar la revisión del borrador de la enumeración de paquetes y escribir los recibos atómicamente.

## Evidencia y alcance

- Script: `audit/reproduce_20260924.py`. Ejecutar desde la raíz: `.venv\Scripts\python.exe -m audit.reproduce_20260924`.
- Salida observada: `audit/reproduce_20260924.json`.
- Suite existente: **139 passed, 5 skipped**, 66.27 s; registro `audit/audit-2026-09-24-tests.txt`.
- Navegador: **6 passed**; registro `audit/audit-2026-09-24-browser.txt`.
- Las pruebas existentes pasan porque no cubren estas combinaciones. Su resultado no invalida los cuatro hallazgos.
- No se ejecutó captura real en Survey123 Connect ni publicación real. Las pruebas del portal son simuladas; los fallos anteriores se verificaron en los XLSForm generados y en la API local real.

Prioridad: corregir primero ambos defectos del control GPS y después precisión numérica y recuperación. Estos hallazgos siguen pendientes; esta intervención fue una auditoría.

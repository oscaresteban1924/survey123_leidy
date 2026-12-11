# Correcciones de la auditoría profunda

Fecha: 2026-09-21. Rama local: `fix/audit-integrity`.

Los nueve hallazgos del informe AUDITORIA_PROFUNDA_2026-09-21.md quedaron corregidos en el código fuente. Se conservan las correcciones de la primera auditoría.

| Hallazgo | Cambio aplicado |
| --- | --- |
| Publicación con contenido distinto del aprobado | Se copia el candidato a un temporal privado, se verifica esa copia y su aprobación, y el publicador consume exclusivamente esa copia. Incluye XLSForm, media, scripts e info. El recibo conserva la ubicación original y el hash del manifiesto de la copia verificada. |
| Sobrescritura de revisiones anteriores | Cada cola tiene un directorio REVISION con identidad SHA-256. Los resultados incorporan identidad de la base y el recibo registra sus hashes. Reaplicar una cola ya confirmada produce un error explícito y conserva las salidas y recibos anteriores. |
| Resultados parciales de una revisión fallida | Todos los resultados y sus recibos CSV/JSON se generan temporalmente. Un único cambio de nombre del directorio confirma el conjunto terminado. Los errores de validación o escritura previos a esa confirmación limpian el temporal sin dejar salidas definitivas. Cada base se lee de una captura de bytes cuyo hash se verifica. |
| Entregas con residuos de otros lotes | La entrega se reconstruye en una carpeta temporal solo con tablas, fuentes, capas y evidencias del manifiesto actual. Se reemplaza el directorio terminado y se restaura el anterior si falla el reemplazo. Si también falla la restauración, el respaldo permanece fuera del temporal para recuperación. |
| Reglas ERROR omitidas | El evaluador valida campo principal, when_field y other_field. Una referencia inexistente genera un hallazgo de esquema con su severidad; las ERROR bloquean el procesamiento y la revisión. |
| Nombres reservados fuera de la raíz | La excepción del verificador compara rutas relativas completas. media/RELEASE_APPROVAL.json y cualquier equivalente anidado dejan de estar exceptuados. |
| Textos NA/N/A perdidos | La lectura define únicamente la cadena vacía como marcador de ausencia y conserva los demás textos. Se aplica también en caché, colas y revisión. |
| Horas nativas de Excel perdidas | El conversor de horas reconoce datetime.time y mantiene HH:MM:SS. |
| Receta web con hoja ajena | Las nuevas recetas compartidas usan AUTO para resolver la hoja de cada libro, manteniendo la agrupación por estructura y firma semántica. |

## Verificación

**Resultado final: 96 pruebas aprobadas, 5 omitidas y 2 advertencias de deprecación, en 55,38 segundos.** Las omisiones corresponden a la GUI opcional. La autoprueba devuelve SELFTEST_V7_2_OK; Ruff en las categorías indicadas y git diff --check finalizan sin errores.

Los casos originales se incorporaron a [tests/test_deep_audit.py](../tests/test_deep_audit.py). El archivo de auditoría mantiene una entrada compatible para repetir los casos históricos.

Se añadieron pruebas de fallo en la segunda escritura, conservación de la entrega anterior si no se puede reconstruir, rechazo de reaplicaciones, referencias inválidas de reglas dentro del procesamiento y publicación de media/scripts/info desde la instantánea. Se ampliaron las pruebas de identificadores a 00123, NA y N/A a través de lectura, caché, cola y revisión.

Comandos de validación:

```powershell
.venv\Scripts\python.exe -m pytest tests -q --tb=short
.venv\Scripts\python.exe selftest.py
.venv\Scripts\python.exe -m ruff check survey_ginf tests/test_deep_audit.py --select F821,F822,F823,E9
git diff --check
```

Resultados completos en deep-fix-full-tests.txt; comprobación inicial enfocada en deep-fix-targeted.txt; autoprueba en deep-fix-selftest.txt. Los logs deep-audit-tests.txt y deep-baseline-tests.txt se conservan como evidencia del estado anterior.

## Uso y compatibilidad

- Ejecutar desde el código fuente con `.venv\Scripts\python.exe main.py`. El wheel histórico de dist no se ha reconstruido y no contiene estas correcciones.
- La firma de caché pasa a integrity-v3 para regenerar resultados que pudieran contener pérdidas de texto u horas. Los archivos ya entregados no cambian por actualizar el código: deben reprocesarse.
- Para recetas web guardadas antes de esta corrección con una hoja explícita del primer libro, volver a aprobar y guardar el mapeo; las nuevas recetas usan AUTO.
- Las rutas de resultados revisados ahora están dentro de REVISION, junto a sus recibos. Consumidores externos deben usar las rutas devueltas por la API/recibo. El código no asume que una segunda revisión acumule decisiones: la base sigue siendo la indicada y verificada en su cola.
- La confirmación de archivos y recibos es conjunta; la bitácora SQLite se actualiza después. Ante un fallo de bitácora tras confirmar, los resultados y el recibo con hashes quedan disponibles para recuperación. No se presenta esto como una transacción distribuida entre SQLite y el sistema de archivos.
- No se publicaron formularios ni se enviaron cambios a GitHub. Las pruebas ArcGIS utilizan simuladores; no certifican el comportamiento de un portal real ni la recuperación ante un corte eléctrico.

# Auditoría de survey123_leidy — 21 de septiembre de 2026

Este documento conserva el diagnóstico inicial. Las correcciones posteriores se describen en `CORRECCIONES_2026-09-21.md`; las pruebas de auditoría se incorporaron a `tests/test_audit_regressions.py`.

Se identificaron **7 defectos funcionales**, reproducidos mediante **8 pruebas nuevas**. La suite existente detectó además **2 fallos de limpieza de recursos en Windows**. No se modificó el código de la aplicación ni se publicaron cambios en GitHub o ArcGIS.

## Versión y sincronización

- Repositorio: https://github.com/oscaresteban1924/survey123_leidy
- Rama: `main`; versión: `7.2.3`.
- Commit auditado: `054f3188548ab4384d67fcd62941ccf21da0e8cf`.
- Carpeta local: `D:/X_PYTHON/A_CODIGOS_ALCALDIA/A_14_SEPTIEMBRE/A_SURVEY_LEIDY`.
- El conector de GitHub permite leer el repositorio privado. Git HTTPS local sigue sin credenciales para `oscaresteban1924`.
- Se recuperaron los 112 archivos desde el conector fijando el commit, se verificó el SHA-1 de cada blob y de todos los árboles, y se reconstruyó el objeto del commit comprobando su SHA-1 exacto. Se configuraron `main`, `origin/main` y `origin`.
- Es un checkout Git superficial del último commit: el historial anterior no está descargado. `git fsck --full` pasó y los archivos originales no tienen diferencias. Para futuros `git fetch/pull/push` por terminal aún hace falta autenticar Git local; el acceso por el conector ya funciona.

## Resultados ejecutados

| Comprobación | Resultado |
|---|---|
| `python -m pytest tests -q --tb=short` | 54 pasan, 2 fallan, 5 omitidas |
| `python -m pytest audit/test_audit_regressions.py -v --tb=short` | 8 fallan por los defectos descritos abajo |
| `python selftest.py` | `SELFTEST_V7_2_OK` |
| Ruff: `F821,F822,F823,E9` sobre aplicación y tests | Sin errores en esas categorías |
| `pnpm install --frozen-lockfile` | Correcto |
| `pnpm exec vite build --outDir ../audit/web-build` | Compilación correcta, sin sobrescribir el frontend distribuido |
| Git: integridad de objetos y contenido | Correcta |

Entorno aislado `.venv`: Python 3.14.6, pandas 3.0.6, NumPy 2.5.3, FastAPI 0.141.1. Dependencias completas en `environment.txt`. Las versiones cumplen los rangos declarados por el proyecto. Las pruebas nuevas usan exclusivamente datos sintéticos y directorios temporales.

Las ocho pruebas nuevas expresan el comportamiento correcto esperado; sus fallos son reproducciones intencionales de errores del producto, no correcciones ya implementadas. Logs: `existing-tests.txt`, `regressions.txt`, `selftest.txt`, `frontend-install.txt` y `frontend-build.txt`.

## Hallazgos ordenados por prioridad

### 1. P1 — Se aplican modificaciones realizadas después de aprobar una revisión

**Ubicación:** `survey_ginf/review_control.py:111-116`.

`approve_review_packet` comprueba el hash del snapshot, pero `apply_review_packet` solo verifica la aprobación contra el manifiesto. Después abre el XLSX actual sin contrastar `queue_snapshot_sha256` ni `diff_sha256`.

**Reproducción:** preparar y aprobar una corrección de `observ`; editar después `COLA_REVISION_SNAPSHOT.xlsx`, cambiando el texto a `CAMBIO NO APROBADO`; aplicar con la aprobación original. El XLSX revisado contiene el texto nuevo y la operación emite recibo. No fue necesario cambiar el manifiesto ni la aprobación.

**Impacto:** alguien con acceso de escritura al paquete puede introducir decisiones diferentes a las aprobadas; también pasan cambios accidentales posteriores. Se rompe la garantía de aprobar y aplicar los mismos bytes.

**Corrección recomendada:** verificar el formato, estado y hashes del snapshot y diff inmediatamente antes de aplicar. Procesar una copia inmutable de los bytes verificados y rechazar discrepancias antes de escribir salidas.

**Prueba:** `test_reject_snapshot_modified_after_approval`.

### 2. P1 — Dos fuentes con el mismo nombre sobrescriben sus resultados

**Ubicación:** `survey_ginf/batch.py:161-166`, `process_batch` y su llamada a `export_point_shapefile`.

Las rutas de salida dependen únicamente de `source.stem`. El motor y la CLI admiten rutas de distintas carpetas, por lo que `a/survey.xlsx` y `b/survey.xlsx` comparten XLSX, auditoría, resumen, linaje y capa espacial. La interfaz web añade identificadores al cargar archivos, pero esa protección no existe en el motor compartido.

**Reproducción:** procesar secuencialmente dos archivos llamados `survey.xlsx`, con IDs `g1` y `g2`, en un mismo lote. Ambos se declaran `PROCESADO`; las dos entradas del índice apuntan a `TABLAS_XLSX/survey_GINF.xlsx` y a la misma capa. Queda una única tabla para dos fuentes.

**Impacto:** pérdida de resultados normalizados y asociación incorrecta entre fuente, tabla y capa. Los originales binarios se conservan, pero la entrega normalizada resulta incorrecta.

**Corrección recomendada:** asignar nombres únicos desde el motor, con identidad de fuente y control de colisiones antes de escribir. Verificar además el hash de cada tabla respecto del manifiesto al preparar la entrega.

**Prueba:** `test_batch_keeps_distinct_sources_with_same_basename`.

### 3. P1 — La caché confía en auditorías modificadas

**Ubicación:** `survey_ginf/batch.py:108-119`.

Se verifica el hash del XLSX y la fuente preservada, pero solo se comprueba que existan el CSV de auditoría y el JSON de resumen. El contenido de esos archivos se consume sin comprobar su integridad.

**Reproducción:** procesar una fila que requiere revisión; cambiar solo su CSV de auditoría a `CONFORME_VERIFICABLE`; repetir con el mismo ledger. El resultado informa `cache_hit=True` y devuelve la clasificación alterada.

**Impacto:** una modificación de la evidencia lateral puede cambiar las decisiones que alimentan la cola de revisión y la exportación espacial, sin alterar el XLSX cuyo hash se valida.

**Corrección recomendada:** registrar y verificar hashes de auditoría, resumen y linaje junto con el XLSX, o reconstruir los datos laterales desde evidencia validada. Invalidar el conjunto si falta o cambia cualquiera de sus componentes.

**Prueba:** `test_cache_rejects_modified_audit`.

### 4. P1 — Aplicar una revisión elimina los hallazgos de reglas personalizadas

**Ubicación:** `survey_ginf/review.py:244-260`; integración web en `survey_ginf/web_api.py:972-975`.

La revisión vuelve a ejecutar `evaluate_quality`, pero no reaplica el `RulePack` que produjo la clasificación original. La llamada web tampoco transmite la política seleccionada para el lote.

**Reproducción confirmada:** una regla `ERROR` exige `observ=VALIDADO`. El registro incumple esa regla y entra a revisión. Tras `APROBAR_SIN_CAMBIO`, con justificación y aprobador distinto, el resultado pasa de `REQUIERE_REVISION` a `ESTANDARIZADO_BRECHA_HIST` y desaparece el hallazgo personalizado, aunque el valor sigue incumpliendo la regla.

**Impacto:** el artefacto revisado aparenta resolver un error que solo se aceptó como excepción. Contradice la instrucción de no ocultar el hallazgo técnico al aprobar sin cambios.

**Corrección recomendada:** vincular al paquete la política, reglas y parámetros originales; verificarlos y reaplicarlos durante la revisión. Registrar la aceptación humana por separado del cumplimiento técnico. La pérdida de reglas está reproducida; la omisión de la política web se identificó por inspección de la llamada.

**Prueba:** `test_review_keeps_custom_error_rule`.

### 5. P2 — La lectura convierte identificadores textuales y pierde ceros iniciales

**Ubicación:** `survey_ginf/io_utils.py:95`, `118` y `124`.

`read_excel` y `read_csv` infieren los tipos automáticamente. Un identificador textual `00123` se convierte en el entero `123` antes de normalizar. El harmonizador convierte después ese entero a texto, sin poder recuperar los ceros.

**Reproducción:** guardar un campo identificador con el texto `00123` y leerlo mediante `read_table`. Tanto XLSX como CSV devuelven `np.int64(123)`.

**Impacto:** se altera la identidad utilizada para cruces y revisiones y pueden confluir códigos distintos. La copia binaria permanece intacta; el problema afecta a los datos interpretados y derivados.

**Corrección recomendada:** preservar texto en identificadores y códigos y convertir explícitamente solo los campos numéricos correspondientes. Cubrir también nulos y tipos de celda Excel.

**Pruebas:** `test_text_ids_are_preserved_on_input[xlsx]` y `[csv]`.

### 6. P2 — Se aceptan decisiones sin justificación

**Ubicación:** `survey_ginf/review_control.py:52-53`; la misma expresión aparece en `survey_ginf/review.py:212`.

Una celda vacía se lee como `NaN`. La expresión `str(valor or "").strip()` produce `"nan"`, que no está vacío, y evita el bloqueo.

**Reproducción:** proponer una corrección con `justificacion_revision` vacía. El paquete queda `READY_FOR_APPROVAL`, con `blockers=[]`.

**Impacto:** el control documental permite aprobar decisiones sin la justificación obligatoria.

**Corrección recomendada:** comprobar nulos con `_blank`/`pd.isna` antes de convertir a texto, tanto al preparar como al aplicar, y validar también identificadores y actores.

**Prueba:** `test_blank_justification_blocks_review_packet`.

### 7. P2 — El puerto alternativo deja inoperantes las acciones web

**Ubicación:** `survey_ginf/web_app.py:15-22` y `survey_ginf/web_api.py:383-388`.

Si 8765 está ocupado, el lanzador selecciona otro puerto. El middleware solo admite orígenes con puertos 8765 o 5173 y rechaza el origen real seleccionado por el propio lanzador.

**Reproducción:** cliente en `http://127.0.0.1:54321`, con `Origin` idéntico; `POST /api/sessions` responde 403 `Origen no autorizado.`.

**Impacto:** una segunda instancia o un equipo con 8765 ocupado puede mostrar la página, pero las acciones del navegador fallan.

**Corrección recomendada:** configurar el origen permitido con el puerto efectivo del servidor, manteniendo la restricción a loopback y la validación de origen.

**Prueba:** `test_fallback_port_allows_same_origin_posts`.

## Fallos adicionales de las pruebas existentes en Windows

Los dos errores observados son `PermissionError [WinError 32]` al limpiar temporales, después de ejecutar las comprobaciones funcionales:

- `tests/test_delivery_integrity.py:142`: `with sqlite3.connect(...)` finaliza la transacción pero no cierra la conexión. Cerrar explícitamente o utilizar `contextlib.closing` antes de abandonar `TemporaryDirectory`.
- `tests/test_web_api.py:111`: el `shapefile.Reader` queda abierto al salir de `TemporaryDirectory`. Usar su context manager o cerrar en `finally`.

Estas incidencias afectan a la portabilidad de la suite y no se presentan aquí como fallos del resultado funcional que verifican. El ledger de producción sí cierra sus conexiones en `finally`.

## Límites y siguiente paso

Se auditó código y se ejecutaron pruebas locales del núcleo, API, revisión, integridad de entrega y compilación React. No se ejecutaron operaciones reales contra ArcGIS ni se verificó publicación de encuestas en un portal. Las 5 pruebas GUI heredadas se omitieron porque PySide6 no está instalado; la interfaz React sí compiló. No se realizó una revisión visual completa del navegador ni un análisis exhaustivo de vulnerabilidades de dependencias.

Priorizar las correcciones P1, mantener estas reproducciones como regresiones y después atender P2 y limpieza de recursos. La aplicación original permanece sin cambios para que cada corrección pueda revisarse contra este commit.

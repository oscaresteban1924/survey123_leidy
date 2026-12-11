# Auditoría profunda — Survey GINF

Fecha: 2026-09-21. Repositorio: oscaresteban1924/survey123_leidy.

**Actualización posterior:** los nueve hallazgos de este diagnóstico fueron corregidos en el código local. Véase [CORRECCIONES_PROFUNDAS_2026-09-21.md](CORRECCIONES_PROFUNDAS_2026-09-21.md). Los resultados que siguen documentan el estado anterior a esas correcciones.

**Resultado: nueve defectos confirmados mediante trece casos ejecutables: once fallan y dos controles pasan.** Los once fallos corresponden a nueve causas: reglas e importación tienen dos variantes cada una. No son fallos de instalación ni hipótesis basadas únicamente en lectura de código.

Se auditó el árbol local de `fix/audit-integrity`, basado en `054f3188548ab4384d67fcd62941ccf21da0e8cf`, **incluyendo las correcciones locales aún sin commit de la primera auditoría**. Este informe no describe solamente el commit remoto ni el wheel histórico de `dist`. Esta ronda añade pruebas y documentación; no corrige estos nuevos hallazgos.

P1 significa prioridad alta por pérdida de resultados, alteración de entregas o incumplimiento de controles de aprobación/calidad. P2 significa prioridad media por errores operativos o integridad condicionada. No se asignaron severidades de vulnerabilidad remota: los ensayos de publicación simulan edición local y un SDK, sin acceso real al portal.

## Hallazgos prioritarios

### 1. [P1] La publicación puede consumir bytes distintos de los aprobados

Ubicación: `survey_ginf/release.py:271`, `:305`, `:311`.

El candidato se verifica y se comprueba su aprobación; después se consulta el portal y se crea el formulario. Finalmente se entrega al SDK la ruta del XLSForm original. Entre la verificación y esa lectura, los archivos siguen siendo modificables.

**Reproducción:** preparar y aprobar un candidato válido. En el simulador de `content.search`, modificar una etiqueta de `form/standardized.xlsx` con openpyxl, conservando un XLSX válido. El simulador de `publish` recibió un SHA-256 distinto del aprobado y la función terminó con recibo de éxito. No hubo publicación real.

Consecuencia: la aprobación no garantiza el contenido enviado. La misma ventana afecta a las carpetas media/scripts y a info.json, aunque la prueba concreta modifica solamente el XLSForm.

Corrección propuesta: construir una instantánea privada de todos los bytes, verificar su integridad y aprobación, y publicar desde ella. Verificar de nuevo la ruta original solamente reduce la ventana; no elimina la lectura posterior de contenido mutable.

Caso: `test_publish_uses_only_verified_bytes`.

### 2. [P1] Dos paquetes de revisión sobrescriben el mismo resultado

Ubicación: `survey_ginf/review.py:285` y `:297`.

Todos los paquetes sobre un mismo archivo base escriben `<base>_REVISADO.xlsx`. El nombre no incorpora paquete, revisión ni identidad del contenido, y no existe rechazo de una salida ya existente.

**Reproducción:** aprobar y aplicar dos paquetes distintos sobre base.xlsx. Ambos devolvieron base_REVISADO.xlsx; después del segundo, cambió el hash del archivo al que apuntaba el primero.

Consecuencia: se pierde el primer resultado revisado y su ruta deja de representar aquel paquete. Además, el segundo parte de la base original, por lo que no constituye una revisión acumulativa de la primera.

Corrección propuesta: resultados inmutables por paquete, recibos con hashes de cada salida y definición explícita de la base de una revisión sucesiva. Reaplicar el mismo paquete debería reutilizar el resultado verificado o rechazar la repetición.

Caso: `test_second_packet_preserves_first_review_output`.

### 3. [P1] Una entrega reutilizada conserva datos de un lote anterior

Ubicación: `survey_ginf/spatial_export.py:192`, `:243`, `:270`.

La entrega se construye dentro de carpetas existentes copiando los resultados actuales. No se reconstruye su contenido a partir del manifiesto; el índice se reemplaza, pero quedan archivos de entradas anteriores.

**Reproducción:** procesar a.xlsx y b.xlsx; volver a ejecutar process_batch con solamente a.xlsx en el mismo directorio, con resume=False. El índice enumera una tabla, la carpeta TABLAS_XLSX contiene dos y `verify_attestation` devuelve `ok=True`.

Consecuencia: el sello confirma los bytes de una carpeta que incluye información ajena al lote vigente. Un consumidor que abra todas las tablas o capas puede incorporar registros excluidos.

Alcance: confirmado con reutilización del directorio de salida de process_batch/CLI. La API web crea directorios por ejecución; esa separación reduce la exposición de su flujo normal a este defecto.

Corrección propuesta: construir cada entrega en un directorio nuevo, comprobar correspondencia exacta entre índice y artefactos y reemplazar/publicar el conjunto terminado. Conservar históricos fuera de la carpeta definitiva.

Caso: `test_reused_delivery_contains_only_current_batch`.

### 4. [P1] Reglas ERROR desaparecen si se configura una columna inexistente

Ubicación: `survey_ginf/custom_rules.py:95` y `:108`.

Si falta el campo principal, las reglas que no son required se omiten. Si falta when_field, se crea una máscara completamente falsa. En ambos casos una regla ERROR puede producir cero hallazgos.

**Reproducción:** regla range con mínimo 18 sobre un registro de edad 10. Una variante apunta el campo a una columna inexistente; otra añade un when_field inexistente. Ambas devuelven una tabla vacía. El control con la regla correctamente configurada detecta el incumplimiento.

Consecuencia: una mala configuración se interpreta como ausencia de errores, en lugar de impedir la evaluación. Esto también limita la corrección anterior que vuelve a aplicar reglas durante la revisión: las reglas se ejecutan, pero este evaluador las omite.

Corrección propuesta: validar previamente todos los campos referenciados y los parámetros de cada operador; devolver un error de esquema bloqueante para reglas ERROR no evaluables.

Casos: `test_error_rule_reports_missing_configuration[field]` y `[when_field]`.

## Otros defectos confirmados

### 5. [P2] Una revisión que falla puede dejar resultados parciales sin recibo final

Ubicación: `survey_ginf/review.py:187`, `:297`, `:310`.

**Reproducción:** un paquete aprobado contiene dos archivos. Se altera el segundo archivo base después de aprobar. Al aplicar, el primero se escribe como revisado; la comprobación del segundo aborta con error de hash. Queda el primer resultado y no se crea APPLY_RECEIPT.json.

Consecuencia: una operación informada como fallida ya modificó el conjunto de resultados. Un reintento también puede sobrescribir la salida parcial.

Corrección propuesta: validar todas las bases antes de escribir, generar todas las salidas temporalmente y confirmar el conjunto con recibo recuperable. La validación previa por sí sola no resuelve errores de escritura posteriores.

Caso: `test_review_failure_leaves_no_partial_outputs`.

### 6. [P2] Los nombres reservados permiten archivos sin manifestar dentro de media

Ubicación: `survey_ginf/release.py:216` y `:217`.

La excepción para RELEASE_MANIFEST.json y RELEASE_APPROVAL.json compara solamente el nombre del archivo, no su ruta relativa.

**Reproducción:** añadir media/RELEASE_APPROVAL.json después de aprobar un candidato. La verificación sigue devolviendo `ok=True`, sin fallos. Un control con media/extra.json sí es rechazado.

Consecuencia: el verificador no detecta todos los archivos nuevos de las carpetas que se entregan al publicador. No se demostró ejecución de contenido ni explotación remota; el defecto confirmado es la omisión en el control de integridad.

Corrección propuesta: exceptuar únicamente las dos rutas de metadatos situadas en la raíz, nunca cualquier archivo con esos nombres.

Caso: `test_reserved_filename_in_media_is_not_exempt`.

### 7. [P2] Se siguen perdiendo ciertos identificadores textuales al importar

Ubicación: `survey_ginf/io_utils.py:97`, `:118`, `:124`, `:130`.

**Reproducción:** GlobalID contiene el texto literal NA. Tanto en XLSX como en CSV, read_table devuelve NaN. La corrección anterior de dtype=object preserva ceros iniciales, pero no desactiva la interpretación predeterminada de marcadores de ausencia.

Consecuencia: un identificador o respuesta textual válido puede desaparecer de los datos interpretados. El archivo binario original permanece preservado; la pérdida afecta a las tablas procesadas.

Corrección propuesta: definir expresamente qué valores representan ausencia y preservar textos literales al leer; cubrir valores vacíos reales y textos como NA/N/A con pruebas diferenciadas.

Casos: `test_literal_na_survives_input[xlsx]` y `[csv]`.

### 8. [P2] Una hora nativa de Excel se convierte en «No disponible»

Ubicación: `survey_ginf/harmonizer.py:43` y `:63`.

**Reproducción:** escribir una celda nativa de hora con openpyxl. read_table recupera datetime.time(9,30,15), pero al mapearla como start_source, hr_inicio termina en «No disponible».

La prueba usa una celda de hora real: escribir datetime.time mediante DataFrame.to_excel puede convertirlo en texto y ocultar el defecto.

Consecuencia: se pierde una hora válida y puede generarse una brecha histórica inexistente. El conversor contempla timestamps, cadenas y seriales numéricos, pero no datetime.time.

Corrección propuesta: tratar explícitamente datetime.time en la conversión de horas, sin introducir una fecha arbitraria.

Caso: `test_excel_native_time_survives_normalization`.

### 9. [P2] La agrupación web aplica a otro Excel el nombre de hoja del primero

Ubicación: `survey_ginf/web_api.py:553`, `:576`, `:610`; consumo en `survey_ginf/batch.py:146`.

**Reproducción:** subir dos libros con iguales columnas y datos, pero hojas Hoja_A y Hoja_B. Analizar y aprobar el mapeo. La API procesa el primero y bloquea el segundo con `Worksheet named 'Hoja_A' not found`.

Consecuencia: archivos estructuralmente compatibles no pueden procesarse juntos con la receta compartida. La respuesta devuelve HTTP 200 con ok=false, un archivo procesado y otro bloqueado; no afirma éxito completo.

Corrección propuesta: resolver la hoja por archivo, validando su estructura, o incluir la identidad de selección de hoja en el ámbito de la receta y en la agrupación.

Caso: `test_web_mapping_supports_equal_structure_different_sheet_names`.

## Evidencia y reproducción

Archivo ejecutable: [deep_audit_cases.py](deep_audit_cases.py). Registro: [deep-audit-tests.txt](deep-audit-tests.txt).

Desde la raíz del proyecto:

```powershell
.venv\Scripts\python.exe -m pytest audit/deep_audit_cases.py -q -s --tb=short
```

Resultado: **11 failed, 2 passed**, en aproximadamente diez segundos. El código de salida esperado es 1 mientras existan estos defectos. Las pruebas expresan el comportamiento correcto; no se han marcado xfail ni se han relajado para obtener verde. El nombre del archivo evita añadir fallos deliberados a la búsqueda automática de pruebas normales.

Los dos controles que pasan verifican que una regla válida sí detecta edad insuficiente y que un archivo extra de nombre ordinario sí invalida un candidato.

Se volvió a ejecutar la suite existente con `.venv\Scripts\python.exe -m pytest tests -q`: **76 passed, 5 skipped, 2 warnings**, en 34,56 segundos. Las cinco omisiones corresponden a la GUI opcional; las advertencias son de deprecación del cliente de pruebas. Registro: [deep-baseline-tests.txt](deep-baseline-tests.txt). `git diff --check` y la compilación del archivo de pruebas finalizaron sin errores. Esto demuestra que los nuevos casos exponen vacíos de cobertura aunque la suite anterior siga pasando.

Todas las entradas son sintéticas y temporales. La prueba de publicación sustituye búsqueda, creación y publicación por simuladores. No se modificaron formularios, datos ni permisos de ArcGIS; tampoco se publicaron commits o releases en GitHub.

La auditoría cubrió casos adversos de integridad, revisiones sucesivas, fallo parcial, reutilización de entregas, semántica de importación y agrupación web. **No certifica** funcionamiento del SDK contra un portal real, GUI PySide6, resistencia a archivos de varios GB, comportamiento concurrente bajo carga ni recuperación completa ante apagado del equipo. Esas áreas requieren ensayos específicos adicionales; no se presentan como hallazgos confirmados.

Orden recomendado de corrección: instantáneas de publicación; salidas inmutables y aplicación transaccional de revisiones; entregas reconstruidas; validación de reglas; después los hallazgos restantes. Cada arreglo debe convertir sus casos de auditoría en regresiones de la suite normal.

# Correcciones de la auditoría

Implementadas localmente en la rama `fix/audit-integrity`, sobre el commit `054f3188548ab4384d67fcd62941ccf21da0e8cf`. No se han publicado en GitHub ni en ArcGIS.

## Cambios

| Defecto | Corrección |
|---|---|
| Revisión alterada después de aprobar | Verificación del manifiesto, snapshot y diff antes de aplicar; procesamiento de los bytes verificados en memoria, sin volver a leer decisiones desde disco. |
| Fuentes homónimas sobrescriben resultados | Nombres con identidad de fuente para tablas, auditorías, linaje y capas; rechazo de la misma ruta repetida en un lote. Verificación del hash de las tablas al construir la entrega. |
| Caché acepta evidencia modificada | Hashes adicionales de auditoría, resumen y linaje CSV/JSON, guardados en SQLite y verificados antes de reutilizar. |
| Se pierden reglas al revisar | Contexto original de política, reglas, catálogo y aplicabilidad de manzana almacenado en el XLSX protegido por hash. La revisión usa ese contexto y conserva los hallazgos técnicos. |
| Pérdida de ceros iniciales | Lectura sin inferencia numérica de texto; preservación también al recuperar la caché, preparar colas y aplicar revisiones. |
| Justificaciones vacías aceptadas | Detección explícita de nulos antes de convertir a texto, en preparación y aplicación. |
| Puerto alternativo bloqueado | Se permite el origen real del servidor; las pruebas comprueban que otros orígenes siguen rechazándose. |
| Limpieza falla en Windows | Cierre explícito de conexión SQLite y lector Shapefile en las pruebas afectadas. |
| Release Candidate cambia con la hora | Normalización de la fecha de modificación interna del XLSX, además de los timestamps del ZIP. Prueba con dos fechas distintas de guardado. |

El último defecto apareció de forma intermitente al ejecutar la suite completa. La prueba existente ahora reproduce el cambio de hora de forma determinista.

## Validación

- Suite completa: **76 pruebas pasan, 5 omitidas**, sin fallos. Las omitidas corresponden a PySide6, dependencia opcional no instalada.
- **20 pruebas nuevas** en `tests/test_audit_regressions.py`, incorporadas a la suite habitual. Incluyen ejecución paralela, alteración entre verificación y aplicación, cuatro tipos de evidencia de caché, política original, orígenes ajenos e IDs durante todo el ciclo de revisión.
- Se corrigió la lectura del test de preservación de datos para que no elimine él mismo los ceros al verificar el XLSX; ahora exige explícitamente `00123` y `00456`.
- Self-test: `SELFTEST_V7_2_OK`.
- Ruff, categorías `F821,F822,F823,E9`: sin errores. `git diff --check`: correcto.
- No se realizaron operaciones reales contra ArcGIS. Se conserva la validación de publicación con servicios simulados de la suite.

Evidencia en `fix-full-tests.txt`, `fix-targeted.txt`, `fix-selftest.txt` y `fix-final-checks.txt`. Los logs sin prefijo `fix-` corresponden al diagnóstico anterior y conservan los fallos originales.

## Uso y compatibilidad

La instalación editable existente en `.venv` ya utiliza las correcciones. Para iniciar la aplicación desde la carpeta del proyecto:

```powershell
.\.venv\Scripts\python.exe main.py
```

Para repetir la suite:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Las cachés del formato anterior se regeneran; SQLite incorpora automáticamente la columna de hashes. Los nombres derivados incluyen una identidad estable de la ruta fuente: debe consultarse el manifiesto o índice de entrega, sin construir nombres a mano.

Las revisiones antiguas con reglas personalizadas sin contexto recuperable se bloquean y requieren regenerar la salida. Esto evita descartar silenciosamente sus controles. Los nuevos artefactos incluyen el contexto completo y no dependen de que el archivo externo de reglas siga disponible. Una política explícita diferente de la original también se rechaza.

Estos cambios son de código fuente, aún sin publicar. El wheel histórico `dist/survey_ginf-7.2.3-py3-none-any.whl`, sus metadatos de build y sus comprobantes de release no se han reemplazado: instalar ese wheel antiguo no incluye estas correcciones.

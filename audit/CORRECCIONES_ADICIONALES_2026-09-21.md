# Cierre de los siete hallazgos pendientes

Fecha: 2026-09-21. Rama local fix/audit-integrity. Se conservan las correcciones de las dos rondas anteriores.

## Cambios

1. **Publicaciones concurrentes.** Se agregó una reserva SQLite durable por portal, propietario y release. La adquisición se realiza dentro de una transacción exclusiva antes de consultar/crear. Funciona entre hilos y procesos que comparten el registro del mismo usuario/equipo, incluso si usan copias del candidato en carpetas distintas. Los estados RESERVED, CREATING, CREATED y PUBLISHED distinguen el punto alcanzado. Un error previo a crear libera la reserva; una creación intentada o un borrador existente bloquean el reintento automático. Los recibos incorporan un identificador de intento y no se sobrescriben entre publicaciones autorizadas.

2. **Recetas alteradas.** Se recalcula recipe_sha256 al cargar y se rechazan diferencias. Una receta histórica sin hash queda LEGACY_UNAPPROVED; no se presenta como aprobada por el solo contenido de status.

3. **Decisiones guardadas y paquete antiguo.** Guardar decisiones invalida el paquete activo. Editar o guardar en React limpia la propuesta y aprobación visuales. La pantalla exige guardar cambios antes de proponer. Antes de aprobar/aplicar, el servidor coteja también la huella de la cola vigente.

4. **Aprobación de un paquete distinto.** Aprobar y aplicar exigen packet_id y manifest_sha256. Campos desconocidos son rechazados. La propuesta devuelve ambas identidades y la interfaz las conserva y envía; un paquete obsoleto devuelve 409. Las mutaciones de revisión quedan protegidas por el lock de sesión durante toda la operación.

5. **Valor anterior incorrecto.** El diff obtiene el valor anterior del archivo base leído y verificado por hash. Contrasta las columnas actual__ y bloquea discrepancias. También bloquea identidades de fila ambiguas y decisiones duplicadas. La nueva validación se identifica como versión 2; los paquetes antiguos deben reproponerse y aprobarse nuevamente.

6. **Metadatos de sesión dañados.** Se validan estructura y tipos. Una sesión inválida usa valores seguros, conserva el original y una copia .session.invalid.<hash>.json cuando es posible. Los avisos se exponen por API y se muestran al recuperar la sesión; no se impide iniciar las demás sesiones.

7. **Última ejecución incompleta.** Solo se recuperan ejecuciones cuyo ledger indica COMPLETED o COMPLETED_WITH_BLOCKERS, cuyo manifiesto coincide con la huella registrada y cuya entrega tiene índice y atestación válida con el mismo run_id. Se prefiere la ejecución guardada si cumple estas condiciones; de lo contrario se busca otra confirmada. Las incompletas se conservan y se informa de su exclusión.

## Validación

**Resultado final: 116 pruebas aprobadas, 5 omitidas por la GUI opcional y 2 advertencias de deprecación, en 85,53 segundos.** La autoprueba devuelve SELFTEST_V7_2_OK. Ruff en las categorías indicadas y git diff --check finalizan sin errores. La compilación Vite también finaliza correctamente.

Los casos de diagnóstico se incorporaron a [tests/test_third_audit.py](../tests/test_third_audit.py). Se añadieron controles del flujo completo aprobar/aplicar, identidad ausente o incorrecta, recetas históricas, decisiones duplicadas, paquetes antiguos, preservación de metadatos y aislamiento entre sesiones, y reservas comprobadas desde un proceso Python separado.

También se simula el fallo del portal después de crear un borrador y se comprueba que su ID se conserva y que no se crea otro al reintentar. Todos estos servicios ArcGIS son simulados; no se publicaron formularios reales.

Comandos:

```powershell
.venv\Scripts\python.exe -m pytest tests -q --tb=short
.venv\Scripts\python.exe selftest.py
.venv\Scripts\python.exe -m ruff check survey_ginf tests/test_third_audit.py tests/conftest.py --select F821,F822,F823,E9
git diff --check
```

La interfaz se compiló con pnpm build desde web. Se actualizaron los archivos distribuidos en survey_ginf/web_dist para que la aplicación local use el frontend corregido, no solamente el código JSX.

Evidencia: third-fix-full-tests.txt, third-fix-targeted.txt, third-fix-selftest.txt y third-fix-web-build.txt. third-audit-tests.txt conserva el diagnóstico anterior. Las pruebas usan un registro de publicaciones temporal y no escriben en el registro real del usuario.

## Compatibilidad y operación

- Ejecutar el código actualizado con `.venv\Scripts\python.exe main.py`. El wheel histórico de dist no se reconstruyó.
- Los clientes externos que llamen reviews/approve o reviews/apply deben enviar packet_id y manifest_sha256 recibidos de reviews/propose. La interfaz incluida ya lo hace.
- Volver a proponer/aprobar los paquetes antiguos; las nuevas identidades evitan sobrescribir sus evidencias anteriores. Las recetas sin hash también requieren revisar y guardar una nueva aprobación.
- El registro por defecto está en `~/.survey_ginf/publications.sqlite`. Puede configurarse con SURVEY_GINF_PUBLICATION_DB. Si hay un intento incierto, el error muestra la ubicación del registro; deben cotejarse sus datos y los recibos con el borrador o publicación en ArcGIS antes de autorizar otro intento. No se libera automáticamente un intento que pudo tener efectos remotos.
- La reserva coordina procesos del mismo usuario/equipo que comparten esa base. No es un bloqueo distribuido entre equipos con registros independientes. No se certificó el SDK contra un portal real ni recuperación física ante pérdida de energía.
- Los nombres de actores siguen siendo declaraciones locales, tal como documenta el producto. No se introduce autenticación corporativa ni firma digital.

Los cambios permanecen locales; no se enviaron commits a GitHub ni se desplegó la aplicación.

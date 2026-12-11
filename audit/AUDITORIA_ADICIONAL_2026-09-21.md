# Tercera auditoría: aprobaciones, concurrencia y recuperación

**Actualización posterior:** los siete hallazgos se corrigieron en el código local. Véase [CORRECCIONES_ADICIONALES_2026-09-21.md](CORRECCIONES_ADICIONALES_2026-09-21.md). Los fallos documentados abajo corresponden al diagnóstico anterior.

Fecha: 2026-09-21. Repositorio oscaresteban1924/survey123_leidy. Rama local fix/audit-integrity, basada en 054f3188548ab4384d67fcd62941ccf21da0e8cf, **incluyendo todas las correcciones locales de las dos rondas anteriores**.

**Resultado: siete defectos adicionales confirmados.** Se ejecutaron once casos: ocho fallan y tres controles pasan. La sesión corrupta tiene dos variantes; por eso hay ocho pruebas fallidas y siete causas. Esta ronda añade pruebas y documentación; estos nuevos defectos siguen pendientes de corrección.

Las prioridades son de reparación: P1 alta, P2 media. Los escenarios de publicación usan servicios simulados y no demuestran explotación remota. Se excluye de los hallazgos la limitación ya documentada de identidad local autodeclarada: las pruebas no falsifican firmas ni suplantan cuentas.

## 1. [P1] Dos publicaciones simultáneas crean dos formularios del mismo candidato

Ubicación: `survey_ginf/release.py:292`, `:306`, `:326`.

La búsqueda de duplicados y la creación del formulario son operaciones separadas. No hay una reserva exclusiva por candidato que abarque ambas. La nueva instantánea protege los bytes, pero no impide esta carrera.

**Prueba:** dos hilos publican el mismo candidato válido y aprobado. Una barrera hace que ambos alcancen la consulta cuando no existe una publicación. El servicio simulado devuelve dos identificadores: form-1 y form-2. Ambas llamadas finalizan con éxito.

Consecuencia: dos formularios remotos para un mismo release; ambos recibos además usan el mismo nombre local, por lo que una escritura puede reemplazar a la otra. El botón ocupado de una sola pantalla no cubre varias pestañas, sesiones o llamadas CLI concurrentes.

Corrección propuesta: reservar de forma persistente y exclusiva la publicación por identidad de candidato antes de consultar y crear; registrar su transición, resultado y borrador para recuperar fallos. Un lock de hilo solo cubre un proceso. La coordinación entre equipos necesita un mecanismo compartido o una capacidad de idempotencia del servicio, cuya disponibilidad no se verificó en esta auditoría.

Caso: `test_concurrent_publications_create_only_one_form`.

## 2. [P1] Una receta alterada conserva la aprobación anterior

Ubicación: `survey_ginf/recipes.py:35`, `:95`; consumo en `survey_ginf/preflight.py:89`.

Al cargar una receta se conserva recipe_sha256 del JSON sin compararlo con el contenido actual. La propiedad approved comprueba solamente que status sea APPROVED.

**Prueba:** guardar y aprobar una receta que usa la columna observ. Editar únicamente recipe.observ_source para apuntar a observ_alternativa, manteniendo intactos hash, actor y aprobación. process_file con require_approved_recipe=True procesa el archivo, conserva estado APPROVED y produce la observación «DATO NO APROBADO».

Consecuencia: el modo que exige una receta aprobada acepta correspondencias distintas de las aprobadas. Es una inconsistencia comprobable de integridad local, incluso sin regenerar el hash almacenado.

Corrección propuesta: recalcular y comparar la huella al cargar; rechazar o invalidar la aprobación si cambió el contenido, y aplicar un tratamiento explícito a recetas históricas sin huella. Vincular también la identidad y versión de receta consumida con la evidencia de aprobación.

Caso: `test_modified_approved_recipe_is_rejected`. Control: una receta intacta sí procesa correctamente.

## 3. [P1] Guardar decisiones nuevas no invalida el paquete aprobado anterior

Ubicación: `survey_ginf/web_api.py:942`, `:973`, `:976`; `web/src/App.jsx:213`, `:215`, `:221`.

save_reviews actualiza la cola pero conserva state.review_packet. apply_reviews usa ese paquete sin contrastarlo con la cola vigente. La interfaz tampoco limpia packetApproved al editar o guardar.

**Prueba con API:** guardar DECISIÓN A, proponer y aprobar; guardar DECISIÓN B; aplicar. La respuesta devuelve ok=true y la salida contiene DECISIÓN A.

Consecuencia: se muestra éxito tras aplicar valores antiguos, distintos de los que el operador acaba de guardar. Los bytes aplicados sí pertenecen al paquete antiguo aprobado; el defecto está en vincular la acción del usuario con ese paquete obsoleto.

Corrección propuesta: invalidar la propuesta activa y su estado visual ante cambios, asociar el paquete a la huella de la cola vigente y responder 409 cuando guardar haya dejado obsoleta la aprobación. Exigir una nueva propuesta y aprobación para B.

Caso: `test_saving_new_decisions_invalidates_approved_packet`.

## 4. [P1] La aprobación web no identifica el paquete que revisó la persona

Ubicación: `survey_ginf/web_api.py:255`, `:952`, `:965`; `web/src/App.jsx:221`.

El cuerpo de aprobación contiene aprobador y nota, pero no exige una identidad de paquete. El servidor aprueba el valor mutable state.review_packet. La interfaz retiene un booleano, no el packetId recibido.

**Prueba:** generar A, luego generar B en la misma sesión, simulando otra pestaña. Enviar una aprobación que especifica expresamente packet_id de A y una nota que dice que se revisó A. El modelo de entrada ignora ese campo extra; el servidor devuelve éxito y crea una aprobación cuyo subject_id corresponde a B.

Consecuencia: alguien puede aprobar una propuesta distinta de la que estaba examinando. No es el mismo defecto del punto anterior: ocurre al aprobar, aunque B sea la cola vigente y todavía no se haya aplicado nada.

Corrección propuesta: exigir packet_id y huella del manifiesto en aprobar/aplicar; rechazar desajustes y campos no admitidos; conservar esas identidades en el estado de la interfaz y realizar la comprobación y transición dentro de una sección crítica.

Caso: `test_approval_is_bound_to_packet_seen_by_reviewer`.

## 5. [P2] El diff de revisión puede mostrar un valor anterior falso

Ubicación: `survey_ginf/review_control.py:64`, `:65`, `:77`.

El diff toma antes de las columnas actual__ de la cola editable. La verificación del hash del libro base no comprueba que esas columnas reflejen los datos reales de la fila.

**Prueba:** la base verificada contiene observ=original. Cambiar solamente actual__observ de la cola a «VALOR ANTERIOR FALSO». El paquete queda listo para aprobar, el CSV presenta ese valor falso y el paquete se aprueba y aplica sin bloqueo.

Consecuencia: la comparación presentada para tomar la decisión puede ser incorrecta, aunque la base y el paquete conserven sus hashes. Es relevante al editar la cola con Excel o usar el flujo CLI; la pantalla web restringe qué columnas guarda.

Corrección propuesta: reconstruir los valores anteriores desde la base verificada y el record_id, o cotejarlos y bloquear diferencias antes de producir el diff. Validar también la unicidad de la identidad de fila al preparar.

Caso: `test_review_diff_before_value_matches_verified_base`. Control: modificar el libro base sí bloquea la propuesta.

## 6. [P2] Una sesión con metadatos de tipo incorrecto impide iniciar toda la aplicación

Ubicación: `survey_ginf/web_api.py:135`, `:159`, `:368`.

La recuperación captura errores de lectura/JSON, pero supone que el JSON es un objeto y que workers se convierte a entero. Una excepción al recuperar una sola sesión sale de SessionStore y aborta create_api.

**Pruebas:** reemplazar .session.json de una sesión temporal por {"workers":"inválido"} y, en otra variante, por []. El arranque falla con ValueError o AttributeError, respectivamente. Son JSON sintácticamente válidos.

Consecuencia: un archivo de configuración local deteriorado o editado puede impedir acceder también a sesiones sanas. No se afirma que la API normal genere esos valores: el disparador confirmado es un archivo persistido inválido.

Corrección propuesta: validar esquema y tipos de cada sesión, aislar el fallo, conservar evidencia del archivo dañado y recuperar con valores seguros o excluir esa sesión con un mensaje accionable.

Casos: `test_corrupt_session_does_not_prevent_app_start[metadata0]` y `[metadata1]`. Control: una sesión válida se recupera.

## 7. [P2] Reiniciar selecciona una ejecución fallida como última ejecución válida

Ubicación: `survey_ginf/web_api.py:156`, `:158`.

La selección de recuperación considera válido todo directorio que tenga MANIFIESTO_LOTE_GINF.json y elige por fecha de modificación. No usa la última ejecución guardada en .session.json ni verifica cierre y atestación.

**Prueba:** generar una ejecución completa y guardarla como latest_run_dir. Ejecutar otra e inyectar un error en build_final_delivery: el pipeline falla, queda el manifiesto y no hay atestación. Al reconstruir SessionStore se selecciona el directorio fallido en lugar del completo.

Consecuencia: después de reiniciar, la aplicación puede señalar una entrega incompleta y ocultar como última disponible la entrega válida anterior. Esta prueba inyecta un error de finalización; no simula un corte eléctrico físico.

Corrección propuesta: recuperar la última ejecución confirmada y verificar su estado, índice y sello. Presentar por separado ejecuciones fallidas o interrumpidas. La fecha del directorio no es prueba de éxito.

Caso: `test_restart_does_not_select_unfinished_run`.

## Evidencia y alcance

- [Casos ejecutables](third_audit_cases.py).
- [Salida de ejecución](third-audit-tests.txt): **8 failed, 3 passed, 2 warnings**, en 14,22 segundos. Los ocho fallos son las garantías todavía incumplidas; se espera código de salida 1.
- La última ejecución de la suite normal, realizada al cerrar las correcciones previas, fue **96 passed, 5 skipped**: [registro previo](deep-fix-full-tests.txt). Esta ronda no modificó el código productivo ni volvió a ejecutar esa suite sin cambios.

Desde la raíz del repositorio:

```powershell
.venv\Scripts\python.exe -m pytest audit/third_audit_cases.py -q -s --tb=short
```

El archivo no se llama test_*.py para mantener los fallos diagnósticos separados de la suite normal. Los controles que pasan comprueban receta intacta, rechazo de base alterada y recuperación de sesión válida.

Todos los archivos se generaron con datos sintéticos en temporales. No se publicaron formularios reales, no se modificó ArcGIS y no se enviaron cambios a GitHub. Las pruebas de API se ejecutaron con TestClient; la conducta de los botones se revisó en el código React, sin una prueba visual en navegador.

La auditoría no certifica múltiples equipos contra un portal real, tiempos de consistencia del buscador ArcGIS, durabilidad ante apagados ni rendimiento con grandes volúmenes. Tampoco reabre como pendientes los nueve defectos de la ronda anterior: los hallazgos aquí tienen disparadores y causas diferentes.

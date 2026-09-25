## 7.16.0 — Módulos, elementos y correspondencia del XLSForm

- Grupos simples con orden, asignación de elementos y protección de dependencias.
- Paleta para insertar elementos; texto multilínea, hora y nota informativa.
- Introducción exportada, presentación de texto y selección única alineada con la vista previa.
- Lectura del XLSForm final y bloqueo de paquetes con divergencias estructurales.
- Informe correspondencia.json y regeneración de paquetes anteriores sin control.
- Documentación explícita del alcance y aceptación en Survey123.

## 7.15.0 — Vista previa en vivo del constructor

- Panel visible desde Proyecto y disponible durante los cuatro pasos.
- Acceso directo a editor y vista previa en pantallas pequeñas.
- Presentación de teléfono y pantalla amplia, estado vacío y contador de preguntas visibles.
- Selección múltiple mediante casillas, ayudas y errores junto al campo.
- Conservación de las respuestas al alternar vistas y explicación de funciones que requieren Survey123.

## 7.14.0 — Controles del constructor

- Límites de longitud y selección múltiple, validados por el servidor y exportados al XLSForm.
- Mensajes de corrección y longitud de almacenamiento para texto largo.
- Vista previa con respuestas controladas y comprobación de respuestas de ejemplo.
- Protección de eliminación y orden de preguntas con dependencias.
- Compatibilidad con borradores y huellas de paquetes anteriores sin controles nuevos.

## 7.13.0 — Estudio de formularios y documentación integrada

- Inicio con navegación contrastada, jerarquía de acciones y recorrido de adaptación.
- Editor por tareas con comparación del original, restablecimiento individual y vista de redacción.
- Datos del proyecto separados del contenido, responsable disponible en la revisión final.
- Guía local con ocho artículos, búsqueda sin distinción de tildes, ejemplos y términos.
- Documentación de usuario, diseño, accesibilidad y mantenimiento.
- Protección contra eventos de paneles interiores que cerraban la adaptación.

## 7.12.0 — Espacio de trabajo directo

- Inicio compacto con importación de XLSForm/ZIP que abre directamente el editor.
- Selección explícita entre archivo local y cuenta ArcGIS.
- Trabajo guardado en lista con búsqueda y continuación, sin identificadores técnicos en los botones visibles.
- Formularios, pruebas/revisión y respaldos en secciones separadas.
- Navegación clara en escritorio y menú plegable accesible en móvil.
- Diseño claro, tipografía moderada, menos bloques informativos y detalles técnicos bajo consulta.

## 7.11.0 — Interfaz orientada al trabajo con formularios

- Inicio reorganizado: adaptar y copiar como acción principal, recorrido explicado y tareas secundarias diferenciadas.
- Adaptaciones guardadas con búsqueda, estados de carga, recuperación ante errores y continuación directa.
- Navegación móvil con etiquetas visibles y acceso por teclado al contenido principal.
- Progreso de cuatro pasos en la adaptación local y selección de archivos con instrucciones.
- Errores persistentes con cierre explícito; avisos de éxito legibles y diferenciados.
- Respaldo bajo una sección desplegable y seguimiento compacto cuando no hay versiones.
- Pruebas de navegador para búsqueda, recuperación de consultas, teclado, móvil y permanencia de errores.

## 7.10.0 — Correcciones de seguridad y separación de responsabilidades

- API local protegida por clave aleatoria por arranque; interfaz y descargas autenticadas.
- Identidad y ubicación de registros verificadas; rechazo de rutas externas y enlaces.
- Restauración preparada antes de publicación, con reversión ante errores de escritura y rechazo de conflictos archivo/carpeta.
- Evaluación regex con plazo y límites explícitos; admisión acotada de solicitudes, sesiones, registros y almacenamiento.
- Módulos independientes para almacenamiento de eventos, respaldos y controles de acceso.
- HTTPS para portales ArcGIS y límites de expansión de sus paquetes ZIP.
- Pruebas de regresión para los hallazgos reproducidos; pip actualizado en el entorno local.

## 7.9.0 — Trabajo guiado por encuesta

- Ficha con secciones de resumen, respuestas, pruebas, revisión e historial; siguiente paso según pendientes y agrupación de versiones del mismo proyecto.
- Adaptación por objetivo con selección persistente: preguntas, opciones, condiciones o información del proyecto; continuidad desde el inicio.
- Acceso desde un hallazgo a la celda y página correctas, conservando la edición y la comprobación de copias.
- Casos de prueba derivados del formulario y resultados declarados ligados a su versión.
- Requisitos de proyecto con fuente, versión, apartado, aplicabilidad, responsable y referencia de evidencia. Las modificaciones invalidan revisiones anteriores.
- Protocolo de usabilidad preparado para participantes reales; sin atribuir resultados de pruebas humanas a la automatización.

## 7.8.0 — Continuidad, correcciones y respaldo verificable

- Adaptaciones con autoguardado, revisión por número de versión, recuperación de copias dañadas y continuidad tras cerrar la aplicación.
- Repeticiones anidadas: columnas de relación explícitas, identificadores vacíos o duplicados, registros huérfanos y cantidades esperadas por principal.
- Corrección de celdas desde la ficha, copia XLSX con textos literales, responsable y motivo; comprobación automática del resultado y conservación del original.
- Comparación con la versión de origen: preguntas, reglas, opciones, configuración y archivos de apoyo, con pruebas recomendadas.
- Respaldo de encuestas de la sesión con manifiesto SHA-256 y recuperación en otra sesión; verificación de rutas, archivos faltantes, duplicados y tamaños.
- La aceptación exige comprobaciones vigentes de respuestas y repeticiones. Los cambios invalidan la aceptación anterior.

## 7.7.0 — Proyecto completo y revisión por versión

- Importación XLSForm/ZIP con carpetas de apoyo, inventario de dependencias y conservación del original.
- Controles para condiciones, obligatoriedad y cantidad de repeticiones en bloques existentes.
- Comprobación de respuestas CSV/XLSX contra el formulario exacto, con hallazgos por fila y límites de cobertura explícitos.
- Ficha de versión con archivos, cambios, comprobaciones, evidencias y decisiones; continuidad desde una copia anterior.
- Revisión declarada con responsable, función, justificación y referencia institucional. No se transfiere a una versión nueva ni a respuestas posteriores.

## 7.6.0 — Recorridos guiados y adaptación conservadora

- Inicio con Crear, Adaptar y Continuar; acceso a copias recientes y próximo paso del borrador.
- Adaptación local de textos XLSForm: inventario de grupos, repeticiones, cálculos y listas externas; comparación previa y paquete con original, copia y registro de cambios.
- Conservación de estructuras del libro mediante edición puntual de XML, sin reescribir otros archivos internos.
- Avisos junto a preguntas, corrección asistida de opciones y foco en el primer bloqueo.
- Trazabilidad de controles con fuente, apartado, responsable, método y justificación de aplicabilidad.
- Ocho casos guiados de prueba, con evidencias asociadas a caso, dispositivo y versión del paquete.

## 7.5.0 — Recuperación y reutilización de encuestas

- Corrige condiciones encadenadas en vista previa y XLSForm; elimina respuestas de preguntas ocultas.
- Autoguardado con control de conflictos, historial y recuperación de borradores dañados conservando el original.
- Biblioteca por sesión, copias para adaptar e importación/exportación JSON; importación XLSForm básica conservadora.
- Expediente de evidencias vinculado al paquete y al diseño mediante SHA-256, con detección de archivos alterados.
- Perfil prospectivo por defecto en CLI release-prepare; compatibilidad histórica explícita.
- Lenguaje institucional en plantillas y controles prospectivos.

# 7.4.2 — lenguaje institucional y orientación al usuario

- Tratamiento de usted en los recorridos principales, mensajes y documentos generados.
- Títulos directos, instrucciones de corrección y estados que distinguen diseño, validación y publicación.
- Descarga identificada como formulario y archivos de validación, con explicación de contenido y pasos siguientes.
- Pruebas de navegador actualizadas a las etiquetas accesibles actuales; controles funcionales conservados.

# 7.4.1 — correcciones de la auditoría del 24 de septiembre

- Control de precisión también en GPS añadido; verificación de la restricción efectiva en el XLSForm final.
- Restricciones y mensajes originales del GPS conservados al combinar el límite de precisión.
- Rangos numéricos exportados sin redondear a seis cifras significativas.
- Recibos dañados aislados con aviso, recuperación del último paquete válido y guardado del borrador independiente.
- Escritura atómica de archivos JSON del piloto y regresiones para los cuatro fallos.

# 7.4.0 — creación guiada y controles prospectivos

- Creador de encuestas en cuatro pasos, con borrador persistente, conflictos de revisión y recuperación del último piloto coincidente.
- Editor de siete tipos de respuesta, plantillas editables, condiciones, rangos, orden y vista previa orientativa.
- XLSForm nuevo con controles protegidos, territorio obligatorio relacionado y precisión definida por el proyecto.
- Paquete piloto con informe HTML/JSON, diccionario, plan de prueba, scripts, medios y manifiesto verificable.
- Exportación bloqueada por vacíos importantes y por incompatibilidad entre acceso público y proyección JavaScript.
- Adaptación web exige controles prospectivos antes de aprobar/publicar; corregido el destino MOBILE y la repetición de candidatos bloqueados.
- Cumplimiento integral y prueba de campo permanecen pendientes explícitos; no se emite certificación automática.

# 7.3.1 — experiencia de usuario centrada en Survey123

- Inicio orientado a tareas, con Adaptar Survey123 como acción principal.
- Asistente en cuatro pasos: conexión, formulario, revisión y publicación; búsqueda por nombre y propietario.
- Preparación y verificación en una sola acción, descarga del formulario para revisión y aprobación separada conservada.
- Opciones de portal, GPS, coordenadas y diagnóstico bajo secciones desplegables; errores visibles junto a la operación.
- Conservación del avance al cambiar de sección; navegación móvil con etiquetas y foco al cambiar de paso.
- Preparación de archivos en tres pasos, columnas en una vista conjunta y comprobación automática.
- Pruebas de navegador para el flujo real de archivos y el flujo Survey123 con portal simulado; descarga ligada al candidato vigente.

## 7.3.0 — cambios locales del 21 de septiembre de 2026

- Aplicar una revisión construye una nueva entrega completa con capas regeneradas, evidencia y sellos, conservando la anterior.
- Pantalla de recuperación: seleccionar entregas verificadas, reconstruir entregas revisadas pendientes y comprobar/reanudar borradores conocidos de ArcGIS.
- Progreso por archivo, cancelación antes del cierre y límite de trabajos pendientes al número de trabajadores.
- Prueba de navegador del flujo revisión/aprobación/entrega y workflow CI de Python, React y wheel.
- Herramientas de instalación Windows, comprobación del wheel en entorno limpio y medición de rendimiento con datos sintéticos.
- Preparación de validación real en staging; requiere configuración y SDK ArcGIS, y no se ha ejecutado contra un portal.

## Correcciones de auditoría incluidas

- Tercera auditoría: reserva SQLite persistente por portal, propietario y release, compartida entre procesos del mismo usuario/equipo; intentos remotos inciertos quedan bloqueados y cada recibo tiene identidad propia.
- Las recetas aprobadas validan su huella al cargar; las históricas sin hash requieren nueva aprobación.
- La API y React vinculan aprobar/aplicar con packet_id y manifest_sha256; guardar decisiones invalida el paquete y las operaciones de revisión se serializan por sesión.
- Los valores anteriores del diff se contrastan con la base verificada; decisiones duplicadas y paquetes de validación antigua se rechazan.
- Recuperación de sesiones con validación de tipos, copia de metadatos dañados y avisos; selección de ejecuciones con cierre y entrega verificados.
- Interfaz web reconstruida con las correcciones de revisión y avisos de recuperación.
- Auditoría profunda: publicación desde una instantánea privada verificada de XLSForm, media, scripts e info; nombres reservados exceptuados solo en la raíz.
- Revisiones con salidas y recibos confirmados juntos en una carpeta por identidad de cola, hashes de resultados y rechazo de reaplicaciones que sobrescribirían evidencia.
- Entrega reconstruida desde el manifiesto actual, sin tablas, fuentes ni capas residuales de otros lotes.
- Reglas con referencias a columnas inexistentes producen hallazgos de esquema; las ERROR bloquean el procesamiento.
- Lectura conserva textos NA/N/A y horas nativas de Excel; nueva firma de caché para regenerar datos de versiones anteriores.
- Mapeos web compartidos resuelven la hoja de cada libro con AUTO.
- Aplicación de revisiones sobre los mismos bytes verificados y aprobados; detección de cambios en snapshot y diff.
- Justificaciones vacías rechazadas al preparar y aplicar; reproponer el mismo paquete conserva su aprobación.
- Artefactos con identidad de fuente en el nombre para evitar colisiones en CLI y procesamiento paralelo.
- Caché con hashes de auditoría, resumen y ambos archivos de linaje; migración automática de SQLite e invalidación de cachés antiguas.
- Política, reglas, catálogo y aplicabilidad de manzana ligados a los metadatos de la salida y recuperados durante la revisión.
- Identificadores textuales preservados en lectura, caché y revisión, incluidos ceros iniciales.
- Origen web del puerto efectivo permitido, manteniendo el rechazo de orígenes ajenos.
- XLSForm reproducible entre horas de guardado distintas, sin perder la aprobación del mismo Release Candidate.
- Cierre explícito de SQLite y Shapefile en las pruebas de Windows; 20 nuevas regresiones.

# V7.2.3 — entrada Shapefile gobernada

- Entrada `.zip` para una capa Shapefile puntual con `.shp/.shx/.dbf/.prj` y `.cpg` opcional.
- CRS obligatorio leído desde `.prj`; transformación trazable a EPSG:9377 sin inferencias ni centroides silenciosos.
- Validación anti-ZIP-bomb, traversal, symlinks, cifrado, colisiones de nombres, componentes incoherentes y geometrías no admitidas.
- Lectura temporal por streaming con límites por componente, registro y campo; el ZIP original nunca se modifica.
- La firma semántica incluye formato, CRS y tipo geométrico para impedir reutilizar recetas espaciales incompatibles.
- React muestra requisitos, capa, geometría, CRS, conteos, advertencias y errores accionables.
- Metadatos y resumen registran hashes de cada componente SHP además del hash del ZIP fuente.
- 61 pruebas automáticas, incluido flujo web completo SHP → preservación → salida SHP.

# V7.2.2 — saneamiento institucional P0

- Entrega definitiva autocontenida con fuentes binarias, rutas portables y atestación fail-closed.
- SHP/DBF UTF-8 seguro con reporte de truncamientos.
- Neutralización de fórmulas en todos los XLSX/CSV derivados.
- Recetas por variante semántica y revisión multiarchivo con identidad compuesta.
- Una bitácora compartida para aprobación, ejecución y verificación.
- Sesiones recuperables, cargas transaccionales con cuotas y defensa de origen local.
- Estados React veraces, Release Candidate ligado a `releaseId` y accesibilidad operativa.
- 51 pruebas automáticas de regresión.

# V7.2.1 — preservación obligatoria de datos fuente

- Nueva interfaz React/Vite conectada mediante una API FastAPI estrictamente local.
- Flujo React completo para carga, agrupación de estructuras, matching automático/manual, preflight y ejecución.
- Módulos React operativos para Survey123, revisiones maker-checker, configuración y gobierno; se eliminaron las vistas de relleno.
- Corridas aisladas por `run_id` e identidad física única por carga para impedir sobrescrituras entre archivos con el mismo nombre.
- Configuración real de trabajadores, reanudación, aprobación obligatoria, política y paquete de reglas.
- Salida definitiva `ENTREGA_FINAL_GINF` con capas SHP punto EPSG:9377, ZIP, diccionario DBF, tablas y evidencia.
- Las filas sin coordenadas se preservan como geometría nula y se reportan; nunca se eliminan silenciosamente durante la exportación espacial.
- La interfaz muestra la carpeta definitiva y permite descargar cada paquete SHP.
- `python main.py` y `survey-ginf-gui` abren React; PySide queda disponible como `survey-ginf-gui-legacy`.
- La preservación deja de ser una opción técnica: todas las recetas, incluidas las antiguas, conservan las columnas originales.
- Cada resultado incluye `datos_originales` con encabezados y valores fuente, además de las columnas `orig__*` junto a los campos estándar.
- Cada archivo de entrada se copia íntegramente a `fuentes_originales/` y se verifica contra el SHA-256 leído en preflight.
- Resumen, manifiesto, metadatos y bitácora registran el estado y la ubicación de la copia preservada.
- Las salidas revisadas mantienen también la hoja `datos_originales`.

# V7.2 — GUI + catálogo integrado

- Rediseño completo de la interfaz de escritorio: sidebar, dashboard, cards, drag & drop, páginas separadas y registro técnico abatible.
- Eliminados los selectores obligatorios de `COMUNA.xlsx` y `barrios.xlsx`.
- Catálogo Medellín embebido y versionado en `territory_catalog_medellin_v1.json`.
- CLI y `project-init` usan el catálogo integrado por defecto; archivos externos quedan como override administrativo opcional.
- Persistencia de preferencias básicas de GUI con `QSettings`.
- Procesos intensivos ejecutados fuera del hilo visual: la ventana permanece responsiva durante inventario, detección, preflight, normalización y operaciones ArcGIS.
- Flujo histórico guiado por estado, acciones contextuales, bloqueo preventivo de pasos inválidos y feedback de progreso.
- Gestor de lote con adición incremental, deduplicación, selección múltiple, eliminación y descarte explícito de formatos incompatibles.
- Análisis de cualquier archivo seleccionado —incluido doble clic— para aprobar todas las estructuras de un lote heterogéneo.
- Verificación/exportación de bitácora y control de revisiones ejecutados también fuera del hilo visual.
- Flujo principal reescrito en lenguaje de tarea: agregar archivos → relacionar columnas → comprobar → crear resultados.
- Editor visual de correspondencias con selectores de columnas, ejemplos de datos, explicación de cada propuesta, estado de confianza y combinación multicolumna para barrio/vereda.
- Opciones de CRS, autoridad, paralelismo y seguridad ocultas bajo “opciones técnicas” para no cargar cognitivamente al usuario nuevo.
- XLSX normalizado a un contenedor OOXML determinístico; releases idénticos conservan el mismo hash aunque se generen en segundos distintos.
- Flujo histórico convertido en asistente de cuatro pantallas con navegación controlada y una sola decisión principal por pantalla.
- Editor maestro-detalle para revisar un campo a la vez; las encuestas se agrupan por estructura y cada correspondencia se reutiliza en todos los archivos equivalentes.
- Mejoras de accesibilidad: navegación por teclado, foco visible, contraseña revelable, etiquetas completas, errores accionables y diseño usable desde 1040 px.
- Encadenamiento asíncrono protegido: el cierre de una tarea no puede borrar referencias de la tarea siguiente.
- Regresión completa actual: 39/39 pruebas PASS; resultados POT/PDL idénticos a V7.1.

# Changelog

## 7.1.0 FINAL — 2026-08-25

- Release ID ahora incorpora XLSForm, `media`, `scripts`, `.info` y reporte de parche; dos candidatos con activos distintos ya no pueden compartir identidad.
- `PATCH_REPORT.json` elimina rutas temporales para hacer el candidato reproducible.
- ZIP de Release Candidate reproducible: orden, timestamp y permisos normalizados.
- Re-preparar un release idéntico reutiliza el candidato y preserva su aprobación; nunca lo borra silenciosamente.
- Verificación fail-closed de archivos no manifestados: una inyección posterior en `scripts/` o `media/` invalida el candidato.
- Idempotencia ArcGIS pasa a fail-closed: si no puede verificarse si el release ya fue publicado, la publicación se aborta.
- Ruta directa `create_standardized_copy()` bloqueada por defecto; el flujo soportado es Release Candidate + control dual.
- `review-apply` legacy requiere break-glass explícito y justificación.
- Publicación sin aprobación requiere `SURVEY_GINF_BREAK_GLASS=I_ACCEPT_UNAPPROVED_PUBLICATION` y justificación >=20 caracteres.
- Aprobación de recetas registra actor y justificación tanto en GUI como CLI.
- Batería ampliada de 15 a 24 pruebas, incluyendo traversal ZIP, inyección post-aprobación, media identity y fail-closed de ArcGIS.
- Auditoría funcional final y matriz de evidencia incluidas.


## 7.0.0 — 2026-08-25

- Control maker-checker para revisión: propuesta inmutable, diff, aprobación separada, aplicación no destructiva y recibo.
- Control maker-checker para Survey123 Release Candidates; publicación normal bloqueada sin aprobación válida.
- Reglas declarativas TOML de proyecto con fingerprint y operadores seguros, sin `eval`.
- `RULEPACK_SCHEMA_ERROR` para reglas ERROR no evaluables.
- Procesamiento paralelo por archivo con ThreadPoolExecutor.
- SQLite WAL, busy timeout y serialización del append criptográfico del ledger.
- Métricas JSON y formato Prometheus.
- Snapshots criptográficos de proyecto + diff.
- Atestación automática de corrida con raíz SHA-256.
- Portfolio scanner Survey123 read-only con preflight masivo READY/BLOCKED/ERROR.
- Recursos de política/reglas/contrato incluidos dentro del wheel.
- CLI desacoplado de PySide6 y ArcGIS mediante dependencias opcionales.
- Reporte ejecutivo V7 con gobernanza, métricas y carga de revisión.
- Wheel instalable y entrypoints `survey-ginf` / `survey-ginf-gui`.

## 6.0.0 — 2026-08-25

- Workspace institucional y `project-doctor`.
- Política de calidad TOML con fingerprint.
- Contrato de datos JSON Schema + validador CLI.
- Linaje por campo.
- Ledger SQLite encadenado SHA-256.
- Cache idempotente y commit atómico.
- Inventario con evidencia explicable y familias de esquema.
- Release Candidate Survey123 antes de mutar ArcGIS.
- Gate de compatibilidad Survey123 2026.
- GlobalID canónico; eliminación de `once(uuid())` y CSV `pulldata()` como dependencias del modelo prospectivo.

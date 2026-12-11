# Auditoría SOLID y seguridad — Survey GINF 7.9.0

Fecha: 24 de septiembre de 2026. Objeto: código local actual, incluidos cambios sin publicar. Estado: auditoría terminada; hallazgos pendientes de corrección. No se modificó el código funcional ni se publicó contenido en GitHub o ArcGIS.

## Dictamen

Hay dos hallazgos prioritarios: lectura fuera de la carpeta de sesión mediante metadatos de un respaldo manipulado en Windows, y ausencia de autenticación/autorización de la API local. También se reprodujeron una restauración parcial y el bloqueo de una expresión regular. La creación de sesiones carece de cuota global. La arquitectura presenta deuda concreta en responsabilidad única, extensibilidad e inversión de dependencias.

La aplicación escucha en `127.0.0.1` por defecto. No se demostró acceso desde Internet, ejecución remota de comandos ni compromiso de una cuenta ArcGIS. La gravedad indicada supone acceso al puerto local o importación de un respaldo no confiable, según cada caso. Las pruebas funcionales anteriores no constituyen una certificación de seguridad.

## Método y evidencia

1. Revisión manual de entradas HTTP, sesión, rutas, restauración, archivos ZIP, registros, reglas personalizadas, ArcGIS y componentes React.
2. Análisis de dependencias y estructura de módulos, siguiendo SOLID sin atribuir fallos a principios para los que no hay evidencia.
3. Pruebas dinámicas con FastAPI TestClient y datos sintéticos en un directorio temporal independiente. No se leyeron archivos privados: la lectura externa comprobada utilizó un marcador creado por el propio script.
4. Expresión regular ejecutada en un subproceso propio con límite de dos segundos; el subproceso fue detenido al superar ese límite. No se ejecutaron cargas de agotamiento masivo.
5. `pip-audit` sobre el entorno Python instalado y `pnpm audit` sobre las dependencias web. La herramienta se ejecutó aislada mediante `uv`; no se actualizaron dependencias de la aplicación.

Evidencias:

- `security_solid_probe_790.py`: reproducciones locales, ejecutable con `.venv\Scripts\python.exe audit/security_solid_probe_790.py` desde la raíz.
- `security-solid-790-results.json`: respuestas y métricas observadas.
- `security-solid-790-snapshot.json`: huellas de los archivos revisados.
- `security-790-python-dependencies.json` y `security-790-node-dependencies.json`: salidas originales de los analizadores.

## Hallazgos priorizados

### SEC-01 — Alta / P1: un respaldo manipulado permite leer fuera de la sesión

**Ubicación:** `survey_ginf/project_workflow.py:68–82` y `survey_ginf/project_extensions.py:125–134`.

**Causa:** `read_events` comprueba hashes y el paquete asociado, pero no exige que `record.id` sea un identificador hexadecimal de 32 caracteres ni que coincida con el directorio del registro. Posteriormente, `version_and_report` construye la ruta de lectura con ese identificador procedente del JSON. En Windows, una ruta absoluta sustituye los segmentos anteriores de `Path`.

**Prueba:** se exportó un proyecto sintético, se cambió el identificador interno de un registro y se recalcularon los hashes del registro y del manifiesto. La restauración respondió 200; la descarga posterior respondió 200 y devolvió el marcador situado fuera de la sesión.

**Alcance demostrado:** lectura de un archivo llamado `responses.bin` en una carpeta externa elegida por el respaldo, siempre que el proceso tenga acceso. No se demostró lectura de cualquier nombre de archivo, escritura externa ni ejecución de código. Requiere importar el respaldo manipulado y solicitar la descarga correspondiente. No es un fallo de extracción `../` del ZIP: el desvío ocurre al reutilizar sus metadatos.

**Corrección:** validar todos los registros con modelos discriminados por tipo; exigir `id == directorio.name`, formato UUID hexadecimal y coincidencia de versión. Resolver la lectura desde el directorio validado del registro, nunca desde una ruta del JSON. Verificar contención de la ruta final dentro de la sesión. Un hash aportado por el propio archivo no acredita confianza o autoría.

**Cierre verificable:** rechazar identificadores absolutos, unidades Windows, barras, contrabarras y discrepancias con el directorio. La misma prueba debe devolver 4xx sin leer el marcador y sin alterar la sesión original.

### SEC-02 — Alta / P1: API local sin autenticación ni autorización por sesión

**Ubicación:** `survey_ginf/web_api.py:272–293`, `465–499`, `833–850`; `survey_ginf/web_app.py:39–42`.

**Causa:** el control Host/Origin restringe ciertos usos desde el navegador, pero no identifica al cliente. Un cliente HTTP nativo puede omitir Origin; `/api/sessions/latest` descubre la sesión y los identificadores no constituyen permisos. No se exige usuario o capacidad de acceso para leer respuestas o crear versiones.

**Prueba:** un segundo cliente, sin credenciales ni cookies del primero, obtuvo la sesión más reciente, descargó las respuestas sintéticas y generó otra versión: 200 en los tres casos.

**Alcance:** afecta a quien pueda contactar el servicio local, incluidos procesos locales sin autorización de la aplicación. Otro usuario del mismo equipo puede ser relevante si comparte acceso al puerto local; no se realizó una prueba entre cuentas de Windows. No equivale a exposición pública: el lanzador normal escucha solo en loopback. Si se publica con un proxy o se cambia el enlace de red, el alcance aumenta.

**Corrección:** capacidad secreta aleatoria por ejecución entregada por el lanzador, sin endpoint público que revele esa capacidad; exigirla en las rutas sensibles. Para uso compartido, identidad autenticada y permisos por sesión/proyecto, con separación real entre preparar y aprobar. Mantener Host/Origin y CSRF como controles complementarios. El nombre escrito del revisor no debe convertirse en una identidad autenticada.

**Cierre verificable:** cliente sin credencial recibe 401/403 incluso si conoce el identificador; un usuario distinto no obtiene la sesión más reciente, datos, cambios ni decisiones ajenas. Comprobar también variantes sin Origin.

### SEC-03 — Media / P2: restauración no transaccional y sesión parcial seleccionable

**Ubicación:** `survey_ginf/project_extensions.py:97–121`, `261–282`.

**Causa:** la validación del manifiesto no detecta colisiones archivo/directorio entre rutas. Se registra la sesión antes de escribir todos sus archivos y no se revierte el registro al fallar.

**Prueba:** un respaldo pequeño con dos rutas que colisionan pasó la inspección, respondió 500 durante la restauración, dejó una sesión adicional y esa sesión parcial quedó como la más reciente. La sesión original permaneció intacta.

**Impacto:** recuperación incompleta, confusión al reabrir la aplicación y acumulación de sesiones dañadas. Es un fallo de integridad y disponibilidad; no se observó sobrescritura de la sesión original.

**Corrección:** prevalidar jerarquía de rutas y estructura interna; restaurar en un área temporal no visible para SessionStore; comprobar todos los archivos y registrar la sesión solo después de completar una promoción atómica. Los fallos deben limpiar únicamente el área temporal creada por esa operación.

**Cierre verificable:** respaldo incompatible devuelve 422 y no cambia el número de sesiones ni la sesión más reciente. Simular también fallo de disco y metadatos inválidos.

### SEC-04 — Media / P2: reglas regex sin límite de ejecución

**Ubicación:** `survey_ginf/custom_rules.py:123–125`.

**Causa:** patrones configurables pasan directamente a `re.compile` y al recorrido de pandas sin tiempo máximo ni motor de complejidad acotada.

**Prueba:** una entrada sintética de 31 caracteres con un patrón de cuantificadores anidados superó dos segundos; el patrón de control terminó en aproximadamente 0,004 segundos, una vez cargadas las dependencias. Se detuvo el proceso de prueba sin afectar al servidor.

**Precondición:** cargar/configurar un rulepack problemático; un archivo normal de respuestas no crea por sí solo el patrón. Puede ser accidental o proceder de una configuración no confiable.

**Corrección:** motor de expresiones compatible con límites verificables, o evaluación en proceso aislado con tiempo y recursos acotados; límites de longitud y complejidad como defensa adicional. Un thread con timeout no garantiza interrumpir una operación regex que sigue ejecutándose.

**Cierre verificable:** patrón patológico termina con un error controlado dentro del presupuesto; las demás operaciones siguen disponibles.

### SEC-05 — Media / P2: falta de cuotas globales y retención

**Ubicación:** `survey_ginf/web_api.py:272–280`, `546–549`, `survey_ginf/project_workflow.py:86–103` y `survey_ginf/project_progress.py:54–60`.

**Observación:** existen límites por archivo y por lote, pero no un límite global de sesiones, versiones, historial o eventos. Los importadores multipart reciben archivos antes de ejecutar algunas de las comprobaciones de tamaño de los manejadores. Algunas validaciones síncronas se ejecutan dentro de rutas async.

**Prueba acotada:** 20 solicitudes consecutivas crearon 20 sesiones sin rechazo. No se llenó el disco ni se midió la capacidad máxima; la ausencia de cuota se comprobó además en el código.

**Corrección:** cuotas por ejecución/usuario y espacio total, límite de cuerpo en el límite ASGI, concurrencia controlada, retención explícita y trabajos pesados fuera del bucle de eventos. No borrar históricos automáticamente sin una política definida.

**Cierre verificable:** exceder una cuota pequeña de prueba devuelve 413/429 antes de crear archivos; solicitudes concurrentes no la evaden y `/api/health` mantiene respuesta.

### DEP-01 — Media: aviso conocido en la herramienta pip del entorno

`pip-audit` examinó 44 distribuciones; omitió `survey-ginf` porque está instalado en modo editable, cuyo código se revisó manualmente. Encontró `pip 26.1.2` afectado por **CVE-2026-13346 / PYSEC-2026-3721**, corregido en 26.2. El resultado contiene dos entradas del mismo identificador: corresponde a un solo aviso único, no a dos vulnerabilidades independientes.

El aviso requiere un índice de paquetes malicioso y afecta al proceso de descarga/instalación; no demuestra una vulnerabilidad en una ruta HTTP de Survey GINF. Priorizar actualización de la herramienta y procedencia de índices. Fuente primaria: [registro PyPA](https://raw.githubusercontent.com/pypa/advisory-database/main/vulns/pip/PYSEC-2026-3721.yaml).

`pnpm audit` informó cero avisos conocidos en 68 dependencias totales del árbol examinado. El resto de distribuciones Python examinadas no presentó avisos en esa consulta. Esto no descarta fallos propios, dependencias opcionales no instaladas o avisos aún desconocidos. ArcGIS y PySide6 no quedaron cubiertos como entornos instalados completos.

## Riesgos adicionales que requieren validación específica

- **Portal ArcGIS:** `arcgis_service.py:64–78` y `web_api.py:1174–1185` aceptan el destino proporcionado sin política local de HTTPS/hosts. Hay riesgo de solicitudes hacia destinos no previstos o envío de credenciales a un portal incorrecto. El SDK real no está instalado en este entorno; no se realizó ninguna solicitud a redes internas o portales de terceros y no se afirma exfiltración demostrada. Definir portales permitidos y comprobar redirecciones y TLS.
- **ZIP online y paquetes restaurados:** `_extract_source` comprueba contención de rutas, pero no aplica las cuotas de expansión y número de entradas de `safe_archive`; `resolve` también lee directamente paquetes provenientes de restauraciones. Posible agotamiento por archivos comprimidos. No se ejecutó una bomba ZIP. Unificar la política de lectura segura, también para ZIP anidados.
- **Diagnóstico de incidentes:** `application_error` genera un identificador sin registrar allí la excepción y su correlación. El cliente recibe un mensaje prudente, pero falta una evidencia de diagnóstico persistente en ese manejador. Registrar internamente con redacción de datos sensibles.
- **Procedencia de evidencias:** hashes almacenados junto con el contenido permiten detectar corrupción accidental, pero no falsificación por quien puede reemplazar ambos. No tratar un respaldo importado como prueba de autoría o autorización; mostrar la procedencia y exigir revisión según el modelo de confianza.

## Evaluación SOLID

| Principio | Resultado sustentado | Evidencia y efecto | Refactorización propuesta |
|---|---|---|---|
| S — Responsabilidad única | Incumplimiento relevante | `web_api.py` tiene 1.587 líneas, 55 rutas y `create_api` abarca 1.120 líneas; mezcla HTTP, sesión, disco, lotes, ArcGIS y aprobación. `project_extensions.py` reúne correcciones, relaciones, comparaciones y respaldos. El problema son sus distintas razones de cambio, no solo el tamaño. | Separar routers de servicios de aplicación y repositorios. Extraer primero rutas/identificadores seguros y restauración transaccional. |
| O — Abierto/cerrado | Extensión costosa | Nuevos tipos de evento obligan a modificar lectura, resumen, decisiones y presentación; `summary` distingue tipos mediante condiciones y comparte conocimiento con el frontend. | Modelos de evento discriminados y políticas explícitas por tipo; mantener una regla central de vigencia de aceptación. No introducir plugins ejecutables desde archivos de usuario. |
| L — Sustitución de Liskov | Sin infracción demostrada | No se identificó una jerarquía polimórfica cuyo reemplazo rompa pre/postcondiciones. Ausencia de interfaces no demuestra por sí sola una infracción de L. | Pruebas de contrato al introducir repositorios y servicios intercambiables. |
| I — Segregación de interfaces | Deuda de acoplamiento, no fallo contractual probado | `SessionState` entrega a consumidores estado de lotes, credenciales ArcGIS, rutas, recetas, decisiones y locks, aunque muchos solo usan almacenamiento. | Contratos pequeños para sesiones, versiones, eventos y portal; evitar una interfaz universal de gestión. |
| D — Inversión de dependencias | Incumplimiento relevante | La composición crea dependencias concretas dentro de `create_api`; módulos de rutas importan persistencia desde otro módulo de rutas (`project_workflow`). Reglas de negocio acceden directamente al sistema de archivos. | Inyectar repositorios y servicios definidos por contratos; mantener adaptadores de disco/ArcGIS en infraestructura y la composición en el arranque. |

La discrepancia de validación de identificadores es un ejemplo práctico: la descarga de evidencias del diseñador exige un identificador hexadecimal y coincidencia con el directorio, mientras que la lectura de respuestas restauradas no impone el mismo contrato. SOLID ayuda a centralizar esa responsabilidad, pero por sí solo no reemplaza autenticación, validación de entradas o pruebas de seguridad.

## Controles positivos comprobados

- Inicio por defecto en loopback; Origin no permitido devuelve 403 y Host no permitido devuelve 400.
- CSP y cabecera `nosniff` presentes. No se identificó uso directo de `dangerouslySetInnerHTML` en los componentes propios revisados.
- `safe_archive` rechaza diversas rutas peligrosas, duplicados y enlaces, y acota tamaño expandido en los flujos que lo invocan.
- Correcciones de respuestas escriben textos literales en XLSX, conservan originales y requieren coincidencia del valor anterior.
- Persistencia de borradores con revisión optimista; decisiones ligadas a la versión y a los registros pertinentes.

Estos controles no neutralizan las rutas alternativas identificadas en los hallazgos.

## Orden de remediación y criterios de entrega

1. SEC-01: contrato de identificadores y contención de lectura; añadir regresión Windows de respaldo manipulado.
2. SEC-02: autenticación local y autorización, conservando funcionamiento del lanzador y recuperación legítima.
3. SEC-03: restauración transaccional y validación estructural antes de registrar sesiones.
4. SEC-04/05: presupuestos de regex, cuotas y concurrencia; corregir rutas ZIP alternativas.
5. Actualizar pip y automatizar análisis de dependencias; separar responsabilidades SOLID de manera incremental, manteniendo pruebas funcionales y de contrato.

La entrega corregida debería exigir que estas reproducciones de ataque ya no logren el comportamiento vulnerable, además de las pruebas funcionales habituales. No es necesario reescribir todo el proyecto ni convertirlo en microservicios.

La clasificación de acceso y consumo de recursos se contrasta con [OWASP API1:2023](https://api-security.owasp.org/editions/2023/en/0xa1-broken-object-level-authorization/) y [OWASP API4:2023](https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/). La auditoría no incluye pentest externo, ingeniería social, revisión histórica exhaustiva de secretos, infraestructura institucional ni certificación de cumplimiento.

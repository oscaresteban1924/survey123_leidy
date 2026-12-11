# Survey GINF 7.33.0 — plantillas distritales integradas

Los diccionarios se generan en el Excel oficial FO-GINF-041 V2, conservando sus hojas, instructivo y listas. El informe identifica celdas pendientes de revisión; usar el formato oficial no acredita aprobación institucional. Consulte [la guía del diccionario](docs/DICCIONARIO_OFICIAL.md).

Crear encuesta y Crear preforma usan la plantilla oficial con pin, cálculos nativos X/Y sin scripts, hora final nativa y tratamiento rural sin manzana. Adaptar permite agregar solo los campos faltantes en rosado. Consulte [la guía de uso y migración](docs/PLANTILLAS_7_28.md).


La versión 7.27.1 corrige las advertencias incompatibles detectadas en Connect 3.24.31. Consulte [la validación real y sus pendientes](docs/VALIDACION_CONNECT_7_27.md).

En 7.27, Crear encuesta amplía los formatos, reglas, adjuntos, códigos propios, listas compartidas y tablas. Consulte [la guía de opciones y límites](docs/CREADOR_7_27.md). La vista previa es orientativa y la validación final requiere Survey123.

Desde 7.20.0, el expediente distrital es un control obligatorio de generación y descarga para formularios, entregas y evidencias. Consulte [cobertura y funcionamiento](docs/ESTANDAR_OBLIGATORIO_7_20.md).

La versión 7.19.0 incorpora un expediente distrital: GeoPackage punto EPSG:9377, diccionario técnico, XML borrador, controles de calidad y guía de revisión. Funciona sin ArcPy. Consulte [alcance y validación](docs/ENTREGA_DISTRITAL_7_19.md). La creación de estos archivos no acredita cumplimiento ni aprobación institucional.

La versión 7.4 añade **Crear nueva encuesta**: proyecto, captura, editor de preguntas, vista previa, requisitos y paquete piloto recuperable. Incluye controles prospectivos obligatorios y una separación explícita entre revisión del diseño y validación real. Consulte [el recorrido de creación y sus límites](docs/CREAR_ENCUESTAS_7_4.md).

La pantalla inicial también permite **Adaptar Survey123**. El asistente guía por conexión, elección del formulario,
revisión y publicación, con opciones avanzadas desplegables y descarga del XLSForm preparado.
El avance se conserva al cambiar de sección durante la sesión de la interfaz.
Consulte [el recorrido de usuario](docs/EXPERIENCIA_7_3_1.md).

> **Estado:** V7.3.0 genera una entrega independiente al aplicar revisiones aprobadas, permite recuperar entregas y borradores conocidos, y muestra progreso y cancelación entre archivos. Conserva la entrada/salida Shapefile y el catálogo territorial embebido. La integración real con ArcGIS en staging permanece pendiente; las pruebas locales usan servicios simulados.

El paquete Windows actualizado se genera con `python scripts/build_release.py`, después de `pnpm --dir web build`.
El instalador Windows incluye el conector ArcGIS y requiere Python 3.13 de 64 bits; no requiere ArcPy. Su instalación limpia, incluido el conector, se comprueba con `python scripts/smoke_wheel.py --arcgis` usando Python 3.13. Consulte [validación y operación 7.3.0](docs/OPERACION_7_3.md).


Plataforma Python para **inventariar, normalizar, gobernar, revisar y migrar encuestas Survey123** al modelo mínimo del capítulo 10.4 de `DE-GINF-018 – Estándares básicos para el manejo de información geográfica de la Alcaldía de Medellín, V4`.

V7.2 está diseñada para un escenario institucional: decenas de encuestas históricas con estructuras distintas, decisiones humanas que deben quedar justificadas y Survey123 que no deben modificarse o publicarse sin una barrera de control verificable.

## Principio V7.2

La automatización propone y ejecuta transformaciones demostrables; **no autoaprueba decisiones**. Una salida puede contener datos recuperados, derivados, brechas históricas y excepciones. V7 mantiene esas categorías separadas y agrega control de cambio maker-checker para revisión y publicación.


## Interfaz React V7.2.3

La aplicación abre una interfaz React en `127.0.0.1`; no publica archivos ni datos en internet. La navegación completa incluye **unificación**, **copia gobernada de Survey123**, **revisiones maker-checker** y **ajustes/evidencia**. El match automático siempre puede corregirse manualmente y combinar varias columnas para barrio/vereda. Survey123 implementa conexión, portafolio, preflight, Release Candidate, verificación, aprobación y publicación de una copia nueva.

Cada sesión guarda cada corrida en un directorio aislado `resultados_web/<sesión>/resultados/ejecuciones/<run_id>`. La preservación es obligatoria: columnas `orig__*`, hoja `datos_originales` y copia binaria SHA-256 en `fuentes_originales/`. Las fuentes con nombres visibles repetidos reciben una identidad física única para impedir colisiones y sobrescrituras.

### Entrada Shapefile

La interfaz y el motor aceptan paquetes `.zip` con **una sola capa puntual** (`Point`, `PointM` o `PointZ`). El paquete debe contener `.shp`, `.shx`, `.dbf` y `.prj` con el mismo nombre base; `.cpg` es opcional. El CRS se demuestra desde el `.prj` y se transforma explícitamente a EPSG:9377. No se calculan centroides ni se infiere un CRS ausente.

Antes de incorporar un ZIP se validan traversal, enlaces simbólicos, cifrado, miembros duplicados, métodos y relación de compresión, tamaños expandidos, coherencia SHP/SHX/DBF, codificación, geometría, campos, registros eliminados y CRS. El lector materializa únicamente los componentes autorizados en un temporal seguro; nunca ejecuta `extractall` ni carga el ZIP completo en memoria.

### Salida definitiva

La salida que debe entregarse es la carpeta `ENTREGA_FINAL_GINF/` de la corrida. Contiene:

- `CAPAS_SHP/`: una capa punto por archivo, en **EPSG:9377**, sus componentes `.shp/.shx/.dbf/.prj/.cpg`, diccionario de campos y un ZIP descargable.
- `TABLAS_XLSX/`: libro auditable con datos estándar, datos originales, auditoría y metadatos.
- `FUENTES_ORIGINALES/`: copia binaria exacta de cada fuente, verificada contra su SHA-256.
- `EVIDENCIA/`: manifiesto, resumen, bitácora y reporte ejecutivo.
- `INDICE_ENTREGA_GINF.json` y `.csv`: relación inequívoca entre fuente, tabla, capa, conteo de geometrías y registros sin geometría.
- `ATTESTATION_GINF.json`: sello portable que detecta archivos borrados, modificados o agregados después del cierre.

Una fila sin coordenadas válidas **no se elimina** para fabricar una capa aparentemente completa: se conserva como geometría nula y se contabiliza en el índice.

### Catálogo territorial integrado

El uso normal **no requiere seleccionar archivos territoriales**. V7.2 incluye `survey_ginf/resources/territory_catalog_medellin_v1.json`, generado a partir de los archivos de referencia suministrados para esta solución.

- 21 comunas/corregimientos con nombre oficial.
- 332 barrios/veredas.
- Huella funcional del catálogo: `63e9a92592b85af86cf4`.
- La huella coincide exactamente con la obtenida al cargar externamente `COMUNA(1).xlsx` + `barrios(1).xlsx`.
- Los parámetros `--comunas` y `--barrios` continúan existiendo únicamente como **override administrativo opcional**.

Esto significa que comandos como el siguiente ya funcionan sin referencias territoriales externas:

```powershell
survey-ginf inventory --out salida encuesta1.xlsx encuesta2.xlsx
survey-ginf normalize --out salida --workers 4 encuesta1.xlsx encuesta2.xlsx
```

## Modelo mínimo

| Campo | Regla V7 |
|---|---|
| `id_enc` | Históricos: ID/GlobalID real; si falta, UUID5 determinístico por contenido. Prospectivo: GlobalID canónico; `id_enc=uuid()` auxiliar. |
| `cod_com` | Código exacto del catálogo oficial. |
| `cod_bar` | Código exacto del catálogo oficial barrio/vereda, contextualizado por comuna/corregimiento. |
| `longitud`, `latitud` | WGS84 / EPSG:4326, seis decimales. |
| `coord_x`, `coord_y` | MAGNA-SIRGAS 2018 / Origen-Nacional, EPSG:9377. |
| `fecha` | `AAAA/MM/DD`. |
| `hr_inicio`, `hr_fin` | Hora 24 h; no se fabrican desde CreationDate/EditDate. |
| `disposit` | Evidencia automática compatible con el perfil Mobile/Web/Hybrid. |
| `cod_manz` | Cuando aplique. |
| `observ` | Atributo presente; una observación vacía puede ser válida. |

`No disponible` es una **sentinela de brecha histórica**, nunca una declaración de conformidad.

## Qué lleva V7 al siguiente nivel

### Control de cambio maker-checker

Las correcciones humanas siguen `proponer → congelar diff → aprobar → aplicar`. El paquete de revisión contiene el XLSX exacto, `REVIEW_DIFF.csv`, manifiesto y hashes. Por defecto el aprobador debe ser distinto del proponente. Aplicar una decisión produce un nuevo artefacto `_REVISADO`; la salida base no se sobrescribe.

La misma idea se aplica a Survey123: `preflight → Release Candidate → verificar → aprobar → publicar`. `SurveyManager.create()` no se alcanza sin una aprobación válida. El modo break-glass exige una variable de entorno explícita y una justificación documentada; la ruta directa heredada está bloqueada por defecto.

> La identidad maker-checker local es autodeclarada. Sirve como control técnico y trazabilidad, pero no sustituye autenticación corporativa ni firma digital certificada.

### Reglas declarativas sin modificar código

`config/custom_rules_v7.toml` permite añadir controles de proyecto con operadores seguros (`required`, `regex`, `range`, `allowed_values`, `equals_field`, `not_equals_field`). No usa `eval`. Una regla `ERROR` escala el registro a revisión; una regla `ERROR` mal configurada que no pueda evaluarse bloquea el archivo con `RULEPACK_SCHEMA_ERROR`.

### Procesamiento paralelo, atómico y reanudable

`normalize --workers N` procesa archivos en paralelo dentro de un único proceso. SQLite usa WAL/busy timeout y el append criptográfico del ledger se serializa para conservar una sola historia. La caché reutiliza un artefacto únicamente si coinciden fuente, receta, catálogo, política, reglas, contrato y versión, y si el SHA-256 del archivo sigue intacto.

### Snapshots y atestación

`project-freeze` congela una fotografía criptográfica del proyecto y `project-diff` compara dos snapshots. Al cerrar una corrida, `ATTESTATION_GINF.json` sella manifiesto, métricas, bitácora, reporte y artefactos derivados en una raíz SHA-256 verificable con `attest-verify`.

### Portfolio Survey123

`portfolio-scan` inventaría los Surveys accesibles y ejecuta preflight **sin mutaciones**. Produce `PORTAFOLIO_SURVEY123_GINF.csv/json` con READY/BLOCKED/ERROR, incompatibilidades 2026, opciones territoriales sin código y advertencias. El diagnóstico puede hacerse en lote; la publicación continúa siendo por Release Candidate aprobado.

### Contrato portable

`config/data_contract_v7.json` permite validar un dataset aunque haya sido producido por otro ETL:

```powershell
survey-ginf contract-validate --file encuesta_GINF.xlsx
```

## Instalación recomendada

```powershell
conda create -n survey-ginf python=3.13 -y
conda activate survey-ginf
pip install -e .
```

Solo CLI/núcleo usa las dependencias base. Para la interfaz React:

```powershell
pip install -e ".[web]"
```

Para ArcGIS:

```powershell
conda install -c esri arcgis=2.4.3 -y
```

O, cuando el entorno lo soporte:

```powershell
pip install -e ".[arcgis]"
```

Comandos disponibles:

```powershell
survey-ginf --help
survey-ginf inventory ...
survey-ginf preflight ...
survey-ginf approve-recipe ...
survey-ginf normalize --workers 4 ...
survey-ginf review-propose ...
survey-ginf review-approve ...
survey-ginf review-apply-packet ...
survey-ginf project-freeze ...
survey-ginf project-diff ...
survey-ginf portfolio-scan ...
survey-ginf release-prepare ...
survey-ginf release-approve ...
survey-ginf release-publish ...
survey-ginf attest-verify --out SALIDA
```

La interfaz React se inicia con `python main.py` o `survey-ginf-gui`. La interfaz PySide anterior permanece disponible temporalmente con `survey-ginf-gui-legacy`.

## Salidas de un lote

Por archivo: dataset GINF, auditoría CSV, resumen JSON y linaje CSV/JSON. Por lote: resumen, manifiesto, cola de revisión, métricas JSON/Prometheus, reporte HTML, bitácora JSONL y atestación. El inventario añade matriz de equivalencias, evidencia explicable y familias de esquema.

## Seguridad y límites

- fuentes y Survey origen son de solo lectura;
- no se almacenan tokens ni contraseñas en logs;
- CLI no acepta contraseña ArcGIS como argumento;
- extracción de paquetes Survey123 valida path traversal;
- geometrías no puntuales no se convierten silenciosamente a geopoint;
- CRS proyectados ambiguos se bloquean, no se asumen como EPSG:9377;
- códigos territoriales nunca se inventan ni se rellenan con ceros;
- la atestación SHA-256 detecta alteración técnica, pero no es una firma digital certificada;
- el paralelismo V7 es por threads dentro de un proceso; no pretende coordinación multi-proceso distribuida.

## Casos de estudio incluidos en la validación

Con los catálogos aportados y los dos casos reales, V7 conserva la interpretación validada anteriormente: POT 1.341 registros (1.203 estandarizados con brecha histórica, 138 revisión) y PDL 694 (682 con brecha, 12 revisión). La cola consolidada contiene 150 registros y la segunda corrida reutiliza ambos resultados por caché sin cambiar sus SHA-256.


## Auditoría de regresión V7.2

Consulte `AUDITORIA_FUNCIONAL_FINAL_V7_1.md` y `MATRIZ_AUDITORIA_FUNCIONAL_V7_1.csv`. Resultado actual: 39/39 pruebas automáticas PASS, incluidas las regresiones de nombres duplicados y SHP con geometría nula, y `SELFTEST_V7_2_OK`. La regresión con catálogo integrado conserva exactamente POT 1.203/138 y PDL 682/12.


## Continuar, comprobar y respaldar encuestas (7.8)

En **Adaptar un archivo XLSForm**, el avance se guarda automáticamente después de editar. Espere «Avance guardado» antes de cerrar o use **Guardar avance ahora**. Para retomarlo, abra **Continuar una adaptación guardada**. Se conservan textos, reglas, responsable, paso de revisión y referencia a la copia generada. Ante cambios simultáneos se bloquea la sobrescritura; puede descargar los cambios pendientes antes de recargar. Las revisiones anteriores permiten recuperar un archivo de avance dañado.

En la **Ficha de versión**, cargue respuestas y abra **Corregir respuestas y guardar una copia**. La tabla tiene páginas de 25 registros. Cada corrección conserva el valor anterior, el valor nuevo, responsable y motivo. La copia XLSX mantiene como texto los valores que comienzan con signos de fórmula; el archivo original permanece intacto. La aplicación vuelve a comprobar esa copia y deja pendiente una nueva decisión institucional.

Si existen repeticiones, adjunte una tabla CSV/XLSX por repetición y confirme las tres columnas de vínculo. Se detectan identificadores vacíos o duplicados, principales ausentes o ambiguos y discrepancias en cantidades fijas o tomadas de un campo principal. También se admiten tablas vacías con encabezados y repeticiones anidadas. Esta comprobación es relacional: no ejecuta el motor Survey123 ni valida todas las expresiones o respuestas internas de cada repetición. Las condiciones que no puede interpretar quedan pendientes.

**Qué cambió y qué pruebas debe repetir** compara la versión con su origen. El inicio permite descargar el **Respaldo de encuestas** y restaurarlo en una sesión nueva conservando la anterior. Incluye adaptaciones, pilotos, archivos de apoyo, borradores, biblioteca, respuestas, historial y evidencias. Excluye credenciales ArcGIS y lotes de unificación. Máximo: 200 MB y 2999 archivos; cada archivo se verifica mediante SHA-256. Esto comprueba integridad, no acredita la identidad del autor ni sustituye una firma institucional.

Estas funciones trabajan sin ArcPy. La prueba real en Survey123 y la aprobación del responsable institucional siguen siendo necesarias; la aplicación no certifica por sí sola el cumplimiento distrital.


## Trabajo guiado por encuesta (7.9)

Abra una ficha y use **Continuar con el siguiente paso**. La ficha separa resumen, respuestas y errores, pruebas y requisitos, revisión institucional e historial. Las versiones anteriores se agrupan bajo su proyecto. El inicio también ofrece acceso directo a las adaptaciones guardadas.

Al adaptar, seleccione qué necesita cambiar; las otras tareas quedan ocultas y sus modificaciones se conservan. En las respuestas, **Corregir fila…** abre la celda correspondiente, incluso en páginas posteriores o archivos con filas vacías.

La sección de pruebas genera casos de obligatoriedad, condiciones, límites y repeticiones a partir del XLSForm. Deben ejecutarse en Survey123; el registro conserva una declaración y una referencia de evidencia, no ejecuta el motor ni verifica la captura. Los requisitos configurados guardan fuente, versión, apartado, responsable y aplicabilidad. Un requisito aplicable sin evidencia o una prueba con correcciones pendientes bloquean la aceptación. Registrar nueva evidencia o cambiar un requisito obliga a renovar la decisión. Los requisitos añadidos son declarados por el responsable; su fuente y vigencia necesitan revisión institucional.

El protocolo `docs/PRUEBA_USABILIDAD_7_9.md` está listo para aplicar con participantes. Los recorridos Playwright no sustituyen la observación de personas utilizando la aplicación.


### Seguridad local (7.10.0)

Abra la aplicación desde el lanzador. Cada arranque genera una clave temporal que el navegador recibe en el fragmento de la dirección, retira de la barra y conserva únicamente en la pestaña. Las solicitudes y descargas de datos exigen esa clave. Tras reiniciar el servidor, vuelva a abrir desde el lanzador. No copie ni comparta la dirección inicial con la clave. Esto protege el acceso al servicio local; no autentica la identidad institucional de quien declara una revisión.

Límites de admisión: 100 sesiones, 1000 registros por versión, 4 solicitudes activas y hasta 16 en espera durante 10 segundos, 210 MB por solicitud y bloqueo de nuevas escrituras cuando el espacio alcanza 2 GB o 20000 archivos. Las operaciones ya admitidas pueden superar el umbral de almacenamiento; no es una cuota del sistema de archivos. Los datos no se eliminan automáticamente. Respalde y gestione el almacenamiento antes de reanudar. Las reglas regulares tienen límites de longitud y tiempo y fallan explícitamente si no pueden evaluarse.

Los respaldos se verifican y preparan en una carpeta temporal antes de registrarse como sesión. Los hashes detectan alteraciones, pero no certifican autoría. La conexión ArcGIS exige HTTPS. Se admiten www.arcgis.com y los subdominios de maps.arcgis.com; para Enterprise, el administrador configura dominios exactos de confianza separados por comas en SURVEY_GINF_PORTAL_HOSTS antes de iniciar. La lista controla el destino inicial, no las redirecciones internas del SDK.


### Interfaz 7.11.0

La pantalla de inicio prioriza adaptar formularios Survey123 y explica el recorrido antes de comenzar. Puede buscar las adaptaciones guardadas, retomar su trabajo y abrir las herramientas de respaldo cuando las necesite. En móvil, las secciones conservan sus etiquetas visibles. Los avisos de error permanecen hasta cerrarlos; los errores al consultar proyectos ofrecen una acción de reintento y no se presentan como una lista vacía.


### Espacio de trabajo 7.12.0

Al iniciar, use **Seleccionar archivo** para abrir directamente un XLSForm o proyecto ZIP en el editor, o **Conectar ArcGIS** para consultar su portal. El trabajo guardado se busca y continúa desde una lista. Las secciones **Pruebas y revisión** y **Respaldo** reúnen las tareas posteriores. En pantallas pequeñas, abra **Menú** para cambiar de módulo.


### Estudio de formularios 7.13.0

El editor separa preguntas, opciones, condiciones e información del proyecto. Cada tarjeta muestra el original y permite restablecer ese campo. En escritorio, **Así se leerá** acompaña la redacción sin simular el motor de Survey123. La revisión final presenta los cambios y el responsable antes de crear la copia.

**Guía de uso**, disponible en la barra superior, incluye ocho artículos con búsqueda, pasos, ejemplos y términos. La ayuda contextual del editor abre el artículo correspondiente y conserva el avance. Documentación completa: [Guía de usuario](docs/GUIA_USUARIO.md) y [Sistema de diseño y criterios de aceptación](docs/SISTEMA_DISENO.md).


### Constructor 7.14.0

Límites de longitud y selección múltiple, mensajes de validación en el XLSForm, comprobación de respuestas de ejemplo y protección del orden y eliminación de preguntas con dependencias. Consulte [Controles del constructor y alcance actual](docs/CREACION_ROBUSTA.md).


### Vista previa del constructor 7.15.0

La vista previa se muestra junto al editor desde el paso Proyecto en escritorio. En móvil, los botones **Editar formulario** y **Vista previa del formulario** alternan las vistas sin perder respuestas de ejemplo. Está disponible en los cuatro pasos, muestra condiciones, ayudas y obligatoriedad y permite comprobar respuestas. Representa el diseño de forma orientativa; GPS, fotografías y envío real se prueban en Survey123.


### Módulos y correspondencia 7.16.0

Agregue módulos y elija elementos desde una paleta. Se exportan grupos reales, notas, texto corto/largo, opciones, números, fechas, horas y fotografías. La generación compara el XLSForm terminado con el diseño y bloquea el paquete si difiere. Incluye correspondencia.json. Esto no certifica igualdad visual ni ejecución en Survey123. Consulte [Uso, alcance y aceptación](docs/MODULOS_Y_CORRESPONDENCIA.md).

### Constructor Connect 7.17.0

Catálogo por categorías con búsqueda, preguntas multimedia y geográficas, clasificación, deslizador, listas CSV empaquetadas, campos automáticos, cálculos y propiedades avanzadas. Los módulos admiten registros repetidos con vista previa de respuestas independientes. La exportación verifica estructura, propiedades y recursos del diseño. Consulte [Constructor Connect](docs/CONSTRUCTOR_CONNECT.md) para instrucciones y límites; no se declara equivalencia completa con Connect.

### Constructor Connect 7.18.0

Añade grupos y repeticiones anidados, cantidades por expresión, páginas, traducciones, listas dependientes, servicios ArcGIS y archivos de apoyo. La vista previa conserva respuestas por registro y filtra las opciones. La exportación comprueba estas configuraciones y los archivos incluidos. Consulte [la guía del constructor](docs/CONSTRUCTOR_CONNECT.md) para pasos, límites y diferencias entre destinos.

### Adaptar un formulario de ArcGIS

Conecte su cuenta, seleccione el formulario y pulse **Continuar con este formulario → Abrir en el editor**. La aplicación descarga una copia del proyecto (hasta 25 MB) y conserva el original en ArcGIS. El proyecto debe contener un XLSForm .xlsx editable; los formularios que solo contienen la definición del diseñador web necesitan obtener primero un XLSForm mediante Survey123 Connect.

En el editor puede cambiar textos y ayudas, etiquetas de opciones y reglas guiadas. Puede activar **Agregar únicamente los campos distritales que faltan**. Revise la comparación y descargue el ZIP con la copia, archivos de apoyo, registro de cambios y expediente distrital. El avance se guarda en la sesión; las adaptaciones guardadas se recuperan desde el editor local. No se requiere configurar precisión GPS ni aprobar una publicación para editar. Las modificaciones de estructura y cálculos avanzados se continúan en Survey123 Connect.

**Preparar una copia distrital para publicar en ArcGIS** es un recorrido independiente: aplica su configuración al original seleccionado, no a las modificaciones del editor. La copia editada se descarga para revisar y publicar desde Connect. Ambos recorridos requieren comprobar el resultado antes de utilizarlo en campo; la aplicación no certifica aprobación institucional.

### Revisar fuentes antes de unificar

En **Unificar archivos → Revisar calidad de las fuentes** se muestran conteos de registros, columnas comunes y distintas, archivos binariamente idénticos, filas repetidas dentro de cada fuente, identificadores sugeridos ausentes o repetidos y columnas vacías. El diagnóstico examina hasta las primeras 50.000 filas por fuente; si supera ese límite, indica que los hallazgos corresponden a una muestra. El número total de registros procede de la tabla leída completa. La vista previa muestra hasta cinco filas y doce columnas, abreviando textos a 200 caracteres sin modificar los datos.

Los identificadores son sugerencias de detección: confírmelos en Revisar columnas. Los registros repetidos nunca se eliminan automáticamente y no se comparan entre encuestas. Compartir un ID en tablas de repeticiones puede ser legítimo. Los libros de varias hojas muestran la elegida por el lector; para procesar otras hojas, cárguelas como fuentes independientes. La entrega mantiene tablas y capas separadas por fuente y no reconstruye automáticamente relaciones de Survey123.

Use **Buscar archivos del lote**, seleccione fuentes visibles y confirme su retiro. La selección se conserva entre búsquedas. Si falla un retiro masivo, se informa cuántos archivos se retiraron y se actualiza el lote con los restantes. Retirar una fuente solo elimina su copia de la sesión, no el archivo del equipo ni los registros de ArcGIS. Añadir o retirar fuentes invalida el diagnóstico para evitar presentar resultados antiguos. En la comprobación final, revise también los avisos de las fuentes que superaron la validación técnica.

### Unificar realmente en una sola tabla (7.33)

1. Agregue los archivos o las respuestas de Survey123 y pulse **Unificar en una sola tabla**.
2. Seleccione las hojas que contienen los registros que desea reunir. Confirme que representan la misma entidad (visitas con visitas, personas con personas). Puede elegir varias hojas de un libro.
3. Abra cada fuente y asigne el mismo nombre de destino a columnas equivalentes. Se conservan todas las columnas: una columna que solo existe en una fuente queda vacía en las otras. Dos columnas de una misma tabla nunca se sobrescriben entre sí.
4. Confirme las columnas y el sistema de coordenadas de cada fuente. Longitud/latitud se sugiere como EPSG:4326; para coordenadas proyectadas indique su EPSG real. Cada tabla se transforma independientemente a WGS84; los valores originales permanecen como columnas y en las fuentes binarias.
5. Conserve todas las filas o elija excluir únicamente filas idénticas, justificándolo. Se compara el contenido completo unificado y la ubicación; se mantiene la primera aparición según el orden de selección. Los IDs repetidos con respuestas distintas no se eliminan. El archivo EXCLUSIONES_JUSTIFICADAS.xlsx conserva las exclusiones con procedencia.
6. Revise la vista previa y la conciliación: entrada = conservados + exclusiones. La vista previa muestra diez filas y abrevia textos, pero la creación evalúa todas las filas seleccionadas. Cambiar la fuente o el plan invalida la vista previa.
7. Pulse **Crear tabla y comprobar estándares**, confirme las correspondencias distritales y genere la entrega. Descargue **tabla unificada Excel**, el diccionario oficial y la conciliación. La hoja datos_estandar contiene una única tabla final; datos_originales y auditoría son hojas de respaldo, no tablas adicionales de encuestas.

La sesión derivada contiene una única fuente unificada y conserva la referencia a la sesión de origen. **Guardar configuración** permite recuperar la selección, equivalencias y política desde la sesión original. **Volver a las fuentes y correspondencias** recupera ese proyecto para crear otra versión. Las copias binarias originales, relaciones declaradas por Survey123, hashes, correspondencias, conteos y exclusiones se incluyen en EVIDENCIA/UNIFICACION de la entrega final antes de atestar su integridad. Si el conteo final no coincide, la entrega no se confirma.

Las columnas u_archivo, u_hoja, u_fila y u_sha256 identifican el origen de cada fila. u_longitud y u_latitud contienen la ubicación convertida. u_fila representa el ordinal de la fila tabular incluyendo el encabezado; en CSV con líneas vacías no es el número de línea física. Los nombres técnicos pueden cambiar en las exportaciones SIG; consulte el diccionario.

Alcance: esta operación suma filas, no ejecuta un join ni aplana relaciones uno-a-muchos. Las claves y referencias de repeticiones se conservan; no se inventan relaciones ni se actualizan respuestas por fecha automáticamente. La normalización distrital posterior conserva su revisión de calidad, diccionario FO-GINF-041, metadatos y estado pendiente de aprobación institucional. No constituye certificación de cumplimiento de campo. Límites de esta operación: 100 tablas, 200.000 filas, 500 columnas y 2.000.000 de celdas finales; textos que excedan la capacidad de Excel se rechazan sin truncarlos.


## Interfaz 7.37

Los módulos comparten navegación, tipografía, controles, mensajes e indicador de pasos. «Cómo trabajar en este módulo» describe el recorrido y el resultado esperado. «Vista cómoda» alterna con «Vista compacta»; la preferencia se conserva en el navegador y no cambia las validaciones ni los datos.

Crear presenta el recorrido y el formulario en áreas separadas; las propiedades avanzadas se abren cuando se necesitan. Adaptar distingue archivos locales y ArcGIS. Unificar conserva la revisión explícita de columnas. Revisiones utiliza decisiones legibles con los mismos valores internos y el mismo proceso de aprobación. Se mantienen los controles distritales y la comprobación de integridad.


## Gestión de metadatos (7.38)

Nuevo módulo para revisar el Excel V9.1 e intercambiar metadatos con ArcGIS Pro.
Consulte [la guía de uso y validación](docs/GESTION_METADATOS.md).
La revisión del Excel no requiere ArcPy; el intercambio nativo con geodatabases sí requiere ArcGIS Pro con licencia.


## ArcGIS Pro

Caja nativa sin navegador: [manual y alcance](arcgis_toolbox/LEEME.md). El generador `scripts/build_arcgis_toolbox.py` empaqueta la caja, el motor, recursos, esquema del diseñador e instalador. La validación nativa reproducible está en `scripts/validate_pro_toolbox.py`.

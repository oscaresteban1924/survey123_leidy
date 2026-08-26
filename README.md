# Survey GINF V7.2.3 — entrada y salida Shapefile gobernadas

> **Estado:** V7.2.3 admite tablas y capas Shapefile puntuales como fuentes, preserva el archivo recibido byte a byte y produce una entrega SHP normalizada, portable y atestada. El catálogo territorial de Medellín queda **embebido y versionado dentro del paquete**.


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

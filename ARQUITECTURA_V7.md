# Arquitectura Survey GINF V7

## Objetivo

V7 separa **descubrimiento, decisión, transformación, control de calidad, revisión, aprobación, publicación y verificación**. La frontera central ya no es el archivo: es una decisión versionada y demostrable.

## Capas

1. **Ingesta** — `io_utils.py`: Excel/CSV, lectura segura y selección de hoja.
2. **Inteligencia explicable** — `detector.py`, `intelligence.py`, `families.py`: candidatos, evidencia, firmas y familias sugeridas.
3. **Decisión de esquema** — `recipes.py`, `preflight.py`: recetas DRAFT/APPROVED, firma semántica, catálogo y CRS.
4. **Territorio** — `territory.py`: códigos oficiales, equivalencia controlada, truncamiento único y consistencia barrio↔comuna.
5. **Geodesia** — `harmonizer.py`: WGS84/EPSG:4326 ↔ MAGNA Origen Nacional/EPSG:9377 con doble evidencia espacial.
6. **Calidad base** — `quality.py`, `anomalies.py`, `policy.py`: política versionada y score de priorización.
7. **Reglas de proyecto** — `custom_rules.py`: controles TOML sin `eval` y con fingerprint.
8. **Contrato** — `contract.py`: JSON Schema portable para validación independiente.
9. **Linaje** — `lineage.py`: origen y transformación por campo.
10. **Gobernanza** — `governance.py`: runs, ledger SHA-256, WAL, cache y firma de artefacto.
11. **Batch** — `batch.py`: commit atómico, reanudación y ThreadPoolExecutor por archivo.
12. **Revisión maker-checker** — `review.py`, `review_control.py`, `approval.py`: propuesta, diff, aprobación, derivado y recibo.
13. **Snapshots/atestación** — `snapshot.py`, `attestation.py`: fotografía de proyecto y sello criptográfico de corrida.
14. **Survey123** — `xlsform.py`, `compatibility.py`, `release.py`, `arcgis_service.py`, `portfolio.py`: gate 2026, Release Candidate, control dual y portfolio read-only.
15. **Operación** — `workspace.py`, `cli.py`, `gui.py`, `metrics.py`, `reporting.py`.

## Invariantes

- La fuente histórica nunca se sobrescribe.
- El Survey fuente nunca se modifica.
- Detección automática no equivale a aprobación.
- Una familia de esquema es una sugerencia; la receta sigue ligada al fingerprint exacto.
- `AUTO` nunca significa “usar EPSG:9377 por defecto”.
- Un código territorial de salida es literalmente un código del catálogo.
- Una corrección humana produce otro artefacto.
- Una aprobación está ligada al hash del paquete exacto que aprueba.
- Un Release Candidate no aprobado no puede llegar a `SurveyManager.create()` en el flujo normal.
- Una ejecución cacheada solo se reutiliza si sus huellas y su SHA-256 siguen intactos.
- Una regla de proyecto `ERROR` no evaluable bloquea en vez de fingir cumplimiento.

## Firma de ejecución

La identidad de un artefacto V7 incorpora, como mínimo:

`source_sha256 + recipe_sha256 + catalog_fingerprint + policy_fingerprint + rulepack_fingerprint + contract_fingerprint + app_version`

Esto hace que cambiar una tolerancia o una regla cambie formalmente la identidad de la salida aunque el Excel fuente sea el mismo.

## Concurrencia

El procesamiento pesado puede correr en varios threads. El ledger se comparte dentro del proceso y serializa únicamente el append de la cadena criptográfica. SQLite se configura con WAL y `busy_timeout`. V7 no declara soporte de escritura concurrente desde múltiples procesos independientes sobre la misma bitácora.

## Maker-checker

### Revisión

`COLA_REVISION` editada → `REVIEW_PACKET` inmutable → `REVIEW_APPROVAL` → `_REVISADO.xlsx` + `APPLY_RECEIPT`.

### Publicación

Survey fuente → preflight → Release Candidate físico → `release-verify` → `RELEASE_APPROVAL` → publicación de exactamente el XLSForm/media/scripts aprobados.

Los nombres de actor son identidad local autodeclarada; el diseño deja preparado el punto de integración futura con SSO/firma corporativa.

## Atestación

Al terminar el batch, V7 genera primero reporte, métricas y la entrega autocontenida. La carpeta `ENTREGA_FINAL_GINF` recibe una atestación portable propia y la corrida recibe un segundo sello que cubre todos sus archivos. Ambos contienen hashes por archivo, raíz criptográfica y hash propio; la verificación falla ante archivos borrados, modificados o no manifestados. El estado `COMPLETED` solo se registra después de construir y verificar la entrega y se vuelve a sellar tras exportar el evento final de la bitácora.

## Portfolio

`portfolio-scan` es estrictamente diagnóstico: lista Surveys y ejecuta preflight; no crea, actualiza, publica ni elimina elementos. Esto permite priorizar las ~70 encuestas por READY/BLOCKED antes de comenzar migraciones individuales.

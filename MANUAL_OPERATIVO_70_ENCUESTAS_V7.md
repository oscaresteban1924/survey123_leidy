# Manual operativo V7 — ~70 encuestas Survey123

## 0. Congelar referencias

Use copias controladas de `COMUNA.xlsx`, `barrios.xlsx`, `policy_v7.toml`, `custom_rules_v7.toml` y `data_contract_v7.json`. No cambie estos archivos en medio de una corrida aprobada.

## 1. Crear proyecto y registrar inputs

```powershell
survey-ginf project-init --project PROYECTO_GINF --comunas COMUNA.xlsx --barrios barrios.xlsx --policy config/policy_v7.toml --rules config/custom_rules_v7.toml
survey-ginf project-add --project PROYECTO_GINF --copy ENCUESTAS\*.xlsx
survey-ginf project-doctor --project PROYECTO_GINF
```

Congele un snapshot antes de aprobar recetas:

```powershell
survey-ginf project-freeze --project PROYECTO_GINF --actor operador
```

## 2. Inventario y familias

Ejecute `inventory`. Revise `inventario_estructuras_GINF.csv`, `matriz_equivalencias_GINF.csv`, `evidencia_mapping_GINF.csv` y `familias_esquema_GINF.csv`.

Priorice: CRS ambiguos, campos horarios/dispositivo ausentes, baja resolución territorial y candidatos con baja confianza. Una familia sirve para ordenar el trabajo, no para compartir una receta automáticamente.

## 3. Aprobar recetas

Por cada fingerprint exacto, abra al menos un archivo representativo, revise la propuesta y apruébela explícitamente. Si cambia la semántica de la estructura o el catálogo, la receta debe revisarse otra vez.

## 4. Preflight del lote

Ejecute `preflight` antes de normalizar. El lote de producción debe tener todas sus estructuras `LISTO` o una decisión explícita sobre cada bloqueo.

## 5. Normalización paralela y reanudable

```powershell
survey-ginf normalize --workers 4 ...
```

Use un número moderado de workers; en Excel grandes el cuello de botella puede ser disco/memoria, no CPU. Si la corrida se interrumpe, repítala: la caché solo reutiliza artefactos íntegros con la misma firma.

## 6. Revisar únicamente excepciones

No edite los `_GINF.xlsx` base. Trabaje sobre `COLA_REVISION_GINF.xlsx` y use control dual:

```powershell
survey-ginf review-propose ... --proposer analista
survey-ginf review-approve ... --approver supervisor
survey-ginf review-apply-packet ...
```

El resultado corregido es `_REVISADO.xlsx` y conserva recibo/diff. Por defecto `analista` y `supervisor` deben ser distintos.

## 7. Cierre verificable

```powershell
survey-ginf ledger-verify --out SALIDA
survey-ginf attest-verify --out SALIDA
survey-ginf contract-validate --file SALIDA\encuesta_GINF.xlsx
```

Conserve catálogos, política, reglas, recetas aprobadas, snapshot del proyecto y atestación junto con la entrega.

## 8. Diagnóstico masivo Survey123

Después de autenticar ArcGIS, ejecute `portfolio-scan` para obtener READY/BLOCKED sin mutaciones. Empiece por los READY y agrupe los bloqueados por causa: geometría, compatibilidad 2026, territorio sin código, lógica conflictiva, etc.

## 9. Migración Survey123 por candidato aprobado

Para cada Survey:

1. `release-prepare` — crea un Release Candidate físico y reproducible.
2. revisar `PATCH_REPORT.json` y `RELEASE_MANIFEST.json`.
3. `release-verify` — verifica hashes/bloqueadores.
4. `release-approve` — segundo actor aprueba el candidato exacto.
5. `release-publish` — publica solo después de la aprobación.

No use el override de emergencia como flujo normal. Si se usa, la razón debe quedar explícita.

## 10. Comparar cambios del proyecto

Antes y después de una campaña de ajustes:

```powershell
survey-ginf project-freeze --project PROYECTO_GINF --actor operador
survey-ginf project-diff --left SNAPSHOT_1.json --right SNAPSHOT_2.json
```

Esto permite saber exactamente qué catálogo, regla, receta o input cambió entre dos decisiones institucionales.

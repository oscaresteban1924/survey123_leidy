# Migración Survey GINF V6 → V7

## Compatibilidad

V7 conserva el modelo de datos, resolución territorial, política base, contrato y resultados válidos de V6. Los dos casos de estudio mantienen exactamente sus conteos de revisión y brecha histórica.

## Cambios que requieren decisión

1. Las reglas adicionales pasan a `custom_rules_v7.toml` y forman parte de la firma de artefacto.
2. El flujo recomendado de revisión ya no es `review-apply` directo sino `review-propose → review-approve → review-apply-packet`.
3. Los Release Candidates requieren aprobación separada antes de publicar; el modo sin aprobación es solo override de emergencia explícito.
4. El ledger por defecto es `control_v7.sqlite`.
5. Workspace/snapshots incorporan reglas V7.
6. El cierre de lote genera métricas y `ATTESTATION_GINF.json` automáticamente.
7. Puede habilitar `--workers N`; la concurrencia soportada es multi-thread dentro de un proceso.
8. `portfolio-scan` permite preflight masivo read-only de Survey123.

## Recetas V6

No convierta recetas antiguas a `APPROVED` mediante simple edición del JSON. Vuelva a ejecutar detección/preflight y apruebe bajo V7 para que queden ligadas a la firma semántica, catálogo y nueva gobernanza.

## Aprobaciones

Las aprobaciones V7 son evidencia técnica local basada en hashes. El campo actor es autodeclarado; si el proceso exige no repudio jurídico, integre posteriormente autenticación/firma corporativa y conserve este maker-checker como capa técnica.

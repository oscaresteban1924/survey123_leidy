# Migración Survey GINF V7 → V7.1 FINAL

V7.1 no cambia el modelo normalizado ni la interpretación de los casos validados. El cambio es de gobernanza, reproducibilidad y cierre fail-closed.

## Cambios obligatorios

1. **Release Candidates:** regenere candidatos V7 antes de publicar. V7.1 incorpora `media`, `scripts`, `info` y reporte de parche en la identidad del release.
2. **Aprobaciones:** las aprobaciones V7 siguen siendo legibles, pero un candidato regenerado bajo V7.1 debe aprobarse nuevamente si cambia su manifiesto.
3. **Creación directa:** `create_standardized_copy()` queda bloqueada por defecto. Use `release-prepare → release-verify → release-approve → release-publish`.
4. **Revisión legacy:** `review-apply` queda bloqueado salvo procedimiento break-glass explícito.
5. **Recetas:** nuevas aprobaciones CLI requieren `--actor` y `--note`; la GUI también solicita ambos.
6. **Publicación sin aprobación:** exige variable de entorno `SURVEY_GINF_BREAK_GLASS=I_ACCEPT_UNAPPROVED_PUBLICATION` y una razón documentada.

## Compatibilidad de datos

Los dos casos de estudio conservan exactamente los mismos resultados funcionales:

- POT: 1.341 registros; 1.203 con brecha histórica; 138 revisión.
- PDL: 694 registros; 682 con brecha histórica; 12 revisión.

No es necesario reprocesar históricos por cambio semántico; sí conviene hacerlo para que los artefactos queden sellados con `app_version=7.1.0`.

# Validación Survey GINF V7 — casos de estudio

Fecha de validación: 2026-08-25. Referencias usadas: `COMUNA(1).xlsx`, `barrios(1).xlsx`, `G_POT_CC_EXCEL(1).xlsx` y `G_PDL_CEST_XLS(1).xlsx`.

## Resultado estable

| Caso | Registros | Brecha histórica | Requiere revisión | Quality score promedio |
|---|---:|---:|---:|---:|
| G_POT_CC_EXCEL(1) | 1.341 | 1.203 | 138 | 76,97 |
| G_PDL_CEST_XLS(1) | 694 | 682 | 12 | 77,64 |
| **Total** | **2.035** | **1.885** | **150** | — |

El endurecimiento V7 no modificó la clasificación ya validada en V6.

## Controles V7 demostrados

- preflight de ambas estructuras: LISTO;
- recetas ligadas a fingerprint exacto y firma semántica;
- normalización con 2 workers;
- segunda corrida: 2/2 `REUTILIZADO_CACHE` con mismos SHA-256 de salida;
- custom rules por defecto: 0 errores;
- ledger después de las corridas: cadena íntegra (29 eventos en la validación final);
- atestación: 18 artefactos verificados;
- raíz SHA-256 de la corrida validada: `f2cde83c793784d0d4da4279ccba1b8ff6be082818be2bf752d13eb2782db6cb`;
- contrato V7: PASS para ambos datasets;
- control dual: autoaprobación bloqueada en pruebas;
- Release Candidate no aprobado: `SurveyManager.create()` no se invoca;
- Release Candidate aprobado por segundo actor: una creación/publicación simulada;
- portfolio scanner: prueba read-only sin mutaciones;
- batería heredada + V7: 15 pruebas unitarias PASS.

## Observaciones de los casos

POT conserva los 29 códigos territoriales recuperados por truncamiento demostrable del texto: 20 `AE7` y 9 `AUC1`. `99 Todo el Distrito` no se convierte en comuna porque no existe en el catálogo entregado. Las contradicciones entre comuna y barrio siguen en revisión.

PDL conserva las mismas 12 excepciones y las alertas espaciales identificadas previamente. En ninguno de los dos históricos se fabrican `start`, `end` o `deviceid` cuando no existe evidencia confiable.

## Límite de la validación

La GUI compila pero no se renderizó visualmente en este runtime por ausencia de PySide6. La publicación ArcGIS real no se ejecutó por no disponer de credenciales de la organización; el ciclo de bloqueo/aprobación/create/publish se validó con dobles de prueba y Release Candidates físicos.

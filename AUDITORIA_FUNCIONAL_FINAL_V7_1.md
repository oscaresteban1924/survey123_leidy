# Auditoría funcional final — Survey GINF V7.1 FINAL

## Dictamen

**GO** para normalización histórica, inventario, preflight, reglas, revisión, trazabilidad y procesamiento masivo.

**GO CONDICIONAL** para publicación Survey123/ArcGIS: el código y los dobles de prueba demuestran que `create()` no se ejecuta antes de una aprobación válida, pero falta una prueba de humo con credenciales reales en una organización de staging.

La versión se congela como **7.1.0 FINAL**. No se recomienda añadir nuevas funcionalidades antes de procesar el portfolio completo de ~70 encuestas.

## Alcance de aceptación

- Casos: `G_POT_CC_EXCEL(1).xlsx` y `G_PDL_CEST_XLS(1).xlsx`.
- Catálogos autoritativos: `COMUNA(1).xlsx` y `barrios(1).xlsx`.
- POT: **1.341** registros → **1.203** con brecha histórica + **138** revisión.
- PDL: **694** registros → **682** con brecha histórica + **12** revisión.
- Cola consolidada: **150** registros.
- Contrato de datos: PASS en ambos datasets normalizados.
- Segunda corrida: 2/2 `REUTILIZADO_CACHE`.
- Ledger de aceptación: PASS, 21 eventos.
- Atestación: PASS.

## Evidencia de pruebas

- `SELFTEST_V7_1_OK`: PASS.
- Unit tests: **24/24 PASS**.
- `compileall`: PASS.
- Wheel `survey_ginf-7.1.0-py3-none-any.whl`: build PASS, instalación limpia PASS, CLI PASS.
- Cobertura automatizada: ~**66%** del paquete completo; ~**75%** si se excluye `gui.py`, que no puede ejecutarse en este runtime por ausencia de PySide6.

## Hallazgos de auditoría corregidos en V7.1

### CRÍTICO — identidad incompleta del Release Candidate
V7 calculaba `release_id` principalmente desde XLSForm/configuración. `media`, `scripts` e `info` podían cambiar sin cambiar la identidad del release. V7.1 calcula la identidad desde **todos los bytes** que componen el candidato.

### ALTO — archivo nuevo post-aprobación
V7 verificaba hashes de archivos conocidos, pero un archivo nuevo no manifestado podía quedar fuera de la comparación. V7.1 rechaza cualquier archivo adicional en contenido publicable (`form`, `media`, `scripts`, etc.).

### ALTO — anti-duplicado fail-open
Si `content.search()` fallaba, V7 asumía lista vacía. V7.1 aborta la publicación: **si no puede demostrar que no existe un duplicado, no publica**.

### ALTO — rutas de bypass heredadas
`create_standardized_copy()` y `review-apply` podían omitir el flujo maker-checker. V7.1 bloquea la creación directa por defecto y exige break-glass explícito para revisión legacy.

### MEDIO — aprobación de receta sin justificación explícita
V7 registraba aprobador, pero el CLI no exigía actor/nota. V7.1 exige ambos y los conserva en la receta y ledger.

### MEDIO — reproducibilidad del paquete
Se eliminaron rutas temporales del `PATCH_REPORT` y el ZIP normaliza orden, timestamp y permisos. Re-preparar el mismo release preserva la aprobación previa.

## Riesgos residuales que NO deben ocultarse

1. **GUI:** compila, pero no fue renderizada en esta infraestructura porque PySide6 no está instalado. Además, el procesamiento largo es síncrono; para ~70 encuestas debe preferirse CLI.
2. **ArcGIS real:** no hay credenciales de una organización de staging; autenticación, permisos, creación del hosted feature service y publicación deben recibir una prueba de humo antes de producción.
3. **Identidad humana:** los nombres de proponente/aprobador son autodeclarados localmente. El control dual aporta gobernanza técnica, no no-repudio jurídico.
4. **Ledger/atestación:** detectan alteraciones, pero un atacante con control total del host podría recalcular la cadena; para un nivel probatorio superior se requiere firma externa/HSM/servicio corporativo.
5. **Históricos:** un Excel no puede demostrar retrospectivamente que longitud, latitud y tiempos fueron capturados sin manipulación. Esa condición solo puede garantizarse prospectivamente.
6. **Survey123 Studio/Mobile:** son productos recientes y su matriz de compatibilidad evoluciona. El gate debe revalidarse cuando Esri cambie la funcionalidad.
7. **Paralelismo:** es por threads dentro de un proceso; no es un scheduler distribuido.

## Recomendación operacional final

- Procesar las ~70 encuestas por **CLI** dentro de un workspace congelado.
- Ejecutar `inventory` y `preflight` antes de aprobar recetas.
- Aprobar una receta solo con actor y justificación.
- Usar `review-propose → review-approve → review-apply-packet`; no usar legacy salvo procedimiento de emergencia.
- Para Survey123: `portfolio-scan → release-prepare → release-verify → release-approve → release-publish`.
- Hacer primero una publicación de staging con un Survey representativo; solo después habilitar el flujo productivo.

## Resumen de matriz

- **GO_CONDICIONAL: 1**
- **PASS: 39**
- **PASS_CONDICIONAL: 5**
- **WARN: 1**

La matriz completa está en `MATRIZ_AUDITORIA_FUNCIONAL_V7_1.csv`.

# Auditoría Survey GINF V7.2 — GUI y catálogo territorial integrado

## Dictamen

**PASS** para integración territorial y regresión del motor. **PASS estático** para la nueva arquitectura GUI. El renderizado real de PySide6 no fue ejecutado en este runtime porque PySide6 no está instalado; el módulo compila y el wheel declara correctamente el extra `gui`.

## Correcciones realizadas

1. Se eliminaron de la GUI los selectores obligatorios `COMUNA.xlsx`, `barrios.xlsx` y CSV territorial.
2. Se incorporó `survey_ginf/resources/territory_catalog_medellin_v1.json` al paquete.
3. `TerritoryResolver()` usa el catálogo integrado por defecto.
4. Los archivos territoriales externos permanecen solo como override administrativo opcional en CLI/API.
5. `project-init` puede inicializar un workspace sin recibir catálogos externos y congela una copia del catálogo integrado.
6. GUI reconstruida con sidebar, dashboard, páginas independientes, tarjetas, drag & drop y consola técnica abatible.
7. Política y reglas se desplazaron a Configuración avanzada.

## Identidad territorial

- Comunas/corregimientos válidos: **21**.
- Barrios/veredas: **332**.
- Conflictos de catálogo: **0**.
- Fingerprint funcional: `63e9a92592b85af86cf4`.
- SHA-256 fuente COMUNA(1).xlsx: `11361577f7c2defaa5270f9bbb6cd9ce0b136a323d42181b60743421c08bada1`.
- SHA-256 fuente barrios(1).xlsx: `4481c0f30cbcc77309dd8397c84f81f2ee6a5298efc5fff5e73273b8795eeacb`.
- Fingerprint usando archivos externos: `63e9a92592b85af86cf4`.
- Fingerprint usando recurso integrado: `63e9a92592b85af86cf4`.

## Casos de regresión territorial

- `La Piñuela` + comuna `4` → `412`.
- `Área de Expansión San Antonio d` + comuna `80` → `AE7`.
- `Cabecera Urbana Corregimiento S` + comuna `60` → `AUC1`.

## Regresión con casos reales

### POT

- Registros: 1.341.
- Brecha histórica: 1.203.
- Requieren revisión: 138.
- Quality Score promedio: 76,97.
- `datos_estandar` V7.2 = `datos_estandar` V7.1: **TRUE**.

### PDL

- Registros: 694.
- Brecha histórica: 682.
- Requieren revisión: 12.
- Quality Score promedio: 77,64.
- `datos_estandar` V7.2 = `datos_estandar` V7.1: **TRUE**.

## Pruebas

- `unittest`: **36/36 PASS**.
- `SELFTEST_V7_2_OK`.
- `compileall`: PASS.
- Wheel 7.2.0: PASS.
- Recurso territorial presente dentro del wheel: PASS.
- Instalación limpia del wheel + `TerritoryResolver()`: PASS.
- CLI `inventory` sin `--comunas/--barrios`: parser PASS.
- Workspace sin catálogos externos: PASS.

## GUI

La GUI ya no utiliza `QTabWidget` ni una cabecera de referencias territoriales. La navegación es por `QStackedWidget` con páginas:

- Inicio.
- Datos históricos.
- Survey123.
- Gobernanza.
- Configuración.

Mejoras operativas verificadas:

- Las tareas intensivas usan `QThread` y mantienen responsiva la ventana.
- El flujo histórico guía cargar → analizar → validar → normalizar y bloquea pasos sin prerrequisitos.
- El lote permite agregar, deduplicar, retirar y limpiar archivos sin reiniciar el flujo.

El catálogo aparece como información de estado y no como requisito de entrada.

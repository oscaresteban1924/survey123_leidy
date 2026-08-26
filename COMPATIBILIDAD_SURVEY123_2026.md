# Compatibilidad Survey123 2026

## Motivo

En 2026 Esri introdujo Survey123 Mobile y Survey123 Studio como nueva generación. Algunas funciones del ecosistema Connect/field todavía figuran como no soportadas o en desarrollo.

V7 incorpora un gate estático porque “el XLSForm publica” no significa “funciona igual en todos los clientes”.

## Decisiones V7

- `once(uuid())` eliminado del modelo generado para Mobile/Hybrid.
- `GlobalID` es ID canónico; `id_enc=uuid()` es auxiliar.
- `pulldata('territorio',...)` eliminado como dependencia de ejecución.
- códigos territoriales mediante fórmulas inline generadas a partir de choices + catálogo.
- JavaScript bloqueado en encuestas públicas.
- el JS de EPSG:9377 recibe números (`longitud`, `latitud`), no geometrías.
- Hybrid/Web evita `deviceId`, `deviceModel` y `OS`; usa propiedades compatibles con web.
- Mobile puede capturar propiedades específicas del dispositivo.

## Gate

```powershell
survey-ginf compat-scan --xlsform formulario.xlsx --capture-target MOBILE
```

Códigos de bloqueo principales:

- `S123_2026_ONCE_UNSUPPORTED`
- `S123_2026_CSV_PULLDATA_UNSUPPORTED`
- `S123_2026_GEOMETRY_AS_JS_ARG`
- `S123_PUBLIC_JAVASCRIPT_UNSUPPORTED`
- `S123_WEB_DEVICE_PROPERTY_UNSUPPORTED`

El gate no pretende sustituir toda la matriz oficial de Esri; bloquea incompatibilidades de alto impacto conocidas y deja el Release Candidate para revisión final.

## Referencias públicas revisadas el 25-08-2026

- ArcGIS Survey123 — What's new
- ArcGIS Survey123 — Functionality matrix / Formulas
- ArcGIS Survey123 — Prepopulate answers / device properties
- Esri Developer — Survey123 create and publish surveys
- ArcGIS API for Python 2.4.3

# Survey GINF V7.2 — Diseño de interfaz

## Objetivo

La interfaz deja de exponer detalles internos del motor como si fueran requisitos de uso. El catálogo territorial, política y reglas base pertenecen al producto; el usuario normal solo debe elegir sus encuestas, una salida y el flujo de trabajo.

## Navegación

1. **Inicio**: estado general, catálogo integrado, accesos directos.
2. **Datos históricos**: carga drag & drop, configuración mínima, pipeline y mapa de equivalencias.
3. **Survey123**: autenticación, portfolio, preflight y Release Candidate.
4. **Gobernanza**: ledger y maker-checker.
5. **Configuración**: catálogo en modo lectura y overrides de política/reglas.

## Catálogo

No hay selector de comuna/barrio en el flujo principal. La pantalla Configuración muestra versión, conteos, validación y fingerprint del catálogo incorporado.

## Principios visuales

- jerarquía tipográfica clara;
- alto contraste y fondo neutro;
- acciones primarias diferenciadas de operaciones de diagnóstico;
- formularios contenidos en tarjetas;
- consola técnica oculta por defecto;
- tablas con columnas redimensionadas según función;
- sin dependencias visuales externas ni fuentes distribuidas.

## Experiencia operativa

- Las tareas de lectura, análisis, normalización y ArcGIS se ejecutan en segundo plano; la ventana no se congela.
- El flujo histórico presenta cuatro estados visibles: cargar, analizar, validar y normalizar.
- Las acciones se habilitan únicamente cuando existen sus prerrequisitos; normalizar requiere un preflight sin bloqueos.
- La lista del lote permite agregar archivos de forma incremental, evita duplicados y permite retirar una selección o limpiar el lote.
- Un archivo seleccionado se convierte en la estructura activa; el doble clic inicia su análisis, permitiendo recorrer lotes heterogéneos sin reordenarlos.
- El match manual se realiza con selectores que enumeran únicamente columnas existentes y muestran ejemplos reales; barrio/vereda permite seleccionar varias fuentes.
- La pantalla evita términos internos como “receta” y “preflight” en el recorrido normal; las opciones técnicas permanecen contraídas por defecto.
- El flujo histórico es un asistente de cuatro pantallas; Atrás/Continuar impide saltarse prerrequisitos y evita la página larga anterior.
- Las correspondencias se revisan en un editor maestro-detalle, un dato a la vez, y los archivos se agrupan automáticamente por estructura equivalente.
- La barra superior comunica progreso y resultado sin sustituir el registro técnico.
- Atajos: `Ctrl+1…5` cambia de sección, `Ctrl+O` agrega archivos y `Ctrl+L` abre el registro técnico.

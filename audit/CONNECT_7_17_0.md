# Constructor Connect 7.17.0

## Cambios

- Catálogo con búsqueda y categorías; tipos XLSForm, variantes de imagen y presentaciones de selección.
- Módulos de registros repetidos, cantidad fija opcional y respuestas independientes en la vista previa.
- Expresiones, valores iniciales, obligatoriedad, ayuda ampliada y almacenamiento configurables.
- Listas externas generadas como CSV e incluidas en el paquete.
- Comprobación posterior del XLSForm y de los recursos; bloqueos por geometrías en conflicto, referencias rotas, ciclos y propiedades incompatibles.
- Capacidad de almacenamiento calculada para selecciones múltiples y clasificaciones de hasta cien opciones.
- Guía CONSTRUCTOR_CONNECT.md incluida en el instalador.

## Evidencias

- Suite completa: `connect-python.txt`: 223 aprobadas, 5 omitidas.
- Suite de navegador: `connect-browser.txt`: 23 aprobadas.
- Comprobación posterior del constructor: `connect-final-python.txt`: 54 aprobadas.
- Navegador posterior a cambios finales de interfaz: `connect-final-browser.txt`: 3 aprobadas.
- Correspondencia, controles y conservación de huellas al reabrir: `connect-fidelity-final.txt`: 25 aprobadas.
- Compilación web y paquete: `connect-build.txt`, `connect-release.txt`.
- Instalación aislada del wheel, API, generación y descarga: `connect-wheel.txt`, `WHEEL_INSTALL_SMOKE_OK 7.17.0`.
- Capturas revisadas: `connect-editor.png`, `connect-preview-mobile.png`.

## Límites

No se probó el paquete en un portal real ni se ejecutó Survey123 Connect. Las fórmulas se conservan y revisan estáticamente; no se compilan ni ejecutan en la vista previa. No se declara equivalencia completa con Connect. La anidación, traducciones, recursos externos, filtros dinámicos y otras funcionalidades pendientes se documentan en la guía. El importador XLSForm mantiene su alcance anterior.

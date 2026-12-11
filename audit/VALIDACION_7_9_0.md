# Validación de Survey GINF 7.9.0

Fecha: 24 de septiembre de 2026. Implementación local, sin publicación en GitHub o ArcGIS.

## Cambios verificados

- Espacio de encuesta con siguiente paso según pendientes, secciones independientes y agrupación de versiones del proyecto.
- Adaptación por objetivo, conservación de ediciones al cambiar de tarea y recuperación del objetivo guardado desde el inicio.
- Acceso desde el hallazgo a la página y celda correspondientes; se usan filas físicas del archivo, incluidas separaciones por filas vacías.
- Casos de prueba derivados de reglas del XLSForm y registros declarados con referencia de evidencia.
- Requisitos de proyecto con fuente, versión, apartado, responsable, aplicabilidad y evidencia; control de modificaciones simultáneas.
- Aceptación invalidada por nuevos registros o modificaciones de requisitos; bloqueo ante pruebas con correcciones o requisitos aplicables sin evidencia.

## Evidencia automática

- `validation-790-python.txt`: 176 pruebas aprobadas, 5 omitidas porque PySide6 no está instalado; 2 avisos de deprecación de dependencias.
- `validation-790-targeted.txt`: 19 pruebas específicas aprobadas.
- `validation-790-browser.txt`: 13 recorridos aprobados. Incluyen recuperación por objetivo, corrección en otra página, registro de pruebas y actualización de requisitos. Revisión de desbordamiento a 390 píxeles.
- Compilación React final completada y `git diff --check` sin errores.
- `validation-790-package.txt`: wheel y ZIP Windows generados; manifiestos SHA-256 en dist.
- La comprobación de instalación limpia se documenta en `validation-790-wheel.txt`.

## Límites

Los registros de pruebas automáticas de interfaz son sintéticos: no acreditan trabajo de campo. El plan guía pruebas que deben ejecutarse en Survey123; no ejecuta su motor. Las fuentes de requisitos personalizadas son declaradas por el usuario, no verificadas jurídicamente por la aplicación. La identidad del declarante y la aprobación institucional requieren procesos externos. No se realizaron sesiones con participantes reales: `docs/PRUEBA_USABILIDAD_7_9.md` contiene el protocolo preparado para esa evaluación.

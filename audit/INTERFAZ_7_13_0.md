# Validación de la interfaz 7.13.0

## Cambios comprobados
Inicio, editor local y centro de ayuda. Importación directa; selección de tarea; comparación, edición y restablecimiento; conservación del responsable; revisión y descarga; recuperación del avance; ayuda contextual con búsqueda y retorno de foco.

## Evidencia
- Compilación Vite completada.
- Suite completa: 19 pruebas Playwright aprobadas (`studio-browser-final.txt`).
- Tras compactar la interfaz y ajustar el enlace de salto: 5 pruebas afectadas aprobadas (`studio-visual-verified.txt`).
- Instalación aislada del wheel 7.13.0 y pruebas de API: aprobadas (`studio-wheel.txt`). El paquete final se reconstruyó para incorporar el ajuste CSS del enlace de salto.
- `git diff --check`: sin errores.
- Capturas inspeccionadas de inicio, editor y guía, en escritorio y móvil; comprobación automatizada de anchos 390, 768 y 1440 px.
- La guía contiene ocho artículos, pasos, ejemplos, resultados y glosario contextual. Documentación incluida en el ZIP de distribución.

## Correcciones durante la validación
Los eventos toggle de paneles interiores podían cerrar el editor al importar desde Inicio: se restringió el manejador al panel raíz. Los ensayos de identificación del responsable se adaptaron a la nueva sección Información del proyecto. El enlace de salto se mantiene accesible al teclado, ocultándolo visualmente sin retirarlo del árbol de accesibilidad.

## Límites
No se realizó una sesión de usabilidad con participantes. Las pruebas de portal utilizan simulaciones; la vista del texto no reproduce Survey123. Las herramientas especializadas de creación, revisión y respaldo conservan sus recorridos y reciben el estilo compartido, pero no constituyen un rediseño completo de cada pantalla. Cambios locales, sin publicación en GitHub en esta iteración.

# Vista previa del constructor 7.15.0

El panel aparece por defecto en escritorio y está disponible en Proyecto, Condiciones de captura, Preguntas y Revisión. En pantallas de hasta 1100 px se alterna con el editor mediante botones persistentes. El foco se dirige al encabezado de la vista elegida. La vista conserva respuestas entre cambios de panel, muestra ayudas y errores vinculados al campo, selección múltiple mediante casillas, condiciones y conteo de preguntas visibles.

## Validación
- Suite de navegador: 21 pruebas aprobadas (`live-preview-browser.txt`).
- Recorrido adicional sobre la compilación final: aprobado (`live-preview-visual.txt`).
- Capturas revisadas de escritorio y móvil; anchos de 390, 768 y 1440 px.
- Compilación Vite y comprobación de diferencias correctas.
- Registro de instalación aislada: `live-preview-wheel.txt`.

## Límites explícitos
Solo aproxima la presentación del formulario. La prueba no envía ni guarda respuestas, ni ejecuta GPS, captura de fotografías o fórmulas Survey123. Los campos automáticos se describen en un panel plegable. Editar el diseño reinicia las respuestas de ejemplo; alternar vistas las conserva. Las evidencias reales y aprobación siguen pendientes. Cambios locales sin sincronización en esta iteración.

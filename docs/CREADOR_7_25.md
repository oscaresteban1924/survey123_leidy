# Crear preguntas directamente en la encuesta

La pantalla de preguntas funciona como un documento editable. El recorrido
general sigue siendo describir la encuesta, crear preguntas, definir dónde
responder y revisar el formulario.

## Agregar y escribir

1. Elija una tarjeta de respuesta: **Respuesta escrita**, **Sí o no**,
   **Una opción**, **Varias opciones**, **Cantidad**, **Fecha**,
   **Fotografía** o **Descripción larga**.
2. Escriba el texto de la pregunta en el campo que recibe el foco.
3. Complete las respuestas en la misma tarjeta. **Sí o no** ya incluye ambas;
   las listas incluyen dos espacios para escribir y permiten añadir más.
4. Pulse **+ Nueva pregunta** para agregar otra.

La creación directa incorpora inmediatamente una pregunta al borrador. Los
campos incompletos deben completarse antes de generar el formulario. Puede
quitar una pregunta y utilizar **Deshacer**; las preguntas con dependencias
mantienen las restricciones de eliminación existentes.

## Editar y probar

Las preguntas que no está editando muestran un resumen con su título y sus
alternativas. Pulse la tarjeta para editarla. También puede utilizar el índice.
Los cambios se guardan automáticamente.

**Vista previa del formulario** permite responder; **Editar formulario** vuelve
al documento. En edición simple estas vistas se presentan por separado para
distinguir los textos que se diseñan de las respuestas de prueba. La edición
avanzada conserva la distribución con vista previa lateral en pantallas amplias.

## Funciones adicionales

**Ver todos los tipos de pregunta** abre el catálogo completo, con firmas,
archivos, cálculos y los demás elementos disponibles. **Mostrar herramientas
avanzadas** expone las propiedades de Connect. El asistente anterior sigue
disponible en **Necesito ayuda para escribir una pregunta**, como ayuda opcional.

Cuando termine, pulse **Continuar: definir dónde responder**. La exportación
sigue requiriendo los controles del diseño y el expediente distrital. La vista
previa es orientativa; las funciones de captura y la apariencia final deben
probarse en Survey123.

## Verificación

La prueba `question-canvas.spec.js` crea preguntas sin asistente, comprueba el
foco de escritura, edita una tarjeta anterior, conserva las alternativas,
responde en vista previa y genera el formulario con control de correspondencia.
Incluye capturas de escritorio y móvil. Estas comprobaciones verifican el
funcionamiento; la facilidad de uso necesita validación con usuarios.

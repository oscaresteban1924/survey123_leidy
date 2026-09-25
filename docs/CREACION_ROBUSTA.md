# Constructor de encuestas — controles 7.14.0

## Definir respuestas válidas
En Preguntas del formulario, abra «Límites y mensaje de validación» dentro de la pregunta. Cada pregunta de texto permite indicar mínimo y máximo de caracteres (hasta 4000). Sin máximo explícito, la vista de ejemplo usa el límite de almacenamiento de 255 caracteres. Si necesita un mínimo mayor, defina también un máximo suficiente. Las preguntas numéricas conservan sus rangos mínimo/máximo y la comprobación de enteros. Para selección múltiple, indique cuántas opciones pueden elegirse. La cantidad no puede superar las opciones disponibles.

El mensaje de validación explica cómo corregir la respuesta. Es opcional; si se omite se genera un mensaje según el tipo de pregunta. Se incorpora al XLSForm, junto con las restricciones. Para texto largo se amplía también la longitud del campo de almacenamiento. No basta con ampliar únicamente la caja de texto de la interfaz.

## Vista previa durante toda la creación (7.15.0)

En escritorio, el formulario aparece junto al editor desde el paso Proyecto y permanece disponible durante los cuatro pasos. El título, objetivo, preguntas, ayudas y obligatoriedad se actualizan con el diseño. El estado vacío explica cómo comenzar.

En móvil y ventanas estrechas, use los botones «Editar formulario» y «Vista previa del formulario» situados encima del área de trabajo. La vista previa sustituye al editor para aprovechar el ancho; no queda debajo de una lista larga de preguntas. Alternar entre vistas conserva el borrador y las respuestas de ejemplo. Al modificar el diseño, las respuestas de ejemplo se reinician para evitar resultados de una estructura anterior.

Puede elegir Teléfono o Pantalla amplia para cambiar el ancho de presentación disponible. Las preguntas de varias opciones se muestran como casillas. Las preguntas condicionadas aparecen según las respuestas; un contador explica cuántas están visibles. Las preguntas de ubicación y captura automática se describen en un panel plegable. La fotografía se representa como un campo pendiente de prueba en Survey123; esta vista no toma ni carga fotos.

## Probar antes de generar
Abra Vista previa del formulario y escriba respuestas de ejemplo. Pulse Comprobar respuestas de ejemplo. Se revisan obligatoriedad de los campos simulados, longitud, números enteros, rangos numéricos y cantidad de selecciones. Al cambiar una respuesta que oculta preguntas, sus respuestas de ejemplo se descartan, también en condiciones encadenadas. Limpiar respuestas de ejemplo permite empezar de nuevo.

La prueba es orientativa y no guarda respuestas reales. No verifica fotografías, GPS, fórmulas de Survey123 ni envío. La exportación sigue dependiendo de la evaluación del servidor; superar la vista previa no autoriza publicación.

## Proteger las condiciones
Una pregunta condicional debe permanecer después de la pregunta que controla su aparición. El editor rechaza movimientos que rompan ese orden. Si una pregunta tiene dependientes, primero cambie sus condiciones antes de quitarla. Cambiar el tipo o las opciones de una pregunta controladora obliga a revisar las respuestas de activación. El servidor bloquea condiciones con referencias inválidas.

## Recuperar trabajo anterior
Los nuevos campos son opcionales para diseños guardados en versiones anteriores. Los paquetes anteriores pueden seguir asociados a un borrador sin restricciones nuevas. Cuando se configura un límite o un mensaje, el borrador requiere un nuevo paquete; no se reutiliza la aceptación ni el resultado de un diseño distinto.

## Alcance actual y próximos niveles
El constructor admite texto, enteros, decimales, selección única/múltiple, fecha e imagen; condiciones de igualdad sobre una respuesta única anterior; hasta 100 preguntas propias; campos territoriales automáticos; biblioteca, historial y exportación para validación.

Desde 7.16.0 permite módulos exportados como grupos simples, notas informativas y hora. Consulte MODULOS_Y_CORRESPONDENCIA.md. Todavía no permite repeticiones, grupos anidados, cálculos arbitrarios, varios idiomas, condiciones compuestas ni listas externas desde cero. Para conservar formularios que ya contienen esas funciones use Adaptar Survey123. La importación del constructor rechaza semánticas que no puede conservar. Estos controles no convierten el módulo en un sustituto completo de Survey123 Connect.

## Referencias de implementación
- Expresiones oficiales: https://doc.arcgis.com/en/survey123/create/main/xlsformexpressions.htm
- Longitud de almacenamiento y restricciones: https://support.esri.com/en-us/knowledge-base/problem-configured-constraint-message-not-displayed-in--000034198

Validación automatizada: tests/test_builder_limits.py verifica restricciones del XLSForm generado y compatibilidad; web/e2e/builder-limits.spec.js comprueba el recorrido del editor. La captura real requiere pruebas en los dispositivos de destino.

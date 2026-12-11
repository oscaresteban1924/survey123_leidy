# Crear encuestas: opciones ampliadas en 7.27

## Configurar una pregunta

En **Crear preguntas**, seleccione la pregunta y abra **Formato de respuesta y controles adicionales**. No necesita activar las herramientas avanzadas para acceder a este apartado.

- **Presentación:** elija el aspecto de la respuesta. Se agregan dirección, calculadora, semana del año, distribución de opciones en columnas y combinaciones de fotografías con anotaciones. Los nombres indican los destinos restringidos; la comprobación bloquea las incompatibilidades nuevas conocidas.
- **Formato de entrada:** una máscara permite establecer el patrón del texto. `0000` exige cuatro dígitos. Esta regla se aplica en Survey123, no en la vista previa local.
- **Archivos permitidos:** en una pregunta Archivo, indique extensiones como `.pdf,.docx`.
- **Límites de adjuntos:** tamaño en MB y duración de grabaciones en segundos. Tamaño de audio: aplicación clásica/Mobile. Tamaño de imagen o archivo: navegador. El editor rechaza destinos incompatibles.
- **Nombre del campo en los resultados:** alias descriptivo del campo, sin cambiar el identificador de las fórmulas.

**Reglas condicionales y advertencias** permite configurar expresiones de obligatoriedad, solo lectura, visibilidad que conserva valores y advertencias no bloqueantes de ubicación. Estas últimas solo corresponden a Punto en el mapa en las aplicaciones de captura; no funcionan en navegador. Para advertir sobre otros datos, agregue una nota con condición de visibilidad. Los diseños anteriores con advertencias incompatibles se bloquean al exportar y permiten retirarlas explícitamente desde el editor. Requieren conocimiento de expresiones Connect; incluyen ayudas y validación de referencias. La obligatoriedad condicional sustituye la casilla de obligación permanente. No combine solo lectura permanente y condicional.

## Códigos y listas compartidas

Debajo de las opciones de respuesta, abra **Códigos de respuesta y listas reutilizables**. Puede asignar códigos propios, por ejemplo `BUENO` y `MALO`. Use letras, números, guiones o guiones bajos; cada código debe ser único. El código es el valor guardado en ArcGIS, mientras que la etiqueta es lo que lee la persona.

Para compartir una lista, escriba el mismo nombre, por ejemplo `estado`, en preguntas con las mismas opciones, códigos y traducciones. El XLSForm contendrá una sola lista compartida. Las discrepancias bloquean la exportación. En esta versión las listas compartidas son internas y no se combinan con filtros dependientes.

Al eliminar una opción desde su botón, se conservan los códigos y traducciones de las restantes. La edición en bloque se desactiva si hay códigos propios, para evitar desalinearlos. Revise siempre las fórmulas si cambia un código de una encuesta existente. Las condiciones guiadas y filtros se exportan usando el código correspondiente.

La importación conservadora de XLSForm simple ahora conserva los códigos originales; continúa rechazando estructuras o columnas que no puede importar sin pérdida. Crear una función nueva no amplía automáticamente la importación a cualquier XLSForm.

## Tablas y registros repetidos

En las herramientas avanzadas del módulo, seleccione **Tabla de opciones** para un grupo formado únicamente por preguntas de selección única que utilicen la misma lista compartida. Mantenga la presentación individual de las preguntas en su valor predeterminado. Se admite aplicación clásica o navegador; no se combina con páginas ni submódulos en esta versión.

Los módulos también pueden aparecer contraídos, y las repeticiones pueden mostrarse minimizadas. Para editar respuestas ya enviadas en la aplicación clásica, configure si se permite agregar o modificar registros y si deben cargarse los existentes. Compruebe además los permisos y la bandeja de entrada en Survey123.

En **Objetivo de la encuesta → Identificar las respuestas en Survey123**, puede definir `instance_name`, por ejemplo `concat('Visita: ', ${q_nombre})`, sustituyendo la referencia por un identificador real.

## Verificación y límites

El exportador y la comprobación de correspondencia verifican las nuevas columnas, códigos, relaciones, listas compartidas, parámetros de adjuntos y ajustes de repetición. Un cambio en estas propiedades invalida la correspondencia con un piloto anterior. Los borradores sin nuevas opciones conservan compatibilidad con sus huellas anteriores.

La vista previa continúa siendo orientativa: avisa cuando hay reglas o presentaciones que requieren Survey123 y no simula una búsqueda real de direcciones. Esta versión **no certifica paridad total con Connect** ni sustituye la prueba de publicación, captura y envío en cada destino. El control distrital obligatorio continúa vigente.

Siguen pendientes, entre otras funciones: configuración guiada de `submission_url` y esquemas de capas existentes, parámetros especializados de cámaras/GNSS/dispositivos, mapas de imagen SVG, combinaciones generales de presentaciones y reproducción completa del motor de Survey123. Las expresiones se comprueban estáticamente; Connect debe compilarlas y ejecutarlas. Las nuevas opciones todavía requieren validación real en Connect y en los clientes elegidos.

Referencias oficiales consultadas: [presentaciones](https://doc.arcgis.com/en/survey123/create/main/xlsformsappearance.htm), [columnas XLSForm](https://doc.arcgis.com/en/survey123/create/main/xlsformessentials.htm), [parámetros](https://doc.arcgis.com/en/survey123/create/main/xlsformparameters.htm).

# Guía de usuario — Survey GINF

Disponible también en la aplicación mediante **Guía de uso**. La ayuda funciona sin conexión a Internet; ArcGIS requiere conexión al portal.

## De un original a una copia lista para probar

Elija su punto de partida. Cada etapa tiene un resultado concreto y conserva el original.

1. Si tiene un XLSForm (.xlsx) o un proyecto (.zip), use Seleccionar archivo en Inicio. Si está publicado en su organización, use Conectar ArcGIS y elija el formulario al que tiene acceso.
2. Adapte preguntas, opciones y condiciones. Puede alternar entre tareas; el avance se guarda en este equipo.
3. Abra Revisar cambios, compare cada modificación e indique quién prepara la versión. Cree la copia y descargue el paquete.
4. Abra la copia en Survey123, pruebe los recorridos y registre las evidencias en Pruebas y revisión antes de solicitar la decisión institucional.

**Ejemplo.** Para una visita de campo, importe el formulario anterior, actualice el período de la pregunta y revise las opciones que han cambiado.

**Resultado y comprobación.** Obtendrá una copia y un registro de cambios. Crear la copia no publica automáticamente una encuesta.

**Términos.** XLSForm: libro de Excel que define preguntas, opciones y configuración. ZIP: paquete que puede incluir el XLSForm y archivos de apoyo.

## Redactar preguntas y ayudas claras

En Preguntas y ayudas puede cambiar el texto que leerá quien diligencie la encuesta, conservando los identificadores internos.

1. Busque una palabra del texto original o el nombre interno de la pregunta. La búsqueda se aplica a la categoría seleccionada.
2. Edite el texto en su tarjeta. El original permanece visible debajo para comparar. El panel Así se leerá muestra la redacción del campo enfocado.
3. Use Restablecer si desea recuperar el texto original. Esto afecta únicamente ese campo.
4. Revise el número de cambios al pie del editor. Use Revisar cambios para comparar la versión completa antes de crear la copia.

**Ejemplo.** En lugar de «Edad», escriba «¿Cuál es su edad en años cumplidos?». En la ayuda puede explicar qué hacer si la persona desconoce el dato.

**Resultado y comprobación.** Solo se incluyen las diferencias con el original. La vista del texto no reproduce el motor de Survey123: pruebe allí los tipos de respuesta y el diseño final.

**Términos.** Pregunta: solicita un dato. Ayuda: orienta sobre cómo responder. Identificador: nombre interno usado por reglas y cálculos.

## Cambiar opciones sin alterar sus códigos

Las etiquetas son los textos visibles. Los códigos internos permiten relacionar las respuestas y las condiciones.

1. Seleccione Opciones de respuesta en el editor.
2. Busque la etiqueta y escriba una descripción precisa, breve y diferente de las demás opciones.
3. Compare el original y el texto nuevo. Evite cambiar el significado de un código que ya tiene respuestas históricas.
4. Pruebe en Survey123 las preguntas que utilizan esa lista y las condiciones que dependen de sus respuestas.

**Ejemplo.** Puede mejorar «Bueno» a «En buen estado». Cambiar «Sí» a «No» alteraría el significado de las respuestas aunque el código no cambie.

**Resultado y comprobación.** La copia conserva los códigos. Las listas externas requieren que sus archivos de apoyo estén presentes.

**Términos.** Etiqueta: texto visible de la opción. Código: valor almacenado al seleccionarla. Lista externa: opciones leídas desde un archivo de apoyo.

## Configurar condiciones y obligatoriedad

Las condiciones deciden cuándo aparece una pregunta. La obligatoriedad determina si debe responderse.

1. Entre a Condiciones y obligatoriedad y seleccione la pregunta que desea modificar.
2. Elija conservar la condición, mostrar siempre o depender de otra respuesta. Complete la pregunta de referencia, la comparación y el valor cuando corresponda.
3. Revise por separado si la respuesta es obligatoria y, en las repeticiones, la cantidad configurada.
4. Pruebe al menos un caso que cumpla la condición, otro que no y una respuesta vacía. Registre el resultado de cada prueba.

**Ejemplo.** Muestre la pregunta de detalle si la respuesta sobre el estado es igual a la opción que requiere seguimiento.

**Resultado y comprobación.** Las reglas deben comprobarse en el formulario real. Una vista de texto no permite confirmar que sus recorridos funcionan.

**Términos.** Condición: expresión que controla la visibilidad. Repetición: grupo de preguntas que puede completarse varias veces.

## Comprobar requisitos y registrar evidencias

La aplicación organiza controles y evidencias. El cumplimiento institucional requiere lineamientos vigentes, pruebas y una revisión responsable.

1. Abra Pruebas y revisión y seleccione la ficha de la versión que va a evaluar.
2. En Pruebas y requisitos, registre cada requisito con su código, descripción, documento fuente, versión, apartado y responsable.
3. Realice la prueba indicada en Survey123. Registre quién la hizo, el dispositivo y entorno, la referencia de evidencia y lo que quedó pendiente.
4. Solicite la revisión institucional de esa versión. Si modifica el formulario, compruebe de nuevo que las evidencias correspondan a la nueva versión.

**Ejemplo.** Para un requisito de ubicación, cite el apartado del lineamiento aplicable y adjunte una referencia verificable al registro de la prueba de captura.

**Resultado y comprobación.** Una evidencia registrada no equivale por sí sola a aceptación. La aplicación no garantiza automáticamente el cumplimiento de todos los lineamientos del distrito.

**Términos.** Evidencia: referencia verificable a una prueba. Versión: copia concreta que se evaluó. Revisión institucional: decisión de la persona competente.

## Guardar, retomar y proteger el avance

El avance se conserva localmente. Mantenga un respaldo antes de cambiar de equipo o reemplazar su instalación.

1. Observe el estado de guardado del editor. Si necesita confirmación inmediata, pulse Guardar avance ahora.
2. Retome la adaptación desde Trabajo guardado en Inicio. Elija el proyecto por su título y fecha.
3. Si aparece un error al guardar, mantenga la ventana abierta y descargue los cambios pendientes. No recargue hasta conservarlos.
4. En Respaldo, genere una copia del espacio de trabajo y guárdela en una ubicación controlada. La descarga de una encuesta no sustituye el respaldo completo.

**Ejemplo.** Antes de llevar el trabajo a otro equipo, exporte el respaldo y conserve también el original recibido.

**Resultado y comprobación.** Un respaldo permite conservar el espacio de trabajo. Verifique que eligió el archivo correcto antes de restaurarlo.

**Términos.** Avance: cambios aún editables. Copia: formulario generado. Respaldo: archivo de recuperación del espacio de trabajo.

## Resolver archivos de apoyo faltantes

Un formulario puede depender de imágenes, listas externas y otros archivos que no están incluidos en el XLSForm.

1. Abra Información del proyecto y revise Archivos de apoyo y dependencias.
2. Si se informa que falta un archivo, recupérelo del proyecto original manteniendo el nombre y la ubicación esperados.
3. Prepare un ZIP que incluya el formulario y sus archivos de apoyo. Impórtelo como un nuevo original; conserve previamente el avance de la adaptación anterior.
4. Abra la copia en Survey123 y compruebe que se carguen las listas, imágenes y cálculos correspondientes.

**Ejemplo.** Si una lista utiliza un CSV externo, enviar solo el .xlsx no incluye las opciones de ese CSV.

**Resultado y comprobación.** La aplicación conserva los archivos recibidos y no ejecuta scripts. Los avisos de dependencias requieren comprobación antes de aceptar la versión.

**Términos.** Dependencia: archivo o recurso que el formulario necesita para funcionar.

## Preparar una encuesta nueva

Use Nueva encuesta si necesita definir un formulario desde el inicio.

1. En Proyecto, escriba un título, el objetivo y la persona responsable.
2. En Condiciones de captura, establezca el contexto y los requisitos de la recolección.
3. En Preguntas del formulario, agregue los datos que necesita y defina límites de caracteres, rangos numéricos o cantidad de selecciones. Escriba un mensaje que explique cómo corregir una respuesta inválida.
4. La vista previa acompaña al editor en escritorio durante los cuatro pasos. En móvil, pulse Vista previa del formulario; use Editar formulario para volver. Responda y use Comprobar respuestas de ejemplo. Puede probar obligatoriedad, límites y condiciones; fotografías, GPS y envío requieren Survey123.
5. En Revisión y validación, resuelva los avisos y prepare el formulario. Después realice las pruebas y la revisión institucional de la versión generada.

**Ejemplo.** Defina primero qué decisión apoyarán las respuestas. Incluya únicamente preguntas necesarias para ese objetivo.

**Resultado y comprobación.** Un formulario generado requiere pruebas de captura. Consulte Comprobar requisitos para documentar su evaluación.

**Términos.** Borrador: diseño en preparación. Validación: comprobaciones disponibles sobre ese diseño; no sustituye una prueba en campo.


## Organizar módulos y comprobar la plantilla

En Preguntas, abra **Agregar elementos y organizar módulos**. Cree un módulo, indique su nombre y selecciónelo en **Agregar nuevos elementos en**. La paleta permite elegir texto corto o largo, opciones, números, fecha, hora, fotografía y nota. Despliegue el módulo para editar su nombre, descripción y orden. Use **Módulo del elemento** para reasignar una pregunta.

Al generar se compara el XLSForm terminado con el diseño. El paquete incluye **correspondencia.json** y no se entrega si se detecta una divergencia. Esto comprueba propiedades y estructura, no igualdad visual ni ejecución. Consulte [Alcance y aceptación en Survey123](MODULOS_Y_CORRESPONDENCIA.md).

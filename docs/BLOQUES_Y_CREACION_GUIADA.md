# Inicio rápido y bloques de preguntas

En Crear encuesta, **Crear encuesta en Survey123** abre las preguntas previas de nombre, propósito, responsable, precisión y uso de manzana. **Generar preforma con estándares** produce un XLSForm real con la base territorial, sus recursos, expediente y un bloque «Preguntas del proyecto». No añade preguntas temáticas ni modifica el diseño existente.

**Abrir Connect y carpeta de la preforma** inicia la aplicación instalada en una ubicación habitual y abre una copia editable del paquete comprobado. En Connect debe elegir Nueva encuesta → Archivo → encuesta.xlsx y copiar media/scripts a la carpeta de la nueva encuesta. El enlace oficial de Connect admite identificadores de encuestas del portal, no la importación de un archivo local nuevo: https://doc.arcgis.com/en/survey123/get-started/integrate-launchconnect.htm . Si Connect no se encuentra, se informa y queda disponible el ZIP para apertura manual.

Continúe editando desde XLSForm en Connect. Los estándares implementados ya están en la preforma; la revisión institucional y las pruebas antes de producción siguen siendo obligatorias. Editar externamente cambia la huella del archivo y requiere una nueva validación.

En Crear preguntas, **Bloques de preguntas** aparece antes del editor:

1. Pulse **Crear bloque** y escriba su nombre e instrucciones.
2. Pulse **Agregar pregunta a este bloque**. El destino aparece explícitamente encima del formulario de nueva pregunta.
3. Abra un bloque para cambiar sus datos o pulse **Editar: [pregunta]** para modificar una pregunta existente.
4. Las opciones de anidación, repeticiones, traducciones y presentación están en **Opciones avanzadas del bloque**.
5. Para quitar un bloque, mueva antes sus preguntas; la aplicación impide borrar un bloque que contiene preguntas o bloques hijos.

Los cambios se guardan automáticamente. La vista previa y la comprobación de correspondencia con XLSForm continúan disponibles.

Verificación: prueba de navegador de creación desde cero, renombrado de dos bloques, asignación de preguntas, edición, guardado y recuperación después de recargar; comprobación de ancho móvil a 390 px. También se ejecutan regresiones del catálogo Connect, controles y espacio de trabajo.

La preforma guía al usuario por tres pasos: **Identificar**, **Configurar** y **Generar y abrir**. Mientras está abierta, oculta los controles del diseñador para evitar dos rutas de continuación simultáneas. El botón **Volver al diseñador de la aplicación** permite regresar sin modificar el borrador. Los campos de la preforma se conservan en el almacenamiento de la pestaña, incluso después de recargar; no es un guardado permanente ni conserva el paquete generado.

Cada paso informa qué dato falta. La precisión admite valores entre 0,1 y 1000 metros y requiere justificación; excluir manzana también requiere motivo. Antes de generar se presenta un resumen y el contenido de la plantilla. Los errores se muestran en el módulo y permiten reintentar. Tras abrir la carpeta, **Copiar ruta del XLSForm** facilita seleccionar el archivo desde Connect.

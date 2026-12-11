# Mejoras 7.7.0

## Proyecto completo

La adaptación acepta XLSForm o ZIP (hasta 25 MB comprimidos, 60 MB expandidos y 3000 entradas). El ZIP debe tener un único formulario y sus archivos dentro de la misma carpeta. Se conservan los archivos de apoyo, se detectan referencias estáticas a listas, multimedia y scripts, y se informa de referencias dinámicas no verificadas. Se rechazan rutas ascendentes, ambiguas, reservadas y enlaces simbólicos. No se ejecutan scripts.

La copia exporta original.xlsx, adaptado.xlsx, archivos de apoyo, cambios.json y LEEME.txt. Puede reimportarse como proyecto o abrirse desde la ficha. La continuación conserva la relación con la versión de origen y empieza sin decisiones heredadas.

## Reglas guiadas

Se pueden configurar visibilidad, obligatoriedad y cantidad fija de repeticiones de preguntas y bloques existentes. Las condiciones admiten igualdad, comparación numérica y respuesta no vacía sobre preguntas anteriores de ámbito compatible. Las expresiones reemplazadas quedan en el registro antes/después. No se ofrece todavía crear/reorganizar grupos nuevos, editar cálculos arbitrarios ni simular el motor Survey123. Las demás reglas se conservan.

## Respuestas y revisión

La ficha vincula la comprobación al hash del paquete y al hash de las respuestas originales. CSV UTF-8 o XLSX de una hoja, hasta 10 MB y 10000 filas; se limita además el producto preguntas por respuestas a un millón. Verifica columnas, obligatoriedad y visibilidad compatibles, opciones, restricciones numéricas simples, fechas, identificadores y códigos territoriales cuando esos campos están presentes. La coherencia X/Y se compara con la transformación de longitud/latitud a EPSG:9377 con tolerancia numérica de 1 m; no mide exactitud de campo.

Las fórmulas desconocidas, geometrías, filtros y tablas repetidas quedan pendientes de revisión manual. Las tablas repetidas no se validan relacionalmente en esta versión. El archivo seleccionado se asocia a la versión, pero la aplicación no puede demostrar que realmente provino de ella. Los informes muestran estas limitaciones.

Las decisiones registran nombre, función, justificación y referencia a acta/evidencia. La aceptación requiere un preparador identificado, otro nombre de revisor, el último informe sin errores, archivos de apoyo presentes e integridad válida, y confirmación explícita de revisión manual y de campo. El registro no autentica la identidad ni autoridad institucional ni sustituye una firma o acta. production_ready sigue siendo False.

Una nueva carga de respuestas deja sin vigencia la decisión respecto del informe anterior. Una nueva versión no hereda comprobaciones ni aceptación. El historial permanece disponible; un registro alterado se marca y no se utiliza para aceptar.

## Pendiente externo

No se realizaron pruebas con usuarios sin experiencia ni capturas reales en ArcGIS/Survey123. Se requiere acceso y participación reales para completar esa validación. Cambios locales, sin publicar en GitHub ni desplegar en ArcGIS.

## Comprobaciones

- Suite completa: 163 pruebas correctas, 5 omitidas por PySide6 ausente y 2 avisos de obsolescencia del cliente de pruebas.
- Nueve recorridos de navegador correctos, incluido proyecto ZIP, reglas guiadas, respuestas corregidas, bloqueo de autorrevisión, decisión y continuación desde una versión.
- Catorce pruebas específicas correctas tras los ajustes de integridad y conservación de archivos.
- Instalación del wheel 7.7.0 en entorno limpio correcta.
- Paquete Windows y wheel generados en dist, con hashes SHA-256.

# Auditoría de unificación 7.34

Correcciones verificadas:

- Selección exacta de hojas, incluso si su nombre es AUTO.
- Conservación de tipos distintos: verdadero no equivale a 1 al eliminar duplicados.
- Rechazo de fórmulas sin resultado guardado, errores de Excel y encabezados ambiguos.
- Protección de identificadores largos, fechas y decimales originales mediante texto para evitar redondeos al escribir Excel. Las coordenadas normalizadas se mantienen numéricas.
- Comparación de columnas, filas y valores después de escribir el Excel y después de generar la entrega. Una alteración bloquea la confirmación aunque el número de filas coincida.
- Conservación de archivos originales, procedencia de cada fila y exclusiones justificadas.

Las unificaciones creadas antes de esta versión deben regenerarse para incluir la verificación por celdas. Las fuentes originales siguen disponibles. El control mecánico no sustituye revisar que dos columnas representen el mismo concepto ni acredita por sí solo aprobación distrital.

Excel y GeoPackage son los formatos para consultar los atributos completos. Shapefile tiene límites de nombres, tipos y longitud de texto; no debe usarse como única copia del resultado. Un valor que Excel ya haya redondeado antes de cargar el archivo no puede recuperarse automáticamente. Las fórmulas con resultado almacenado se importan como valores; sus fórmulas se conservan en la copia del archivo original.

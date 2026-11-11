# Diccionario distrital FO-GINF-041

Desde Survey GINF 7.30.0 los expedientes incluyen `DICCIONARIO_FO_GINF_041.xlsx`, generado a partir del Excel oficial V2 publicado en la [página de estándares de Medellín](https://www.medellin.gov.co/es/departamento-administrativo-de-planeacion/mecanismos-informacion-geografica-del-distrito-de-medellin/estandares/).

[Descarga oficial de la plantilla](https://www.medellin.gov.co/es/wp-content/uploads/2023/03/fo-ginf-041-diccionario-dato-geograficos-v2.xlsx).

Se conservan las siete hojas originales, los encabezados, logos, estilos, instructivo con fórmulas, listas y validaciones extendidas de Excel. No se reconstruye el formato desde cero. Al superar las filas iniciales se amplían las tablas y listas para cubrir todos los campos. Algunas hojas auxiliares del archivo publicado todavía dicen «Versión 1»; se conservan tal como fueron publicadas. La hoja principal dice «Versión 2». La URL, fecha de descarga y huella SHA-256 están registradas en la aplicación y en el informe de validación. Esta es la versión disponible en la fuente consultada, no una garantía frente a futuras revisiones institucionales.

## Qué se completa

- **Crear y adaptar formularios:** preguntas almacenadas, nombres y etiquetas, tipos declarados, repeticiones y opciones de las listas de `choices`. Se excluyen auxiliares no almacenados, grupos y notas. Es un modelo previo a la publicación: los nombres físicos, relaciones y campos adicionales del servicio deben contrastarse después de publicar.
- **Unificar archivos:** capas del GeoPackage, tablas normalizadas Excel y campos DBF de los Shapefile disponibles. Se documentan los nombres reales de salida, conteos, almacenamiento y CRS. Una longitud observada en los datos no se inventa como longitud máxima del esquema; el número de vacíos tampoco determina si el esquema acepta nulos.
- **Informes documentales:** inventario de documentos y huellas, identificado como tabla documental; no se inventa geometría.

En el GeoPackage se selecciona «Otro» para el sistema de coordenadas y se identifica EPSG:9377 en Observaciones, porque la lista oficial no contiene esa opción. Los tipos no representados por las opciones originales, como SQLite INTEGER de 64 bits, se identifican en Observaciones y quedan pendientes de correspondencia. No se cambian las listas oficiales para ocultar esa diferencia.

## Cómo completar y revisar

1. Descargue **Diccionario FO-GINF-041 (Excel)** en la entrega o abra ese archivo dentro de `EXPEDIENTE_DISTRITAL` del paquete.
2. Consulte `VALIDACION_DICCIONARIO.json`: identifica cada celda pendiente y el motivo.
3. Trabaje en una copia del expediente para conservar la integridad del paquete original. Diligencie dependencia, correo responsable, definiciones, dominios y reglas topológicas con sus fuentes verificadas. No basta con que una columna tenga un nombre conocido para certificar su significado.
4. Defina la clasificación y autorización de publicación de la capa y de cada campo con el responsable. La aplicación no presume que los datos sean públicos.
5. Use el desplegable de la hoja **Instructivo**, celda D6, para consultar las instrucciones oficiales de cada sección.
6. Compare los nombres, tipos y relaciones con el producto final. Conserve la revisión institucional y los demás documentos exigidos por DE-GINF-018 y DE-GINF-033.

`structure_valid=true` significa que se conserva la estructura oficial y se verificó la cobertura generada. **No significa diligenciamiento completo ni aprobación distrital.** El estado es `FORMATO_OFICIAL_CON_PENDIENTES` y la entrega oficial sigue desautorizada hasta completar la revisión correspondiente.

Los antiguos CSV/JSON técnicos se conservan como ayudas de trazabilidad. Ya no son el archivo que ofrece el botón principal de diccionario. Un paquete antiguo que carezca del Excel oficial deberá regenerarse; no se altera silenciosamente una entrega anterior.

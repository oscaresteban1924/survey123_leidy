# Contraste con DE-GINF-018 V4

Referencia indicada por el usuario, descargada el 28/09/2026. El documento identifica
versión 4 y fecha de modificación 15/11/2025. No se infiere que no existan versiones
posteriores. Fuente: https://www.medellin.gov.co/Isolucion/BancoConocimiento4AlcaldiaMedellin/8/84bac758571845d1872bda4ac53f7fd9/DE-GINF-018EstndaresbsicosparamanejodeInformacinGeogrfica_V4.docx
SHA-256 del DOCX: `7505a995e428e0e2ac2e8fa27afdae140f37f49313c2aa6e9dcc083bc5bc63ad`.

## Alcance y conclusión

La aplicación apoya el diseño y la normalización de encuestas, especialmente el
apartado 10.4. No certifica el producto geográfico completo. El archivo de Survey123
y sus coordenadas calculadas no reemplazan los productos y revisiones de entrega.

| Requisito | Evidencia disponible | Brecha / decisión necesaria |
| --- | --- | --- |
| 5: MAGNA-SIRGAS Origen Nacional | Proyección EPSG:9377 y X/Y contrastados para un punto sintético | Comprobar geometrías y CRS de todos los productos entregados |
| 6 y 10.4: escala, tolerancia y autorización móvil | Diseño solicita precisión, justificación y revisión del supervisor | Exactitud de campo, escala y autorización requieren evidencia del proyecto |
| 10.4: ID, territorio, coordenadas, tiempos, dispositivo, manzana y observaciones | Campos institucionales generados y exportación de respuestas | En web deviceid devuelve “deviceid not found”; falta validación móvil y no manipulación del reloj del dispositivo |
| 7 y 11.2: formatos y contenedores | Piloto XLSForm y salida de adaptación SHP/XLSX | Preparar contenedor GDB/GPKG y entrega acordada; SHP/XLSX no acredita por sí solo la estructura exigida |
| 11: estructura y atributos | Identificadores, tipos y dominios del editor | Revisar nombres de campos de hasta 10 caracteres, modelo aprobado, relaciones, IDs propios, nulos y códigos especiales; no renombrar servicio publicado automáticamente |
| 13.1: metadatos | Resumen y evidencias del piloto | XML ISO 19115/19139 conforme a DE-GINF-033, pendiente de contrastar su documento específico |
| 13.2: diccionario | Diccionario técnico generado | Correspondencia con FO-GINF-041 pendiente; revisar la plantilla oficial |
| 14: calidad | Pruebas estructurales y casos sintéticos | Informe de completitud, exactitud, consistencia temática y topológica con criterios de aceptación |
| 15: archivos | Paquetes con manifiestos y huellas | Adecuar organización final y documentación a alcance contractual |

## Cambios aplicados

El diagnóstico del constructor ahora muestra controles pendientes separados para
formato/CRS, estructura, metadatos/diccionario y calidad. Cada control enlaza el DOCX
suministrado y su capítulo. Ninguno se aprueba por generar un XLSForm. Se eliminan
fragmentos de página PDF que no corresponden al documento Word.

## Validación pendiente

La revisión documental no sustituye aprobación del supervisor ni la aplicación de
modelos temáticos específicos. No se fabricaron metadatos, avales ni valores ausentes
para aparentar cumplimiento. Consultar el informe de portal para los ensayos reales.

# Entrega distrital 7.19.0

## Uso

En **Unificar archivos**, cargue las respuestas, confirme columnas y genere la entrega. La pantalla final ofrece cuatro pasos: comprobar datos, revisar hallazgos, completar documentos y obtener el concepto del supervisor.

- `DATOS_SIG/entrega_revision.gpkg`: una capa punto por tabla normalizada, EPSG:9377. Nombre provisional hasta definir contrato/año/identificador. Todos los atributos de Excel se conservan; los textos no pasan por los límites DBF. Se mantiene el escape de seguridad del XLSX. X/Y se almacenan como REAL; los demás campos como TEXT para preservar códigos y ceros iniciales. No se adivinan tipos temáticos.
- `EXPEDIENTE_DISTRITAL/EMPEZAR_AQUI.html`: guía local, compatible con navegación sin conexión, con enlaces a los archivos del expediente.
- `DICCIONARIO_TECNICO.csv/json`: nombres originales y exportados, tipo de almacenamiento, nulos y definiciones/dominios pendientes. No sustituye la plantilla oficial FO-GINF-041.
- `METADATOS_BORRADOR/*.xml`: estructura inicial con espacios de nombres ISO 19139; ausencias explícitas. No es XML certificado ni validado con XSD.
- `METADATOS_POR_COMPLETAR.csv`: lista de revisión vinculada a la guía DE-GINF-033 V3 encontrada en el sitio oficial.
- `INFORME_CALIDAD.json`: registros recibidos, geometrías nulas, IDs faltantes/duplicados, celdas vacías y requisitos pendientes. Duplicados por capa, no entre capas independientes. Una coordenada finita no prueba exactitud ni pertenencia territorial.

**Crear encuesta** incluye ahora `EXPEDIENTE_DISTRITAL`: XML borrador, lista documental y plan con el objetivo y responsable del diseño. No se fabrican respuestas ni contenedores finales vacíos que aparenten captura realizada.

## Integridad y seguridad

El expediente se genera en el mismo directorio temporal que la entrega. Si falla, la versión anterior no se reemplaza. Los nuevos archivos quedan incluidos en la atestación existente. Las descargas distritales usan una lista fija de documentos, sesión autenticada, comprobación de ruta y validación de la atestación. Una alteración produce HTTP 409.

No edite la carpeta atestada: complete documentos oficiales en una copia de trabajo y conserve ambas evidencias. Para corregir datos, use el flujo de revisión o corrija las fuentes y regenere la entrega. FID es una clave técnica; no sustituye el identificador temático id_enc. No se rellenan vacíos con códigos especiales sin conocer su causa.

## Alcance pendiente

La salida trabaja con puntos normalizados. No reconstruye relaciones entre repeticiones ni exporta líneas, polígonos o adjuntos del servicio ArcGIS. No acredita exactitud de campo, completitud respecto al universo esperado ni reglas temáticas/topológicas de un modelo particular. Desde 7.30.0 se incluye el Excel FO-GINF-041 V2 oficial y su validación; consulte DICCIONARIO_OFICIAL.md. La guía DE-GINF-033 V3 se consultó, pero el XML requiere completar información del proyecto y validar el perfil y esquema. No se generaron aprobaciones ni se modificaron permisos del portal.

Permanecen pendientes las pruebas reales de repeticiones anidadas publicadas, dispositivos móviles, trabajo sin conexión, comparación integral de adjuntos y distintos roles de ArcGIS. Este cambio se concentra en el punto 6 de la revisión.

## Validación

- Suite Python: 263 pruebas aprobadas; 2 advertencias de dependencias del cliente de pruebas.
- Tras ampliar el expediente del constructor: 18 pruebas focalizadas aprobadas.
- Flujo de interfaz: una prueba de extremo a extremo aprobada, descargas reales, escritorio y móvil sin desbordamiento global.
- Lectura independiente con GDAL mediante pyogrio 0.13.0: CRS EPSG:9377, tipo Point, texto UTF-8 largo, ceros iniciales y geometría nula verificados. pyogrio se usó solo para validación, no es una dependencia de ejecución.
- La implementación del contenedor sigue las tablas y geometrías binarias de [OGC GeoPackage 1.4](https://www.geopackage.org/spec140/index.html). No se afirma una certificación OGC ni una prueba en ArcGIS Pro/QGIS.

Referencia documental adicional: [DE-GINF-033 V3](https://www.medellin.gov.co/es/wp-content/uploads/2024/10/DE-GINF-033-Guia-para-la-creacion-y-administracion-de-metadatos-V3.pdf). Esta consulta no demuestra que no exista una versión posterior.

- Después de los ajustes de entrega vacía y descargas: 8 pruebas focalizadas aprobadas.

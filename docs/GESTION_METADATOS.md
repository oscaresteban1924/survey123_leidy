# Gestión de metadatos

Disponible desde el menú lateral de Survey GINF 7.41. Integra el paquete
Metadatos_ArcGIS_Pro_Doble_Via_1_1 aportado por el usuario y sus libros V9.1.
El ZIP original se conserva sin modificaciones, con su procedencia y SHA-256
en `survey_ginf/resources/metadata/source.json`. El motor integrado utiliza
imports de paquete y límites de lectura adicionales.

## Conectar una geodatabase y descargar XML

Esta opción aparece al abrir el módulo, antes del recorrido de Excel.

1. Elija el tipo de geodatabase y pulse **Buscar geodatabase**. Seleccione la
   carpeta `.gdb` o el archivo `.sde` en la ventana nativa de Windows. La ruta
   queda registrada automáticamente.
2. Pulse **Conectar geodatabase**. ArcGIS Pro consulta las clases de entidad,
   tablas y rásteres accesibles, incluidos los elementos de datasets.
3. Busque las capas y marque las que necesita. **Seleccionar todas las visibles**
   permite selección masiva respetando la búsqueda.
4. Pulse **Preparar XML seleccionados** y, al terminar, **Descargar XML en ZIP**.

La carpeta `XML` contiene copias nativas de ArcGIS (`EXACT_COPY`), no traducciones
ISO 19139. `INDICE_XML.json` relaciona cada archivo con su capa y su SHA-256.
La operación no sincroniza ni modifica los metadatos de origen. Si una capa no
tiene metadatos, se registra esa ausencia sin inventar contenido. Si alguna
exportación falla, los XML obtenidos permanecen disponibles como resultado parcial.
La descarga conserva también el expediente de revisión distrital.

Puede usar **Cambiar geodatabase** para elegir otra. Cancelar conserva la
selección anterior y no modifica los archivos. La entrada manual de rutas
permanece en una opción desplegable para quien prefiera usarla.

El selector abre la ventana en el equipo donde se ejecuta la aplicación;
no carga los archivos de la geodatabase al navegador. Requiere Python con
Tcl/Tk y una sesión de escritorio activa, y se cierra tras cinco minutos sin
selección. Solo se permite una ventana de selección abierta a la vez.

Para continuar con el recorrido anterior, pulse **Trabajar con Excel**.

## ArcGIS Online

Abra **ArcGIS Online** en la parte superior del módulo. No requiere ArcGIS Pro
ni ArcPy: utiliza ArcGIS API for Python en el entorno de la aplicación.

1. Pulse **Usar la conexión actual de ArcGIS** si ya inició sesión en otro módulo,
   o indique portal, usuario y contraseña. También puede utilizar un perfil
   previamente configurado para cuentas corporativas o multifactor.
2. Elija **Mis elementos** o **Elementos accesibles de mi organización**.
3. Busque por título o ID. Los resultados se cargan en páginas de 50 con
   **Cargar más resultados**; la búsqueda del portal admite hasta 10.000 resultados.
4. Seleccione los elementos individualmente o con **Seleccionar resultados
   cargados**. La selección se conserva entre búsquedas, hasta 100 por descarga.
5. Pulse **Preparar XML de ArcGIS Online** y luego **Descargar XML de ArcGIS Online**.

El módulo solo lee contenido y metadatos; no publica ni actualiza elementos.
La contraseña se retira del formulario y no se escribe en los informes.
La conexión se mantiene en memoria mientras la aplicación esté abierta.
**Cambiar cuenta** desconecta este módulo y limpia su selección, sin cerrar
las conexiones de otros módulos. El cambio de cuenta invalida selecciones previas.

Se descarga el XML formal del **elemento del portal** desde
`/sharing/rest/content/items/<id>/info/metadata/metadata.xml`.
Un servicio con varias subcapas no se convierte en varios XML independientes.
No se exportan las geometrías ni las respuestas de Survey123 en este recorrido.
La existencia de título o descripción en la ficha del portal no garantiza la
existencia de un XML formal. Si falta, se registra **Sin XML disponible**.
Los errores de permisos o sesión vencida se distinguen de la ausencia de XML.

El ZIP conserva los bytes originales de cada XML, un índice por ID y título,
resultado.csv, huellas SHA-256 y el expediente de revisión. Los XML obtenidos
siguen disponibles si otros elementos fallan. Los límites son 10 MB por XML
y 100 MB por lote. Se rechazan respuestas HTML, XML con DTD y redirecciones.

Se verificó una descarga real de un elemento público de ArcGIS Online y se
probaron con respuestas simuladas la autenticación, paginación, selección,
falta de permisos, sesión vencida y recuperación de resultados parciales.
No se ha validado el acceso a los elementos privados del usuario.

Referencias técnicas:
- [Metadatos en ArcGIS Online](https://doc.esri.com/en/arcgis-online/latest/manage-data/metadata.html).
- [Consulta del XML formal de un elemento](https://developers.arcgis.com/arcgis-rest-js/api-reference/arcgis-rest-portal/getItemMetadata/).
- [Sesión y búsqueda de ArcGIS API for Python](https://developers.arcgis.com/python/latest/api-reference/arcgis.gis.toc.html).

## 1. Prepare el Excel

Descargue **Plantilla Excel** o **Ejemplo diligenciado**. Las descargas son
copias exactas de los libros aportados. No se reescriben sus hojas, fórmulas,
listas, imágenes ni formato.

- **Entrada:** nombre físico de cada capa, título, propósito y descripción.
- **Contactos / Perfiles:** personas, instituciones y datos compartidos.
- **Lotes / Excepciones:** configuración común y particularidades de cada capa.
- **Campos / Dominios / Extras:** atributos, códigos, miniaturas y detalles.

Abra el archivo en Excel para recalcular sus consultas, Ficha y Verificar.
La aplicación lee los valores introducidos; no recalcula las fórmulas de Excel.
Una celda vacía conserva el metadato existente. Las colecciones se amplían:
para retirar un término o una categoría anterior, revíselos en ArcGIS Pro.

## 2. Cargue y revise

Seleccione un XLSX y, cuando proceda, su archivo con el mismo nombre base
terminado en `.base.json`. Seleccione también las miniaturas PNG/JPG.
En Extras, las miniaturas deben indicar únicamente el nombre del archivo,
sin rutas de carpetas. Se admiten 30 MB por archivo, 60 MB por carga, un libro,
una base y hasta veinte imágenes. Los libros se conservan por sesión.

La revisión verifica la estructura, referencias entre hojas, catálogos y
ciertas omisiones básicas. No representa la evaluación completa de los
44 criterios. Consulte la matriz suministrada y registre la revisión temática
e institucional en la documentación de su proyecto.

Si un libro exportado perdió su base JSON, vuelva a exportarlo. No quite la
marca de exportación para eludir la comparación histórica. La aplicación no
puede distinguir una exportación antigua sin marca de un libro nuevo.

## 3. Intercambie con ArcGIS Pro

La revisión de Excel y las descargas funcionan sin ArcPy. El intercambio con
geodatabases requiere ArcGIS Pro, licencia válida y su entorno Python con
ArcPy, openpyxl y lxml. El conector ArcGIS Online no sustituye este requisito.

Por defecto se detecta el entorno de la instalación estándar de ArcGIS Pro.
Si utiliza un entorno clonado, establezca `SURVEY_GINF_ARCGIS_PYTHON` con la
ruta de su `python.exe` antes de iniciar la aplicación. No se admite seleccionar
ejecutables desde la interfaz web.

1. Elija importar el Excel o exportar los metadatos existentes.
2. Pulse **Buscar geodatabase** y seleccione una carpeta `.gdb` o conexión `.sde`.
3. Opcionalmente indique una capa. Ante nombres repetidos use `dataset/nombre`
   o `./nombre` para un elemento de la raíz.
4. Para importar, ejecute **Simular cambios sin guardar**.
5. Abra el detalle de la operación. Compare **Antes** y **Después**, revise
   incidencias y descargue la evidencia si la necesita.
6. Marque la confirmación y pulse **Aplicar los cambios revisados**.

La simulación se vincula al libro, los adjuntos, el destino y la selección.
Un cambio posterior en los XML de ese alcance bloquea la aplicación y exige
repetirla. Cada capa modificada obtiene respaldo y se relee después de guardar.
ArcPy no proporciona una transacción atómica entre capas: una operación puede
terminar parcialmente aplicada. Revise los estados y respaldos antes de repetir.
Si se cierra la aplicación durante una ejecución, revise también la carpeta
local de resultados antes de iniciar otra operación.

## Resultados y revisión distrital

Cada ejecución conserva `resultado.csv`, XML de respaldo cuando corresponde,
Excel y base JSON al exportar, y un expediente distrital con matriz de
criterios, manifiesto de integridad, informe y guía. Las descargas comprueban
la integridad del paquete y del expediente. Los fallos también conservan
resultados parciales cuando fue posible producirlos.

El diccionario FO-GINF-041 del expediente queda como formato por completar:
este módulo intercambia documentación, no transforma ni inventaría el esquema
físico completo. No confunda los metadatos de una capa con el XLSForm de una
encuesta. Tampoco se publica un formulario de Survey123 mediante este módulo.

La matriz de 44 criterios y sus referencias a DE-GINF-033 proceden del material
aportado. Integrarla no acredita que sea la versión normativa vigente ni que
el contenido diligenciado haya sido aprobado por el Distrito.

## Pruebas reproducibles

Pruebas de API y conservación: `python -m pytest tests/test_metadata_management.py`.
Interfaz: `pnpm --dir web exec playwright test metadata.spec.js`.

Desde el Python de ArcGIS Pro, ejecute:

```powershell
python scripts/validate_metadata_arcgis.py --output C:\SIG\Pruebas
```

Se crea una geodatabase independiente con nombre único. La prueba comprueba
simulación, aplicación, relectura, escala 1:2000, exportación, cinco códigos
de dominio, reimportación sin diferencias y bloqueo por edición posterior.
No utiliza geodatabases de producción.

En esta integración se probó el recorrido a través de la API local con ArcGIS
Pro 3.7.3: 118 cambios simulados, aplicación y relectura, exportación y segunda
simulación sin diferencias. Quedan fuera de esa evidencia los permisos de
una GDB corporativa, la inspección visual de miniaturas y la revisión institucional.

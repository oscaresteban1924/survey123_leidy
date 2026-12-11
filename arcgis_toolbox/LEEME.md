# Survey GINF 7.43 — herramientas nativas de ArcGIS Pro

Esta edición se utiliza desde el panel Geoprocesamiento. Las herramientas no abren la aplicación ni un navegador. Conserva la carpeta completa y el ZIP en otra unidad. El respaldo contiene el software, no tus geodatabases, respuestas, perfiles ni contraseñas.

## Empezar

1. En Catálogo → Cajas de herramientas → Agregar, selecciona `SurveyGINF.pyt`.
2. Ejecuta **01 · Comprobar instalación y respaldo**. Selecciona una carpeta existente para resultados.
3. Usa la categoría correspondiente: Encuestas, Adaptación, Unificación, Metadatos, Diccionarios, ArcGIS Online o Procesamiento y control.
4. La carpeta de resultados y, cuando aplica, la tabla de revisión aparecen como salidas de geoprocesamiento. Puedes añadir la tabla CSV al mapa y abrirla en ArcGIS Pro.

El motor se ejecuta en un proceso Python independiente, sin servidor ni interfaz web. En este equipo se configura el entorno existente. Para otro equipo, instala Python 3.13 y ejecuta `./instalar.ps1` desde PowerShell; requiere Internet para las dependencias. No instales estos paquetes sobre `arcgispro-py3`. La caja detecta `%LOCALAPPDATA%/SurveyGINF/7.43.0/Scripts/python.exe`; también admite seleccionar el ejecutable. ArcGIS Pro debe estar instalado y licenciado para las operaciones de geodatabase.

## Crear y editar encuestas

**Crear o editar encuesta con preguntas y bloques** permite indicar título, propósito, responsable, precisión aprobada y destino. La precisión de 5 m es el valor inicial solicitado para este proyecto, no una regla universal del Distrito. Completa su justificación.

En **Bloques y repeticiones**, añade filas con ID `m_visita`, título, tipo `group` o `repeat` y, si corresponde, el ID del bloque padre. En **Preguntas**, añade `q_nombre`, texto, tipo, bloque, obligatoriedad y opciones separadas por `|`. Los tipos se eligen de una lista e incluyen selecciones, números, fechas, archivos, ubicación, cálculos y campos ocultos.

En **Opciones avanzadas**, indica destino, propiedad y valor. Ejemplos:

| Destino | Propiedad | Valor |
|---|---|---|
| q_nombre | max_length | 80 |
| q_nombre | hint | Escriba el nombre completo |
| q_total | calculation | ${q_cantidad} * ${q_precio} |
| q_detalle | relevant | ${q_respuesta} = 'si' |
| m_visitas | repeat_count | 3 |
| proyecto | audience | organization |

Las propiedades se seleccionan de un catálogo basado en el mismo modelo de la aplicación. Se admiten expresiones, apariencia, restricciones, valores iniciales, mensajes, filtros, listas remotas, traducciones, idiomas y configuración de repeticiones. Los valores compuestos se escriben como JSON; `DISENO_SCHEMA.json` documenta sus estructuras. Las propiedades desconocidas se rechazan, no se ignoran. Los recursos se seleccionan con el explorador: nombres `user_...` y máximo 1 MB por recurso, con los límites originales del diseñador.

Para editar, selecciona el `diseno.json` de una ejecución anterior. Se rellenan los datos y tablas; los ajustes avanzados de las preguntas que conservan su ID se mantienen. Cada ejecución crea una nueva carpeta: la versión anterior no se sobrescribe. Para recuperar una versión, selecciona su diseño. **Importar XLSForm al diseño editable** usa el importador conservador existente y bloquea estructuras que no puede conservar; para esos formularios usa Adaptación.

**Revisar diseño y requisitos** produce el informe y una tabla de preguntas. Esta vista previa es tabular; no reproduce el motor interactivo de Survey123. **Crear plantilla oficial con base distrital** genera la preforma sin requerir una lista de preguntas. Ambos flujos conservan el expediente distrital, campos automáticos y cálculos nativos de X/Y. Los pilotos requieren las pruebas reales de Survey123 antes de uso productivo.

## Adaptar un formulario

1. Ejecuta **Consultar campos y textos editables del XLSForm** con un Excel o ZIP de proyecto.
2. Abre `CAMPOS_EDITABLES.csv` dentro de ArcGIS Pro para consultar hoja, celda, nombre y texto.
3. En **Adaptar formulario**, agrega los cambios en la tabla: hoja, celda (por ejemplo `C8`) y texto nuevo. Indica responsable.
4. Activa agregar únicamente los campos distritales faltantes cuando corresponda. Los campos existentes no se certifican ni se sustituyen silenciosamente.
5. Revisa `CAMBIOS.json`, el XLSForm y el expediente. Los recursos del ZIP se conservan. La ausencia de recursos externos se informa.

## Unificar datos sin perder columnas

1. Si necesitas respuestas Survey123, descárgalas desde ArcGIS Online con la herramienta correspondiente. Mantén separadas las tablas de repeticiones hasta decidir qué entidad se está reuniendo.
2. Ejecuta **Revisar unificación y correspondencias**. Selecciona varios Excel o CSV y confirma que representan la misma clase de registro. Se incluyen las hojas de los archivos; prepara archivos con solo las hojas deseadas si el libro contiene otras entidades.
3. Por defecto se conservan todas las columnas. En correspondencias cambia únicamente las que deben compartir un nombre final. Cada fila identifica archivo, hoja, columna original y nombre final. Para CSV usa `AUTO`.
4. Revisa o configura X/Y y el CRS de cada tabla. La herramienta no adivina sistemas proyectados. Los duplicados se conservan salvo selección expresa de retirar duplicados exactos con justificación.
5. Abre la tabla de vista previa y `VISTA_PREVIA.json`: revisa conteos, valores faltantes, procedencia y advertencias.
6. Ejecuta **Generar una sola tabla desde el plan revisado**, elige `PLAN_UNIFICACION.json` y confirma. Si cambian fuentes o correspondencias, se bloquea hasta volver a revisar.

La salida incluye `tabla_unificada.xlsx`, originales, conciliación por celdas, exclusiones justificadas si existen y diccionario FO-GINF-041. Reunir tablas no equivale a normalizarlas ni aprobarlas: las herramientas de inventario, recetas y normalización mantienen ese flujo adicional cuando se necesita una entrega geográfica estandarizada.

## Metadatos y diccionarios

- **Descargar XML de una geodatabase:** usa el explorador para seleccionar `.gdb` o `.sde`; conserva los XML originales y registra elementos sin metadatos.
- **Exportar metadatos de geodatabase a Excel:** genera el libro y su base de comparación. Conserva juntos el Excel, `.base.json` y las miniaturas.
- **Crear o editar libro de metadatos desde parámetros:** usa un libro existente o deja el campo vacío para la plantilla suministrada. Selecciona hoja y celda de entrada desde fila 5; `Entrada!A5` identifica la capa, `B5` título, `C5` propósito, `D5` descripción. No permite modificar fórmulas ni encabezados. La copia mantiene el formato y las demás partes del Excel.
- **Simular cambios:** no guarda modificaciones en la geodatabase. Revisa el reporte generado.
- **Aplicar simulación revisada:** exige confirmación, el mismo libro, adjuntos, selección y geodatabase. Comprueba que los metadatos no cambiaron desde la simulación. Mantiene los respaldos del motor original.
- **Generar diccionario FO-GINF-041:** lee las capas/tablas seleccionadas. No inventa definiciones temáticas, responsables ni autorizaciones que no están en el esquema. Quedan pendientes de completar y revisar.

## ArcGIS Online dentro de Pro

Deja Perfil vacío para usar la sesión activa de ArcGIS Pro, o selecciona un perfil guardado. No escribas contraseñas en parámetros. La credencial temporal de Pro se transmite solo por la entrada del proceso, no en argumentos, archivos ni historial.

**Buscar elementos** entrega una tabla de título, tipo, propietario e ID. La consulta muestra 50 elementos por página; `ELEMENTOS.json` indica el siguiente inicio. Selecciona ese `ELEMENTOS.json` para elegir elementos por nombre en la lista de selección múltiple de **Descargar XML**, **Descargar proyectos editables** o **Descargar respuestas**. Un elemento sin XML se informa; no se fabrica un metadato inexistente. Estas herramientas son de lectura.

La preparación, aprobación y publicación de versiones siguen disponibles como herramientas de Procesamiento y control. Requieren perfil guardado y los mismos controles de revisión que el CLI. No se publica automáticamente por crear un diseño, unificar o descargar.

## Alcance y respaldo

La caja integra los flujos de procesamiento sin navegador. No replica una interfaz web ni sustituye Survey123 Connect/campo para validar el comportamiento real de captura, GPS, envío y reapertura. La vista previa en Pro es tabular, no un formulario interactivo.

`MANIFIESTO.json` verifica integridad del respaldo; no es firma institucional. El ZIP contiene código Python, interfaz original editable como respaldo, pruebas, scripts, recursos e instalador. El expediente de cada producto permanece pendiente de revisión: generar el archivo no acredita conformidad distrital.

Referencia de sesión de Pro: https://doc.esri.com/en/arcgis-pro/latest/arcpy/functions/getsignintoken.html

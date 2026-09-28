# Crear encuestas con controles de Survey123 Connect — 7.18.0

El constructor incorpora los tipos básicos de XLSForm de Connect y permite configurar propiedades avanzadas. Genera un paquete para abrir y probar en Survey123 Connect. No ejecuta el motor de Esri ni certifica que cualquier expresión escrita sea válida.

## Agregar una pregunta

1. Abra **Crear encuesta → Preguntas del formulario**.
2. Despliegue **Agregar elementos y organizar módulos**.
3. Busque un elemento, por ejemplo «firma», «fecha», «CSV» o «cálculo», o filtre por categoría.
4. Seleccione el módulo de destino y agregue el elemento.
5. Escriba su texto, configure la presentación y, cuando corresponda, sus opciones y límites.
6. Utilice la vista previa para probar respuestas. Los mapas y adjuntos muestran el control previsto; la captura se realiza en Survey123.

El catálogo ofrece texto corto y largo; enteros y decimales; selección única y múltiple; selección desde CSV; escala Likert; clasificación por preferencia; deslizador; fecha, hora y fecha con hora; código de barras; fotografía, firma, dibujo y anotación; audio y archivo; punto, línea y polígono; nota, cálculo y campos ocultos o automáticos.

**Correo de la cuenta** registra el correo del usuario conectado. No es una pregunta para que el encuestado escriba una dirección de correo. Use texto con una restricción XLSForm si necesita ese dato.

## Varios elementos o personas en una encuesta

Agregue un módulo y cambie **Estructura del módulo** a **Registros repetidos**. Las preguntas asignadas al módulo se exportan entre `begin repeat` y `end repeat`.

Deje **Cantidad fija de registros** vacía para permitir agregar registros en Survey123, o indique un número de 1 a 1000. La vista previa permite probar hasta diez registros, conserva sus respuestas por separado y las reinicia al modificar el diseño. Es una muestra interactiva, no la ejecución completa de las reglas de repetición de Esri.

La capa institucional ya tiene el GPS principal. Para guardar otra geometría, colóquela en un módulo repetido. Se permite una geometría almacenada por capa de repetición. Un mapa marcado **No almacenar** puede utilizarse como apoyo, pero su respuesta no se guarda como geometría.

## Cálculos y propiedades avanzadas

Abra **Propiedades avanzadas de Connect** en la pregunta. Encontrará:

- Expresión de cálculo e inserción de referencias a preguntas por su nombre.
- Valor inicial.
- Condición avanzada para mostrar, combinada con la condición guiada mediante `and`.
- Restricción avanzada, combinada con los límites mediante `and`.
- Mensaje de respuesta obligatoria y ayuda ampliada.
- Solo lectura y tipo de almacenamiento compatible.

Los identificadores reales aparecen en el editor como `${q_...}`. Para multiplicar dos respuestas use `${q_cantidad} * ${q_precio}`, sustituyendo los nombres por los identificadores de sus preguntas. No anteponga `=`. Las selecciones se almacenan con códigos `o1`, `o2`, etc., en el orden de las opciones.

La aplicación comprueba referencias existentes, delimitadores y dependencias circulares. Las fórmulas se guardan como texto y nunca se ejecutan como Python o JavaScript en esta aplicación. La comprobación estática no sustituye la compilación y prueba en Connect: sintaxis de funciones, tipos, referencias entre repeticiones y compatibilidad del destino deben revisarse allí.

Las listas «desde CSV» se editan como opciones, una por línea. El generador crea el CSV correspondiente en `media`, mantiene comas, caracteres acentuados y etiquetas, y lo incluye en la comprobación y el manifiesto del paquete.

## Qué comprueba la exportación

Antes de permitir descargar el paquete, se vuelve a leer `encuesta.xlsx`. Se comparan tipos, orden, pertenencia al módulo, aperturas y cierres, cantidad fija de repeticiones, presentación, fórmulas, valores iniciales, condiciones, restricciones, mensajes, almacenamiento y listas. Las listas CSV también se comparan con el diseño. El resultado se incluye en `correspondencia.json`.

La vista previa avisa cuando existen propiedades que no ejecuta. Los campos ocultos y automáticos se enumeran como información de diseño y no se presentan como preguntas al encuestado. No se calculan resultados ficticios ni se simula un envío al portal.

## Estructuras anidadas y páginas

En la configuración de un módulo, seleccione **Contenedor del módulo** para colocarlo dentro de otro grupo o repetición. Puede combinar hasta seis niveles. Por ejemplo: Viviendas → Personas → Visitas. El generador conserva las aperturas, cierres y pertenencia de las preguntas; las preguntas propias del módulo aparecen antes de sus módulos hijos.

Una repetición puede usar una cantidad fija o **Cantidad de registros por expresión**, por ejemplo `${q_cantidad}`. Se bloquean dependencias directas o indirectas de sus propios registros. La expresión se evalúa en Connect, no en esta vista previa. La vista permite hasta diez registros por repetición y limita la adición cuando ya hay cincuenta registros de ejemplo almacenados. Las respuestas de cada registro y sus repeticiones internas permanecen separadas.

Marque **Mostrar este módulo en una página** en módulos del nivel principal. Se exportan `style=pages` y `appearance=field-list`. El selector **Página de ejemplo** permite concentrarse en una página; la navegación definitiva se prueba en Survey123.

## Idiomas y archivos de apoyo

Abra **Idiomas y archivos de apoyo**, agregue el código y nombre del idioma y seleccione el idioma inicial. Se permiten ocho idiomas adicionales al español. Complete **Traducciones** en cada pregunta o módulo. Las opciones deben conservar su orden; los textos vacíos utilizan el español como respaldo. Los textos institucionales mantienen ese respaldo en todas las columnas de idioma.

Puede cargar PNG, JPEG, MP3, MP4, CSV y JavaScript: hasta 12 archivos, 1 MB por archivo y aproximadamente 3 MB en conjunto. El editor muestra el nombre normalizado `user_...` que debe emplear en las expresiones. Seleccione imágenes y audio desde **Medios de apoyo**. El video de apoyo no se reprodujo en la prueba real de Connect: su referencia bloquea la exportación y puede retirarse conservando el archivo. Para recibir videos de los encuestados, utilice una pregunta de archivo. Los CSV y scripts deben estar en UTF-8. El paquete incluye los scripts en `scripts` y los demás recursos en `media`.

Los recursos JavaScript solo se empaquetan: esta aplicación no los ejecuta. Para una función propia puede escribir `pulldata('@javascript','user_math.js','double',${q_numero})` después de cargar el archivo correspondiente. Para CSV cargados use su nombre sin extensión como primer argumento de `pulldata`. Los permisos y el funcionamiento de las funciones deben probarse en el cliente de destino.

## Opciones dependientes y servicios ArcGIS

En **Opciones que dependen de otra respuesta**, seleccione una pregunta anterior de selección única y relacione cada opción con una respuesta principal. Por ejemplo, cada barrio corresponde a una comuna. La vista previa filtra las opciones y borra una selección que deja de ser válida al cambiar la respuesta principal. Se conserva el código de cada opción, incluso cuando cambia la lista visible. El XLSForm incluye `choice_filter` y el atributo de relación, también en los CSV generados.

En **Lista dinámica desde una capa ArcGIS**, active la consulta y escriba la URL HTTPS de una capa FeatureServer o MapServer, sus campos de código y etiqueta y, opcionalmente, el campo y la pregunta que la filtran. Se exige el destino **Aplicación de campo clásica (Connect)**. La URL no puede contener tokens, contraseñas ni parámetros de consulta. La aplicación genera la expresión `search` y no consulta el servicio. La vista previa informa dónde se cargarán las opciones; disponibilidad, autenticación y resultados se prueban en Survey123.

Las traducciones de opciones en CSV requieren un destino de campo; para web utilice opciones internas. Los perfiles **Mobile de nueva generación**, **Web**, **Híbrido** y **Aplicación de campo clásica** son distintos. Seleccione el cliente que realmente usará.

## Comprobaciones adicionales y alcance

La lectura de correspondencia también comprueba padres de módulos, expresiones de cantidad, páginas, todas las columnas de idioma, filtros, configuración de servicios y contenido exacto de archivos de apoyo. Los errores bloquean la exportación.

No se declara equivalencia completa con Connect. Siguen fuera del editor especializado las configuraciones arbitrarias de todas las columnas XLSForm, todos los parámetros de `search`, todos los tipos de `pulldata`, medios diferentes por idioma y la edición avanzada de conexiones y publicación. La vista previa no ejecuta el motor de expresiones de Esri ni garantiza una apariencia idéntica entre clientes.

La importación XLSForm conserva su alcance básico anterior: rechaza propiedades que no puede reconstruir. Ampliar la creación no significa que el importador ya pueda reconstruir cualquier libro de Connect. Conserve diseños avanzados mediante JSON o utilice el flujo de adaptación para encuestas existentes.

Los controles de compatibilidad distinguen los perfiles configurados en la aplicación; «Mobile» corresponde al perfil de nueva generación y no a una garantía de soporte en todas las versiones de la aplicación de campo. Pruebe el cliente y la versión que usará el proyecto.

## Referencias de Esri

- [Tipos de pregunta](https://doc.arcgis.com/en/survey123/create/main/question-types-overview.htm).
- [Repeticiones](https://doc.arcgis.com/en/survey123/create/main/xlsformrepeats.htm).
- [Fórmulas](https://doc.arcgis.com/en/survey123/create/main/xlsformformulas.htm).
- [Geometrías](https://doc.arcgis.com/en/survey123/create/main/geotracegeoshape.htm).
- [Deslizador y parámetros](https://doc.arcgis.com/en/survey123/create/main/range.htm).

- [Listas en cascada](https://doc.arcgis.com/en/survey123/create/main/xlsformcascadingselects.htm).
- [Listas y servicios dinámicos](https://doc.arcgis.com/en/survey123/create/main/multiplechoice.htm).
- [Idiomas y columnas XLSForm](https://doc.arcgis.com/en/survey123/create/main/xlsformessentials.htm).
- [Configuración del formulario](https://doc.arcgis.com/en/survey123/create/main/xlsformsettings.htm).


### Organización por páginas

Al activar páginas en un módulo principal, la encuesta completa usa este modo: cada módulo principal constituye una página y las preguntas generales se agrupan en páginas propias. Los módulos hijos permanecen dentro de su sección. Esta normalización evita preguntas fuera de páginas y conserva las repeticiones.

# Módulos, elementos y correspondencia con Survey123 — 7.16.0

Esta guía describe la base de módulos introducida en 7.16.0. La versión 7.17.0 añade repeticiones, cálculos y nuevos controles: consulte [Constructor Connect](CONSTRUCTOR_CONNECT.md) para el alcance actualizado.

## Crear por temas
En el paso Preguntas, abra **Agregar elementos y organizar módulos**. Pulse Agregar módulo, escriba su nombre y una descripción opcional. En **Agregar nuevos elementos en**, elija el destino. Después pulse el tipo de elemento que necesita; el editor abre y enfoca el elemento nuevo.

Puede agregar texto corto, texto largo, selección única, selección múltiple, enteros, decimales, fecha, hora, fotografía y nota informativa. Las notas no solicitan respuesta y no pueden marcarse como obligatorias. El texto largo se exporta como texto con apariencia multiline. Una selección única se exporta como lista desplegable mediante apariencia minimal. Las imágenes se capturan en Survey123; la vista previa solo muestra su ubicación.

Para mover un elemento, cambie **Módulo del elemento**. Las flechas de la pregunta cambian su posición dentro del módulo. Las flechas del módulo desplazan su bloque completo. El editor rechaza movimientos que colocarían una pregunta condicional antes de la pregunta que la activa. Antes de quitar un módulo, reasigne sus elementos. Los módulos vacíos o sin nombre bloquean la generación hasta completarlos o quitarlos.

Los elementos sin módulo aparecen primero; después los módulos, en el orden mostrado. El constructor admite hasta 20 módulos y 100 elementos propios. Son grupos simples, sin anidamiento ni repetición. Las estructuras repetidas, cálculos libres y reglas compuestas continúan fuera del alcance del constructor.

## Qué se exporta
| Diseño | XLSForm |
|---|---|
| Nombre | settings.form_title |
| Objetivo | note design_introduction |
| Módulo | begin group / end group, con título y ayuda |
| Texto corto | text sin apariencia adicional |
| Texto largo | text, appearance=multiline |
| Una opción | select_one, appearance=minimal |
| Varias opciones | select_multiple |
| Nota | note sin obligatoriedad |
| Hora | time |
| Condiciones | relevant, incluidas condiciones de los antecesores |
| Límites y mensajes | constraint y constraint_message |

También se incorporan los campos territoriales y de captura automática del perfil. La vista previa describe esos campos en un panel; no reproduce sus controles reales.

El diseño admite texto plano. Se bloquean etiquetas HTML y referencias ${...} en textos visibles para evitar que Survey123 interprete instrucciones que la vista previa no representa. El límite predeterminado de 255 caracteres de texto se expresa también como restricción, además del tamaño de almacenamiento. Los valores configurados de longitud amplían ese almacenamiento cuando corresponde.

## Comprobación antes de descargar
El constructor guarda encuesta.xlsx, vuelve a leer ese archivo y lo compara con el diseño normalizado. Comprueba el título, la introducción, identificadores, orden, módulos, tipos, textos, ayudas, obligatoriedad, apariencia configurada, opciones y códigos, condiciones, restricciones, mensajes y longitud de almacenamiento. Si detecta una diferencia, no crea el ZIP.

El paquete incluye **correspondencia.json**: resultado, diferencias, número de módulos y elementos comprobados, alcance y SHA-256 del XLSForm. Es un control estructural; su huella no es una firma digital. Los paquetes anteriores sin este control muestran un aviso y permiten **Regenerar y comprobar XLSForm**, conservando el paquete anterior.

## Lo que no garantiza
No se ejecuta el motor de Survey123 dentro de esta aplicación. El control no valida visualmente el formulario publicado ni demuestra que GPS, cámara, permisos, JavaScript y envío funcionen en un dispositivo. Tampoco garantiza equivalencia de fuentes, tamaños, espaciado, controles nativos, navegación o paginación entre aplicaciones. La vista previa no es una imagen del resultado real de Survey123.

## Aceptación de una plantilla
1. Genere el paquete y confirme el resultado de correspondencia.
2. Abra encuesta.xlsx en Survey123 Connect y copie media y scripts según LEEME.md.
3. Compare introducción, módulos, orden, textos y opciones con el diseño.
4. Recorra todas las condiciones; pruebe límites, preguntas obligatorias y respuestas vacías.
5. Pruebe los destinos configurados: aplicación de campo, navegador o ambos. Incluya GPS, cámara, permisos, recuperación y envío.
6. Registre versión de Survey123, dispositivo, resultados y evidencias en la ficha de la versión. Resuelva diferencias antes de aceptar o utilizar la encuesta.

## Referencias oficiales
- [Grupos y páginas](https://doc.arcgis.com/es/survey123/create/main/xlsform-groups-pages.htm)
- [Apariencias](https://doc.arcgis.com/en/survey123/create/main/xlsformsappearance.htm)
- [Tipos de pregunta](https://doc.arcgis.com/en/survey123/create/main/question-types-overview.htm)

## Verificación del desarrollo
`tests/test_design_modules.py` abre archivos generados y comprueba grupos y propiedades. También altera columnas deliberadamente para comprobar la detección de divergencias y verifica que una discrepancia impida empaquetar. `web/e2e/modules.spec.js` recorre creación de módulos, elementos, vista previa y descarga. Estas pruebas no sustituyen la aceptación en Survey123.

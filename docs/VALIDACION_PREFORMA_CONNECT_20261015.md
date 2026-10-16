# Validación de la preforma en Survey123 Connect

Fecha: 15/10/2026. Connect instalado: 3.24.31.0. Código probado: `eaae10f`.

Resultado: apertura, conversión y edición básica comprobadas en la aplicación real. El cumplimiento distrital integral permanece pendiente.

## Prueba realizada

Se generó una preforma con `connect_template.build_template`, la misma función que usa el módulo, con manzana incluida y precisión de ensayo de 5 metros. Se importó mediante **New survey → File** en una encuesta local nueva denominada **Validacion preforma 20261015**. Se copiaron `media` y `scripts` a la carpeta creada por Connect, como indican las instrucciones del paquete.

Connect convirtió el XLSForm sin mostrar errores y abrió el archivo en Excel. En el bloque «Preguntas del proyecto» se cambió la nota a tipo `text` (A50) y su etiqueta (C50) a «Describa el resultado de la visita de prueba». Se guardó desde Excel. Connect reconvirtió el archivo y mostró la pregunta, que admitió una respuesta sintética.

La comparación posterior confirmó que las filas de la base y la hoja `choices` permanecieron idénticas. El XML generado contiene la etiqueta nueva y es XML válido. Las carpetas de recursos coinciden con el paquete original.

Al seleccionar Popular aparecieron sus barrios. La ubicación mostraba una precisión superior a los 5 metros configurados y un aviso de incumplimiento. Al pulsar la comprobación local, Connect regresó al control de ubicación. No se publicó la encuesta ni se enviaron respuestas al portal.

## Contraste con el estándar

Se volvió a descargar el [DE-GINF-018 V4 indicado por el usuario](https://www.medellin.gov.co/Isolucion/BancoConocimiento4AlcaldiaMedellin/8/84bac758571845d1872bda4ac53f7fd9/DE-GINF-018EstndaresbsicosparamanejodeInformacinGeogrfica_V4.docx). Su SHA-256 coincide con el contraste documental anterior: `7505a995e428e0e2ac2e8fa27afdae140f37f49313c2aa6e9dcc083bc5bc63ad`.

Se verificó la presencia de los atributos del apartado 10.4: ID, comuna, barrio, longitud, latitud, X/Y, fecha, horas de inicio y fin, dispositivo, manzana y observaciones. El archivo incluye coordenadas geográficas redondeadas a seis decimales, cálculo X/Y mediante el recurso de Origen Nacional, metadatos de inicio/fin y GPS obligatorio de solo lectura.

Esto verifica la configuración, no la exactitud ni los valores almacenados en un servicio. Los 5 metros son un parámetro de ensayo, no una exigencia universal del Distrito.

## Pendientes y hallazgo documental

- El `LEEME.md` del paquete aún enlaza un PDF anterior; debe unificarse con el DOCX de referencia. No impidió la apertura.
- Validar en campo la precisión aceptable, X/Y, dispositivo y tiempos, y obtener autorización del responsable para el uso de captura móvil.
- Verificar envío, reapertura y valores persistidos en la capa, además de los productos, metadatos, diccionario y calidad exigidos para la entrega.
- Los controles del formulario no impiden modificar el reloj o manipular la ubicación a nivel del sistema operativo.
- Cambiar otras fórmulas, nombres, tipos o recursos exige repetir la validación. Esta prueba no garantiza cualquier edición posterior.

Evidencia estructurada con huellas y resultados: [VALIDACION_PREFORMA_CONNECT_20261015.json](../audit/VALIDACION_PREFORMA_CONNECT_20261015.json). La copia editable queda en `C:/Users/ingos/ArcGIS/My Survey Designs/Validacion preforma 20261015`. No se incorporaron capturas con ubicación del equipo ni contenido de otras ventanas al repositorio.

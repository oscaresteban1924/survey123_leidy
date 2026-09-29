# Validación local de Survey123 Connect — 28 de septiembre de 2026

Entorno: Windows, Survey123 Connect 3.24.31.0. Aplicación revisada: 7.27.0; corrección: 7.27.1. Se creó el proyecto local independiente `Validacion GINF 7.27 local`, con 13 preguntas sintéticas exportadas por `build_pilot`. No se publicó ni se enviaron respuestas durante esta validación.

## Resultados observados

| Caso | Resultado y alcance |
| --- | --- |
| Importar XLSForm generado | Conversión completada y formulario abierto en Connect, tanto antes como después de la corrección. |
| Tabla compartida | Filas Puerta y Ventana, columnas Bueno/Malo; selección independiente en ambas filas. |
| Máscara 0000 | Al escribir AB12x345 quedó 1234. Se rechazaron letras y dígitos excedentes. |
| Calculadora | Abrió el teclado de calculadora; se cambió la cantidad de 2 a 5. |
| Obligación condicional | Al superar 3 apareció el asterisco de respuesta obligatoria. No se verificó el bloqueo del envío. |
| Solo lectura condicional | El control cambió de editable a deshabilitado al superar 3. |
| Visibilidad conservando dato | Al superar 3 apareció el control con DATO_CONSERVADO. En la continuación se editó a DATO_CONSERVADO_EDITADO, se ocultó con cantidad 2 y se recuperó intacto al volver a 5. Pendiente persistencia tras guardar/enviar. |
| Advertencia en entero | Fallo reproducido: con -1 y condición `. >= 0` no apareció el mensaje. La conversión conservó las propiedades, pero el control no mostró el aviso. |
| Advertencia en punto del mapa | Con posición ficticia 6, -75 y condición `1 = 0`, Connect mostró borde amarillo y «PRUEBA: revise la ubicacion.». [Evidencia](../audit/connect-727-advertencia-ubicacion.png). |

Evidencias: [tabla](../audit/connect-727-tabla.png), [máscara](../audit/connect-727-mascara.png), [condiciones](../audit/connect-727-condiciones.png), [advertencia incompatible](../audit/connect-727-advertencia-incompatible.png).

## Corrección aplicada

Las columnas `bind::esri:warning` y `bind::esri:warning_message` corresponden a advertencias de calidad de ubicación en preguntas geopoint. El navegador no admite estas expresiones de calidad de ubicación. Referencia: [documentación oficial de Esri](https://doc.arcgis.com/en/survey123/create/main/geopoints.htm).

La versión 7.27.1 bloquea la exportación de esas advertencias en otros tipos de pregunta y en destino WEB. El editor solo ofrece su configuración para Punto en el mapa. Un diseño heredado conserva su condición y mensaje, presenta una explicación y permite retirarlos expresamente. Para avisos de otros datos se indica usar una nota con condición de visibilidad; para impedir valores inválidos, una restricción.

## Reproducción y pruebas automáticas

Ejecutar `.venv/Scripts/python.exe scripts/validate_connect_727.py` desde el repositorio. El script genera un paquete local y su diseño, sin publicar. La versión actual del caso usa una advertencia geopoint con condición siempre falsa y coordenadas ficticias 6, -75; no representa la ubicación de una persona. El fallo original de la advertencia numérica queda cubierto por pruebas de rechazo de exportación.

- 297 pruebas Python aprobadas; dos avisos de obsolescencia de dependencias de pruebas.
- Dos pruebas Playwright aprobadas: configuración y recuperación de advertencia heredada.
- Compilación del frontend y generación del paquete 7.27.1 completadas.
- Instalación aislada del wheel aprobada: `WHEEL_INSTALL_SMOKE_OK 7.27.1`.

## Pendientes antes de aprobar una encuesta para producción

1. Capturar y enviar respuestas en cada destino real solicitado: aplicación clásica, Mobile o navegador. Connect no prueba todos los destinos.
2. Verificar persistencia, valores guardados, nombre de instancia y alias en la capa publicada.
3. Probar geocodificación con el localizador de la organización, conectividad y configuración aplicables.
4. Capturar imágenes múltiples/anotadas, adjuntar documentos y comprobar extensiones; grabar audio y comprobar duración/tamaño reales.
5. Editar respuestas enviadas desde la bandeja de entrada y verificar permisos, consultas y cambios en registros repetidos.
6. Probar operación sin conexión, precisión GPS y comportamiento con datos incompletos o límites alcanzados.
7. Completar el expediente distrital y la aprobación del responsable conforme a los lineamientos aplicables.

Esta prueba es una validación funcional parcial con evidencia. No certifica paridad completa con Survey123 Connect, compatibilidad universal ni cumplimiento distrital automático.


## Continuación: adjuntos, repeticiones y conservación de respuestas

Pruebas realizadas en la misma vista previa local de Connect, sobre el caso 7.27.1. No se modificó código de la aplicación ni se enviaron respuestas al portal.

| Caso | Resultado observado | Límite de la evidencia |
| --- | --- | --- |
| Filtro de documentos | El selector mostró `Files (*.pdf *.docx)`. | No se comprobó rechazo de un archivo con extensión alterada ni validación del contenido. |
| Adjuntar PDF | Se agregó un PDF sintético válido de 604 bytes y apareció como `prueba.pdf`. | Pendiente envío, descarga y comparación de integridad desde la capa. |
| Imagen con anotaciones | Se abrió la cámara y luego el editor de anotaciones; al confirmar apareció un JPG con contador 1 de 1. | La imagen capturada fue negra. No se considera validada la calidad de cámara, las marcas de anotación ni varias imágenes. |
| Registros repetidos | Se crearon A y B, con textos diferentes; al regresar del registro 2 al 1 se conservó REGISTRO_A_SINTETICO. | No prueba edición desde bandeja de entrada ni persistencia remota. |
| Ocultar y mostrar | Se editó el valor, se cambió cantidad de 5 a 2 y de nuevo a 5; volvió DATO_CONSERVADO_EDITADO. | No prueba reapertura después de guardar o reiniciar. |

Evidencias: [PDF adjunto](../audit/connect-727-pdf.png), [registro B](../audit/connect-727-registro-b.png), [registro A conservado](../audit/connect-727-registro-a.png), [dato oculto](../audit/connect-727-dato-oculto.png), [dato recuperado](../audit/connect-727-dato-recuperado.png).

### Bloqueo de la validación automatizada en portal

Se ejecutó `scripts/validate_arcgis_staging.py` en modo de diagnóstico, sin preparar ni publicar. Resultado: BLOCKED, sin acciones remotas. Faltan el SDK ArcGIS en el entorno Python del proyecto y la configuración local del perfil y formulario de staging. La sesión abierta en Connect no sustituye ese perfil del script. Esto no demuestra que la cuenta carezca de acceso al portal.

Para continuar ese flujo se necesita configurar el perfil local y un formulario de pruebas de propiedad del usuario, con los campos que valida `scripts/validate_arcgis_staging.py`. No se deben guardar contraseñas ni tokens en el repositorio. La instalación del SDK es independiente de ArcPy.

Siguen pendientes los ensayos de campo y destinos indicados arriba: audio, cámara funcional, múltiples imágenes, geocodificación, envío, descarga, edición desde bandeja de entrada y operación sin conexión. Ninguno se marca aprobado por haber convertido correctamente el XLSForm.

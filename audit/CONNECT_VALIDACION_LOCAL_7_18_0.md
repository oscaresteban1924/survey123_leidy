# Validación real en Survey123 Connect — 28 de septiembre de 2026

Se importó el XLSForm generado por el constructor en el proyecto local `Validacion GINF 7.18 - 20260928`. Esta ejecución sustituye el intento previo que no logró completar la importación.

## Error encontrado y corregido

Connect rechazó inicialmente el formulario multilingüe con `XLSForm conversion failed` y un valor de tipo dict asociado a `English (en): Registrar hogares`. El exportador mezclaba columnas de texto sin idioma con columnas explícitas para español e inglés.

Se corrigió el generador para conservar únicamente las columnas calificadas por idioma en survey y choices cuando hay traducciones. La transformación se ejecuta después de construir el diccionario y las fórmulas institucionales para evitar índices de columna desactualizados. La verificación de correspondencia ahora rechaza columnas ambiguas. Se añadió una prueba de regresión que introduce deliberadamente esa alteración.

Primero se verificó la hipótesis sobre una copia de prueba. Después se regeneró el paquete desde el código corregido y se reemplazó el XLSForm del proyecto local: Connect volvió a convertirlo correctamente. El resultado no depende de una reparación manual del archivo final.

## Resultados observados en el motor real

| Caso | Resultado |
| --- | --- |
| Conversión del XLSForm regenerado | Correcta; abrió el formulario |
| Idioma inicial inglés | City, District, People y Name visibles |
| Cambio a español | Ciudad, Sector, Personas y Nombre visibles |
| Selección dependiente desde CSV | Medellín muestra únicamente Norte; en inglés North |
| Cantidad de viviendas por expresión | Introducir 2 y salir del campo genera indicador 1 de 2 |
| Repetición anidada Personas | Se agregaron dos personas en la primera vivienda |
| Independencia de respuestas | Al volver de la segunda persona, se conservó Persona de prueba A |
| Campos obligatorios | Impiden navegar/agregar otra persona si Nombre está vacío |
| Precisión GPS | Connect marca error cuando la precisión supera el umbral configurado de 5 m |

Evidencia sin coordenadas: [captura de Connect](connect-real-20260928.png).

## Pruebas automatizadas de la corrección

`python -m pytest -q`: 249 aprobadas, 5 omitidas; dos avisos de obsolescencia de dependencias. Las pruebas específicas de extensiones: 24 aprobadas.

## Alcance pendiente

Esta prueba no certifica todas las funcionalidades de Survey123 Connect. No se publicaron servicios ni se enviaron respuestas al portal. Falta recorrer exhaustivamente los 26 tipos de pregunta, todas las apariencias, expresiones especializadas, scripts, recursos audiovisuales, servicios remotos, captura en dispositivos y trabajo sin conexión. La fidelidad visual de múltiples páginas tampoco queda demostrada: este caso mostró una única página y navegación propia de las repeticiones.

La corrección se incorporó posteriormente en los distribuibles 7.18.1. La prueba ampliada está documentada en CONNECT_VALIDACION_7_18_1.md. Los diseños existentes no fueron modificados.

Referencia: [Idiomas de XLSForm en la documentación de Esri](https://doc.arcgis.com/es/survey123/create/connect/xlsformmultiplelanguagesupport.htm).

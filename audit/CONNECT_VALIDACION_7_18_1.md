# Validación ampliada en Connect — 7.18.1

Fecha: 28 de septiembre de 2026. Proyecto local: `Validacion GINF 7.18 - 20260928`.

## Resultado

Connect convirtió y abrió el formulario final generado por `scripts/build_connect_validation.py`: 58 preguntas propias, los 27 tipos del catálogo, 26 variantes de apariencia y tres módulos de página. Se comprobó la presencia de las 58 preguntas en el XForm generado por Connect, sin ausencias. Esto comprueba compilación y estructura, no certifica la captura de todos los dispositivos ni todas las combinaciones posibles.

## Pruebas funcionales observadas

- Cálculo XLSForm: entrada inicial 3 produce 6; cambiar a 4 y salir del campo produce 8.
- JavaScript empaquetado: `pulldata('@javascript',...)` produce los mismos resultados 6 y 8.
- Condición `relevant`: la pregunta oculta con 3 aparece con 4.
- Idiomas, listas CSV dependientes y repeticiones anidadas: resultados de la primera prueba en CONNECT_VALIDACION_LOCAL_7_18_0.md.
- Páginas: navegación real entre 1, 2 y 3. Los campos sin grupo de página aparecen en todas las páginas; es una diferencia respecto de una composición visual exclusiva por página que debe considerarse al diseñar.
- Imagen de apoyo PNG: visible. Audio MP3: control de reproducción visible; no se certifica aquí la salida acústica.
- Firma: una línea ficticia trazada y aceptada se incorpora como imagen al formulario.
- Se observaron controles de rango, ranking, geometrías, teclado numérico, spinner, selección horizontal, dibujo y firma. Su compilación no sustituye pruebas de captura exhaustivas.

Evidencias: `connect-calculation-20260928.png`, `connect-signature-20260928.png`, `connect-7181-fixture.json` y `connect-7181-compiled.json`. No se guarda el XForm con respuestas, ubicación o identidad del usuario en el repositorio.

## Fallos corregidos

1. Idiomas: se eliminan las columnas de texto ambiguas sin idioma cuando existen traducciones. El archivo regenerado compila en Connect.
2. Video de apoyo: el MP4 se incluía en el XML, pero Connect omitía su reproducción, incluso como único medio de una nota. Se retiró el selector de video y se bloquea su referencia al exportar. Los diseños anteriores pueden retirar la referencia mediante un botón y conservar el archivo. Una pregunta de archivo permite solicitar videos como adjuntos; eso no equivale a mostrar un video de apoyo.

La prueba automatizada del navegador verifica que retirar una referencia heredada conserva el archivo. La API también bloquea la exportación, aunque se omita el editor.

## Pruebas automatizadas

- Python: 251 aprobadas, 5 omitidas (PySide6 ausente); dos avisos de obsolescencia.
- Navegador: 24 pruebas generales aprobadas y una prueba adicional de recuperación de video aprobada.
- Compilación web y diferencias de Git verificadas.
- Contenido del wheel cotejado byte a byte con el código y frontend actuales.

## Paquete

Se generaron ZIP y wheel 7.18.1, con el frontend recompilado y las correcciones. La instalación en un entorno limpio terminó con `WHEEL_INSTALL_SMOKE_OK 7.18.1`. `selftest.py`: `SELFTEST_OK 7.18.1`.

## Pendientes externos y límites

Se publicó realmente desde Connect 3.24.31 en el portal ingenieriaudea.maps.arcgis.com. Se verificaron los cuatro elementos creados (formulario, servicio, vista y mapa) dentro de la carpeta Pruebas indicada por el usuario. No se enviaron respuestas. El SDK ArcGIS sigue sin estar configurado para automatizar staging; esta publicación se realizó mediante la interfaz de Connect.

Quedan pendientes los servicios dinámicos remotos, envío y recuperación de respuestas, adjuntos en el portal, captura real de cámara/micrófono/códigos y geometrías, trabajo sin conexión y las variantes no recorridas interactivamente. No se declara equivalencia total con Survey123 Connect ni cumplimiento institucional certificado.

## Reproducción

Desde la raíz: `python -m scripts.build_connect_validation`. Opcionalmente, `--media-directory` recibe una carpeta con `user_sample.png` y `user_sample.mp3`. Copiar `media` y `scripts` del paquete al proyecto de prueba de Connect antes de convertir el XLSForm. Este script no modifica proyectos ni publica.

Referencias: [medios de apoyo en Connect](https://doc.arcgis.com/en/survey123/create/connect/styleyourform.htm), [repeticiones y páginas](https://doc.arcgis.com/en/survey123/create/main/xlsformrepeats.htm).

## Publicación y comprobación web del 28 de septiembre

- Formulario: `80135895edb84a8c90ae228fdc71bd99`.
- Servicio: `894e03b6a4104e7682f00a3a59d3fb41`; cuatro capas (principal, punto, línea y polígono).
- Vista: `6dc1307b1502469fbbecce459108f7d6`.
- Mapa: `2c0d1fa2a462431c86182b7840b28eb0`.
- Destino verificado: Pruebas, `64a232a44fc2449ba85808305e5ced36`.
- La encuesta web carga y muestra 6 tanto para el cálculo como para el JavaScript con entrada 3. Muestra 10 páginas, frente a las 3 observadas en Connect: no debe prometerse identidad visual entre clientes.
- El GPS institucional es obligatorio y de solo lectura. Sin ubicación del navegador, Siguiente muestra «Esta pregunta es obligatoria» y el aviso de ubicación no disponible. Los controles de latitud y longitud están deshabilitados. No se introdujo ni envió ubicación real. El envío sintético completo queda bloqueado en este punto.
- Analyze de Connect: cero errores críticos, dos advertencias sobre coord_x/coord_y y seis avisos informativos. Las funciones de proyección revisadas devuelven números y los campos se declaran Double; falta comprobar su persistencia con un envío real antes de cerrar esas advertencias.
- Evidencia: `connect-portal-published-20260928.png`; detalle estructurado y mensajes completos de Analyze en `connect-portal-preflight-20260928.json`.

La publicación no acredita la recepción de respuestas, adjuntos, operación sin conexión ni equivalencia completa con Connect. Próximo paso: usar una variante de prueba explícitamente identificada que permita coordenadas sintéticas, o realizar captura autorizada desde un dispositivo con GPS.

## Actualización posterior: envío sintético

Se completaron dos envíos reales con la variante sintética y se revisaron datos y adjuntos en ArcGIS. El bloqueo GPS descrito arriba corresponde a la versión original y al intento inicial. El informe vigente de persistencia, incidencias y pendientes es [CONNECT_PORTAL_E2E_20260928.md](CONNECT_PORTAL_E2E_20260928.md). No se modificaron las restricciones del generador de producción.


Actualización final del 28/09/2026: cuatro envíos sintéticos, paginación corregida,
puntos hijos y polígono recuperados, contraste con documento oficial y paquetes
reconstruidos. El detalle vigente está en CONNECT_PORTAL_E2E_20260928.md y
CONTRASTE_DE_GINF_018_V4_20260928.md; las limitaciones históricas de arriba
corresponden al estado de cada ensayo.

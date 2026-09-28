# Constructor Survey123 Connect — 7.18.0

## Cambios de esta entrega

- Grupos y repeticiones anidados hasta seis niveles; orden canónico de preguntas y comprobación de padres, ciclos y alcance de referencias.
- Cantidad de registros mediante expresión, con detección de dependencias directas e indirectas de los propios registros.
- Páginas en módulos principales y selector de página en la vista previa.
- Hasta ocho idiomas adicionales, etiquetas y mensajes de preguntas, módulos y opciones; idioma inicial y respaldo español.
- Listas dependientes internas o CSV, conservando códigos y relaciones al filtrar. La vista previa descarta respuestas que dejan de ser válidas.
- Configuración de listas dinámicas de capas HTTPS ArcGIS para el perfil FIELD. No se consulta el servicio desde el servidor ni la vista previa.
- Recursos PNG/JPEG, MP3/MP4, CSV y JavaScript. Se validan nombres, tamaño y referencias, se empaquetan y se coteja su contenido. No se ejecutan scripts.
- Lectura de correspondencia ampliada a todas estas propiedades y recursos. Pruebas de alteración del archivo exportado.
- Respuestas independientes en repeticiones anidadas, cambio de idioma, medios de apoyo y ajuste de controles en móvil.
- Compatibilidad con huellas de diseños anteriores sin propiedades nuevas.

## Validación

- Python: 247 pruebas aprobadas; 5 omitidas porque PySide6 no está instalado. Dos avisos de obsolescencia de dependencias de pruebas.
- Navegador: 24 pruebas aprobadas; se volvió a comprobar el flujo anidado después de corregir la validación de preguntas cuya condición depende de otro módulo. La suite general registró un cierre de conexión Windows 10054 sin fallos de pruebas.
- Regresión final Python: 64 pruebas específicas aprobadas, incluida la dependencia circular mediante un módulo hijo.
- Compilación web y generación del ZIP y wheel 7.18.0 correctas; diferencias de formato comprobadas con `git diff --check`.
- Instalación limpia del paquete definitivo aprobada: WHEEL_INSTALL_SMOKE_OK 7.18.0, sin ArcPy. Se comprobó además la igualdad de contenido entre el wheel y los archivos fuente y web compilados.
- Resultados completos en extensions-python.txt, extensions-browser.txt y extensions-wheel.txt. La captura extensions-preview-mobile.png corresponde a la prueba interactiva de registros anidados.

## Límites comprobados

La entrega inicial no ejecutó Survey123 Connect ni publicó en un portal ArcGIS. El 28 de septiembre se completó una prueba local real y se corrigió un fallo multilingüe; véase CONNECT_VALIDACION_LOCAL_7_18_0.md para resultados y alcance pendiente. La correspondencia del XLSForm es una comparación estructural y de contenido, no una certificación de ejecución o apariencia. Los servicios, credenciales de destino, fórmulas, scripts y capacidades del cliente requieren prueba real. La importación de XLSForm mantiene su alcance conservador anterior. Consulte docs/CONSTRUCTOR_CONNECT.md para instrucciones, límites de recursos y funciones especializadas fuera del editor.

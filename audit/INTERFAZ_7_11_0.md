# Interfaz y experiencia de usuario — 7.11.0

## Cambios implementados

La pantalla de inicio prioriza adaptar y copiar formularios, la tarea principal indicada por el usuario. Presenta los requisitos de entrada y un recorrido de tres etapas antes de comenzar. Crear desde cero y continuar trabajo tienen una jerarquía secundaria explícita.

Las adaptaciones guardadas se presentan en tarjetas con búsqueda por nombre o identificador y acceso directo para retomarlas. La acción «Continuar trabajo» conduce al borrador disponible o a la adaptación guardada cuando no existe borrador. Los resultados de consulta distinguen carga, ausencia de proyectos, búsqueda sin coincidencias y fallo del servicio; el fallo permite reintentar sin presentar datos vacíos como definitivos.

La adaptación local muestra cuatro pasos: importar, adaptar, revisar y preparar copia. La carga de archivos explica los formatos admitidos y la conservación del original. Se mejoran contraste, espaciado, selección activa y presentación de formularios.

En móvil, todas las secciones mantienen etiquetas visibles y botones táctiles. Se incorpora un enlace para saltar al contenido, se mueve el foco al encabezado al navegar y se respeta la preferencia de movimiento reducido.

Los errores permanecen visibles hasta cerrarlos; los avisos de éxito duran 6,5 segundos y también pueden cerrarse. Respaldo y recuperación se agrupan en una sección desplegable para reducir la cantidad de opciones simultáneas. El seguimiento presenta una explicación compacta mientras no hay versiones.

## Validación

- Compilación React de producción completada.
- 17 pruebas de navegador aprobadas, incluidos los recorridos anteriores.
- Nuevas pruebas: búsqueda y continuación de adaptación; foco por teclado; ausencia de desbordamiento a 390 y 768 px; consulta fallida y reintento; permanencia y cierre de errores.
- Revisión visual de las capturas de escritorio y móvil.
- Wheel y paquete Windows 7.11.0 generados; comprobación de instalación en entorno limpio registrada en interface-7110-wheel.txt.
- No se realizaron sesiones de usabilidad con personas externas ni se modificó la autorización institucional.

## Evidencia

- interface-7110-browser.txt
- interface-7110-build.txt
- interface-7110-wheel.txt
- inicio-7110-escritorio.png
- inicio-7110-movil.png
- adaptacion-7110-movil.png

El paquete instalable se encuentra en dist/survey-ginf-7.11.0-windows.zip. Los cambios de esta versión permanecen locales; la solicitud de cambios de GitHub creada anteriormente corresponde a 7.10.0.

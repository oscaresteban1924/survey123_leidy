# Replanteamiento de la interfaz — 7.12.0

El diseño anterior exigía recorrer una presentación extensa para llegar al trabajo. Esta versión elimina ese recorrido y organiza la pantalla como una aplicación de gestión de formularios.

## Cambios

- Importación directa: seleccionar un XLSForm o ZIP desde el inicio abre el editor, usando las mismas validaciones del servidor.
- Orígenes explícitos: archivo del equipo o cuenta ArcGIS, con requisitos breves.
- Trabajo guardado en filas compactas con búsqueda y acción «Continuar». Se mantienen los identificadores en las etiquetas accesibles para distinguir formularios, sin mostrarlos como nombres de acciones.
- Mis formularios, Pruebas y revisión y Respaldo son secciones separadas. La navegación conserva los componentes y su estado mientras se cambia entre ellas.
- Diseño claro con jerarquía más compacta, acentos verdes discretos y navegación lateral ligera.
- Menú móvil desplegable, con estado anunciado y cierre al seleccionar una sección. El selector principal de archivo queda dentro del primer alto de pantalla probado (390 × 844).
- Detalles de conservación bajo consulta; datos del formulario en etiquetas breves.
- Se conservan la gestión de errores persistentes, el acceso por teclado y las protecciones de seguridad anteriores.

## Comprobaciones

18 recorridos Playwright aprobados. Tras el ajuste final de texto y contraste, las cuatro pruebas de interfaz se repitieron. Se comprobaron carga directa, búsqueda, continuación, cambio de secciones, recuperación ante fallos, avisos persistentes, navegación móvil y ausencia de desbordamiento en los tamaños evaluados. La integración ArcGIS sigue usando simulación en las pruebas de navegador.

Se generaron el wheel y el paquete Windows 7.12.0, con prueba de instalación independiente. Los registros están en interface-7120-browser.txt, interface-7120-final-visual.txt e interface-7120-wheel.txt.

Las capturas interfaz-7120-escritorio.png e interfaz-7120-movil.png muestran la implementación real. No se afirma aceptación visual ni usabilidad validada con personas externas. La preferencia visual consultada al usuario no había recibido respuesta al implementar esta revisión; se siguió la opción de aplicación sobria y clara.

Cambios locales. La rama publicada previamente en GitHub corresponde a 7.10.0; esta revisión no se ha sincronizado automáticamente.

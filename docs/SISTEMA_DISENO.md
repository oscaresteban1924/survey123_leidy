# Sistema de interfaz — Estudio de formularios

## Objetivo y alcance
La tarea principal es adaptar y copiar formularios Survey123. La interfaz distingue el original, el avance editable, la copia generada y la revisión de esa versión. La nueva composición abarca el inicio, el editor local y la ayuda; las demás herramientas heredan los controles y colores compartidos. Sus flujos especializados no han sido reescritos.

## Composición
- Navegación lateral oscura: identifica las herramientas sin competir con el documento.
- Área de trabajo clara: encabezado, tarea principal y trabajo guardado, en ese orden.
- Editor: importación plegable, guardado, resumen del original, selector de tarea y contenido.
- Cada tarjeta conserva el original, permite editar y restablecer únicamente ese texto.
- El acompañamiento contextual se sitúa al lado del contenido en escritorio. En pantallas estrechas las recomendaciones siguen disponibles en la guía.
- La acción de revisión queda al pie del editor y permanece accesible durante el desplazamiento.

## Reglas visuales
Paleta: fondo #f6f7fb, superficie #ffffff, navegación #20273e, acción #454ac4, texto principal #252c43. El color de estado siempre se acompaña de texto. Tipografía local Arial/Segoe UI, sin descargas externas. Escala: títulos 28–32 px, títulos de sección 18–23 px, campos 14 px, anotaciones 10–12 px. Las anotaciones pequeñas no contienen instrucciones imprescindibles sin una alternativa en la guía.

Espaciado: base de 4 px; controles separados por 8–16 px; secciones por 24–32 px. Radios: controles 8–9 px, tarjetas 10–14 px, contenedores principales 16–18 px. Sombras suaves solo para diferenciar superficies. Una acción primaria por etapa.

## Adaptación de pantalla
A 1150 px se retira el recorrido decorativo del inicio. A 900 px el editor pasa a una columna. A 680 px la navegación se convierte en menú y la guía usa un índice horizontal. El contenido y los controles deben permanecer dentro del ancho disponible. No ocultar campos necesarios para completar la tarea por motivos visuales.

## Accesibilidad e interacción
Usar botones nativos, etiquetas asociadas, agrupaciones de opciones con legend y foco visible. El diálogo de ayuda usa showModal: mantiene la interacción dentro de la guía, admite Escape y devuelve el foco al botón de apertura. Las búsquedas tienen estados sin resultados y acción de recuperación. Los errores de guardado permanecen visibles e incluyen una descarga del avance pendiente. El texto de vista previa se renderiza como texto de React, nunca como HTML.

La vista de redacción no simula Survey123; debe indicar esa limitación. Las instrucciones institucionales nunca deben prometer cumplimiento automático.

## Implementación
`web/src/HelpCenter.jsx` contiene artículos estructurados y el diálogo reutilizable. Los artículos incluyen objetivo, pasos, ejemplo, resultado y términos. `LocalAdaptation.jsx` conserva la lógica de importación, guardado y generación; agrupa la edición por objetivo. `TaskExperience.jsx` organiza el punto de entrada. `interface.css` se carga después de los estilos especializados y contiene las reglas compartidas y los ajustes del estudio. Todavía existen estilos heredados: al ampliar una pantalla, comprobar especificidad y anchos, evitando nuevas excepciones por elemento.

## Mantenimiento de la documentación
Cuando cambie una etiqueta o un recorrido, actualizar el artículo relacionado y `GUIA_USUARIO.md` en el mismo cambio. No documentar funciones futuras como disponibles. Mantener ejemplos ficticios, sin datos personales ni credenciales.

## Criterios de aceptación
1. Importar desde Inicio abre el editor directamente.
2. Cambiar de categoría conserva las modificaciones y el responsable.
3. Restablecer una tarjeta no altera las demás.
4. La revisión muestra antes/después y exige responsable para generar la copia.
5. La guía se puede buscar, abrir con teclado, cerrar con Escape y consultar sin perder cambios.
6. Las vistas a 390, 768 y 1440 px no producen desplazamiento horizontal.
7. Los recorridos de generación, recuperación, revisión y autenticación mantienen sus controles.

La automatización comprueba comportamiento, no demuestra por sí sola facilidad de uso. Queda pendiente una sesión observada con usuarios representativos: importar, modificar una pregunta, recuperar el avance, consultar la ayuda y descargar la copia. Registrar tiempo, errores, dudas y satisfacción sin orientar a la persona durante el intento.

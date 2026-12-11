# Mejoras 7.6.0

## Recorridos

Inicio con tres acciones principales. Crear conserva el borrador anterior en el historial; Continuar retoma el actual. Las copias recientes de la biblioteca permiten adaptar sin modificar la copia conservada.

El asistente de Survey123 incluye adaptación local XLSForm sin conexión. Muestra grupos, repeticiones, cálculos y listas externas; permite cambiar textos existentes de preguntas, opciones y ayudas, incluyendo columnas de idioma. Muestra antes/después y entrega original.xlsx, adaptado.xlsx, cambios.json y LEEME.txt. Las reglas avanzadas y referencias se conservan, no se editan ni se certifican. Los componentes externos media/scripts deben acompañar el libro. La aplicación avisa antes de cerrar con cambios sin exportar.

Los avisos del editor aparecen junto a cada pregunta y el avance enfoca el primer bloqueo. La corrección de opciones vacías/duplicadas requiere una acción explícita y deja las condiciones dependientes pendientes de revisión.

## Trazabilidad

Referencia verificada: DE-GINF-018 versión 4, fecha 15/11/2025, fuente oficial https://www.medellin.gov.co/es/wp-content/uploads/2022/08/Estandares-Basicos-de-Informacion-Geografica-v4.pdf. Captura: apartado 10.4, páginas impresas 22–23 (PDF 30–31). Entrega: apartados 7, 13 y 14. Las reglas internas del editor se distinguen de requisitos distritales. La referencia no acredita vigencia de todas las normas citadas ni cumplimiento completo del proyecto.

Los controles incluyen responsable, método, evidencia o acción, y aplicabilidad. Manzana no aplicable conserva su justificación. Los datos se incluyen en requisitos.json y se consultan desde la revisión del diseño.

La guía registra ocho casos por paquete: permisos, precisión, territorio, coordenadas, metadatos, condiciones, guardado/envío y autorización. Los resultados son declaraciones con archivos, no verificaciones independientes. Cada destino y dispositivo necesita su prueba; la mera existencia de evidencia no cambia production_ready.

## Comprobación con personas pendiente

Protocolo propuesto: pedir a una persona sin experiencia que adapte dos etiquetas de un XLSForm, corrija una pregunta con opciones duplicadas y retome un borrador. Registrar tiempo, errores, solicitudes de ayuda y si completó cada tarea. Repetir con personal técnico y ajustar según los problemas observados. No se ejecutó este estudio con personas reales ni se probó en dispositivos ArcGIS reales.

## Resultados

- 157 pruebas Python correctas; 5 omitidas por PySide6 no instalado; 2 avisos de obsolescencia del cliente de pruebas.
- 8 recorridos de navegador correctos. Prueba adicional de corrección de opciones y foco en el bloqueo también correcta.
- Conservación de cálculos, condiciones y archivos internos comprobada con un XLSForm de grupos, repeticiones y lista externa.
- Instalación aislada del wheel 7.6.0 correcta. Paquete final reconstruido con los últimos recursos web y hashes.
- Cambios locales, sin publicación en GitHub ni despliegue en ArcGIS.

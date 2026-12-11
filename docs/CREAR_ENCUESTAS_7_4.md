# Crear encuestas · versión 7.4.0

Desde **Inicio → Crear nueva encuesta**, el asistente guía cuatro pasos:

1. **Tu proyecto:** nombre, objetivo y responsable. Se guarda el borrador localmente al avanzar o pulsar Guardar borrador.
2. **La captura:** aplicación de campo, navegador o ambos; acceso organizacional; precisión definida por el proyecto y su justificación; aplicabilidad de manzana.
3. **Tus preguntas:** texto, enteros, decimales, una o varias opciones, fecha y fotografía. Incluye ejemplos editables, obligatoriedad, ayuda, rangos, orden, duplicación, deshacer eliminación y condiciones sobre respuestas anteriores. La vista previa es orientativa y no ejecuta Survey123.
4. **Revisión y piloto:** requisitos comprobados, bloqueos con acceso a su corrección y revisiones externas pendientes. El servidor vuelve a validar antes de generar el paquete.

## Qué se genera

Un ZIP con `encuesta.xlsx`, carpetas `media` y `scripts`, el diseño editable en JSON, diccionario de campos, informe de requisitos en HTML y JSON, instrucciones, registro de prueba de campo y manifiesto SHA-256. Los archivos tienen nombres fijos y cortos, independientemente del título visible.

Se incorporan GPS obligatorio y de solo lectura, restricción de precisión, identificador, coordenadas geográficas y proyectadas, tiempos, dispositivo, códigos territoriales, observaciones y manzana según aplicabilidad. Las preguntas personales se agregan después del modelo protegido: llamarlas “fecha”, “barrio” o “dispositivo” no reemplaza controles institucionales. Se preserva como texto cualquier etiqueta que empiece con `=`.

Comuna y barrio se solicitan obligatoriamente. Solo se muestra el barrio de la comuna actual; el código calculado también depende de esa comuna para evitar tomar una respuesta oculta anterior. El catálogo integrado tiene dos entradas sin relación de comuna, excluidas y advertidas en la revisión. Su vigencia y cobertura siguen siendo una comprobación del proyecto.

## Guardado y recuperación

El borrador se guarda en la sesión del servidor local mediante sustitución atómica y número de revisión. Si otra ventana lo modifica, no se sobrescribe silenciosamente. Cambiar de sección mantiene la edición; cerrar o recargar con cambios pendientes muestra el aviso del navegador.

Al volver a abrir el creador se recuperan el diseño guardado y el último paquete que coincide con ese diseño. Editar invalida el resultado mostrado. Cada paquete tiene una carpeta propia; la descarga comprueba su hash y su manifiesto. No se almacenan respuestas de la vista previa.

Actualmente existe un borrador activo por sesión. Los paquetes anteriores permanecen en `survey_pilots`; no hay biblioteca de proyectos múltiples ni editor de grupos repetidos.

## Adaptación de formularios existentes

El flujo web exige validación prospectiva antes de habilitar aprobación/publicación: campos automáticos completos, territorio obligatorio y control de precisión. Coordenadas pendientes de postproceso ya no permiten avanzar en este flujo. Los bloqueos son repetibles sin perder su explicación. Se corrigió el destino de campo a `MOBILE`.

La API Python de bajo nivel conserva `strict_prospective=False` por compatibilidad con procesos históricos existentes; la ruta web fuerza `True`, sin opción de desactivarlo desde el cliente. Los flujos históricos y sus advertencias no equivalen a aprobación para nuevas capturas.

## Alcance y pendientes reales

La referencia es [DE-GINF-018 V4, apartado 10.4](https://www.medellin.gov.co/es/wp-content/uploads/2022/08/Estandares-Basicos-de-Informacion-Geografica-v4.pdf). El límite GPS lo define el proyecto: no se presenta un número inventado como mandato distrital.

El piloto nuevo se importa y prueba en Survey123 Connect siguiendo `LEEME.md`. No se publica automáticamente. El perfil de generación requiere cuenta organizacional porque [JavaScript no está soportado en encuestas públicas](https://doc.arcgis.com/en/survey123/create/main/pulldatajavascript.htm). Un diseño público puede guardarse, pero su exportación se bloquea.

El software no certifica cumplimiento integral, autenticidad del GPS ni integridad del reloj del dispositivo. La prueba real, evaluación y autorización del supervisor/interventor y requisitos de entrega institucional permanecen pendientes explícitos. Los nombres de responsables son declaraciones locales, no identidades corporativas verificadas.

El botón **Revisar respuestas de mi piloto** abre el módulo existente de archivos. Permite revisar exportaciones reales, pero no equivale a una certificación automática del piloto ni vincula esas respuestas criptográficamente al diseño.

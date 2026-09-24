# Evaluación de mejoras — versión 7.4.2

Evaluación del código local y pruebas específicas. No se modificó la aplicación ni se publicaron cambios. Las prioridades se basan en los recorridos de crear y adaptar encuestas y en la necesidad de una interfaz clara y profesional.

## 1. Corregir la vista previa condicional — prioridad alta

Problema reproducido en navegador: A activa B y B activa C. Tras responder A y B, cambiar A oculta B pero deja visible C. `SurveyDesigner.jsx:61` evalúa solo la respuesta almacenada del padre y no si ese padre sigue siendo visible. La respuesta de B permanece en `answers`.

Mejora: evaluar toda la cadena de condiciones y retirar respuestas de preguntas ocultas. Cubrir cambios, eliminación y reordenamiento de preguntas. Criterio de aceptación: ningún descendiente aparece mientras alguno de sus antecesores condicionantes esté oculto.

Evidencia: `evaluation-742-browser.txt`, `evaluation-742-browser.spec.js` y `evaluation-742-preview.png`. La prueba documenta el defecto observado; no es una prueba de conformidad ni se incluyó en la suite habitual. No se probó este caso en el motor real de Survey123.

## 2. Recuperación del trabajo — prioridad alta

La recuperación de recibos dañados funciona como una protección independiente, pero no cubre el archivo principal `survey_design.json`. Truncar ese archivo produce HTTP 500 tanto al consultar como al guardar el diseño. Evidencia: `evaluation-742-recovery.txt`. El guardado atómico reduce el riesgo, pero no permite recuperar un archivo que ya esté dañado.

Además, la edición se guarda solo al avanzar o pulsar Guardar borrador. La prueba de navegador confirmó que un cambio no guardado desaparece tras aceptar la recarga. Hay aviso de salida, por lo que esto es una limitación del diseño actual, no una pérdida silenciosa durante un guardado confirmado.

Mejora: autoguardado de borrador con estado visible, historial de versiones, copia de recuperación y una pantalla que permita restaurar el último diseño válido. Preservar el control de conflictos entre ventanas. No sobrescribir ni eliminar automáticamente el archivo dañado.

## 3. Completar el recorrido de validación — prioridad alta

El creador genera un paquete para importar y probar externamente. `survey_builder.assess` mantiene `production_ready=False`; no hay un procedimiento dentro del creador para adjuntar resultados, asignar revisión y resolver pendientes. El enlace a revisar respuestas abre el módulo de archivos, sin vincular automáticamente esa entrega al diseño.

Mejora: expediente por versión con formulario generado, respuestas de prueba, resultados, observaciones y decisión del revisor. Diferenciar evidencia registrada de evidencia verificada y conservar la revisión humana. Criterio de aceptación: poder identificar qué versión se probó y qué pendientes se resolvieron, sin sustituir la autorización institucional por una casilla.

Validación pendiente: Survey123 Connect, cuentas y dispositivos reales; comprobar captura, precisión, proyección, tiempos, dispositivo y envío. Las pruebas automatizadas locales no sustituyen esa validación.

## 4. Biblioteca de encuestas y reutilización — prioridad media-alta

Existe un borrador activo por sesión y se recupera el paquete coincidente. Faltan una biblioteca navegable, duplicación de proyectos y restauración de versiones. El creador tampoco ofrece importación local de XLSForm o de su propio diseño JSON.

Mejora: pantalla Encuestas con Crear, Continuar, Duplicar, Importar y consultar versiones. Para importar XLSForm, mostrar qué elementos se reconocen y qué componentes avanzados se preservan o requieren revisión; evitar simplificarlos silenciosamente. Esto facilita el objetivo principal de adaptar y copiar formularios.

## 5. Orientación y lenguaje — prioridad media

La interfaz principal mejoró, pero quedan textos que incumplen el criterio de usted: la plantilla incluye «¿Qué encontraste durante la visita?» y el verificador prospectivo conserva «Usa… completa…» y «Define…».

Mejora: revisión editorial de plantillas, errores y documentos; ayuda contextual para precisión, captura y requisitos territoriales; errores junto al campo y foco en el primer bloqueo. No hace falta añadir más pantallas para explicar cada concepto.

La facilidad de uso para cualquier usuario no está demostrada. Realizar sesiones con personas sin experiencia y personal técnico: crear, adaptar, corregir un error y retomar trabajo. Registrar bloqueos y necesidad de asistencia antes de declarar el recorrido intuitivo.

## 6. Consistencia técnica y capacidades posteriores — prioridad media

La preparación web exige `strict_prospective=True`; la función de bajo nivel conserva False por defecto. Mejorar la selección explícita de perfil —datos históricos frente a nueva captura— para reducir diferencias entre entradas web y técnicas, manteniendo compatibilidad documentada.

Después de las prioridades anteriores, evaluar grupos/secciones, repeticiones, más tipos de condición y una vista previa de ubicación y listas territoriales. Incorporarlos según necesidades de formularios reales, sin presentar la vista previa local como equivalente al motor Survey123.

## Orden propuesto

1. Vista previa condicional y recuperación.
2. Biblioteca de encuestas, reutilización y guardado automático.
3. Expediente de prueba y revisión vinculado a una versión.
4. Pruebas reales de uso y captura; ajustes de lenguaje y accesibilidad.
5. Funciones avanzadas según los formularios que el equipo necesite operar.

Los dos problemas nuevos fueron comprobados; las demás entradas son limitaciones verificadas o propuestas de producto, no fallos de ejecución demostrados.

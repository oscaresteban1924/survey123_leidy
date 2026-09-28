# Qué hacer primero y cómo continuar

El recorrido principal de Crear encuesta tiene este orden:

1. **Describir la encuesta.** Complete el nombre, el propósito y la persona
   responsable. Pulse **Continuar: crear preguntas**.
2. **Crear preguntas.** Pulse **Crear una pregunta paso a paso**. El asistente
   le ayuda a escribirla, elegir cómo responder y revisarla. Al agregarla,
   vuelve a los controles para añadir otra o pulsar **Continuar: definir dónde
   responder**. Puede editar las preguntas existentes sin repetir el asistente.
3. **Definir dónde responder.** Complete el destino, quién responderá y las
   condiciones de ubicación. Consulte con el responsable del proyecto los
   criterios de precisión. Pulse **Continuar: revisar encuesta**.
4. **Revisar y preparar.** Corrija los pendientes mediante **Ir a corregir** y
   regrese a la revisión. Cuando los controles lo permitan, pulse **Preparar
   formulario para validación** y descargue el paquete.

**Atrás** recorre estas pantallas en orden inverso y conserva los datos. El indicador
superior muestra el paso actual y permite volver a un apartado. Al cambiar por
ese indicador se mantiene el guardado automático; generar el paquete sigue
exigiendo superar todos los controles, aunque se navegue directamente a la revisión.

Cada pantalla explica qué hacer ahora. Los errores de los campos del paso se
presentan al intentar continuar. La biblioteca y las versiones están después
del área de trabajo para no interrumpir el recorrido inicial.

## Comprobaciones

La prueba `creator-route.spec.js` crea una encuesta desde cero sin atajos:
descripción, pregunta mediante asistente, bloqueo por precisión pendiente,
configuración, avance, retroceso y generación del paquete. Comprueba también que
el botón de continuación recibe el foco y queda visible al agregar una pregunta.
Las pruebas de exportación y funciones avanzadas se conservan.

El cambio responde al problema de no saber qué hacer primero ni cómo continuar.
No constituye por sí solo una validación de usabilidad con personas sin experiencia.
La prueba real en Survey123 y la revisión institucional siguen pendientes para
cada producto que se genere.

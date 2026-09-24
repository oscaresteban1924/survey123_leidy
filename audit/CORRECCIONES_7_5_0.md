# Correcciones y alcance de 7.5.0

Se corrigieron los dos errores reproducidos en 7.4.2: visibilidad de condiciones encadenadas y bloqueo por borrador principal dañado. La exportación incorpora también las condiciones de todos los antecesores.

El autoguardado espera 1,2 segundos sin edición, informa su estado y mantiene el control de revisión entre ventanas. Si hay conflicto se pausa: permite descargar los cambios locales antes de recargar. La advertencia de salida permanece mientras haya cambios pendientes. El historial conserva revisiones; la recuperación preserva una copia del archivo dañado y crea una revisión nueva. Sin historial recuperable se informa explícitamente y abre un borrador vacío.

La biblioteca conserva copias por sesión en este equipo. Adaptar una copia no modifica la copia conservada. El historial permite restaurar revisiones y JSON permite traslado a otro equipo. La importación XLSForm acepta preguntas básicas, selección y condiciones simples; rechaza propiedades que no puede representar, sin importaciones parciales. Los identificadores se regeneran y los requisitos del proyecto deben completarse. El archivo XLSForm aceptado queda conservado en la carpeta de biblioteca. Formularios generados complejos pueden recuperarse mediante diseno.json incluido en el paquete.

El expediente permite registrar responsable, entorno, resultado declarado, observaciones y adjunto, asociado al identificador y hashes del paquete y diseño. Los registros se agregan, no se sobrescriben. La consulta y descarga comprueban integridad. La aplicación no acredita autenticidad del declarante, veracidad de la evidencia ni autorización institucional; production_ready sigue siendo False. Cada paquete nuevo tiene su expediente independiente.

CLI release-prepare usa --capture-profile new por defecto; historical es una opción explícita de compatibilidad. La API Python de bajo nivel mantiene su valor por defecto histórico para no romper integraciones existentes; nueva captura debe indicar strict_prospective=True.

## Validación externa pendiente

Las pruebas con personas sin experiencia, Survey123 Connect, ArcGIS y dispositivos reales necesitan participantes y acceso reales. No se presentan pruebas automatizadas como validación de campo. Los grupos, repeticiones y condiciones complejas continúan fuera del editor guiado y se rechazan en importación para no perder semántica.

Los cambios y paquetes se prepararon localmente. No se publicaron en GitHub ni se desplegaron en un portal ArcGIS.

## Resultados de comprobación

- Suite completa: 154 pruebas correctas, 5 omitidas por PySide6 ausente y 2 avisos de obsolescencia del cliente de pruebas.
- Navegador: 7 recorridos correctos, incluidos autoguardado, dependencias encadenadas, biblioteca y registro de evidencias.
- Tras los ajustes finales: 19 pruebas específicas y recorrido del diseñador correctos.
- Instalación aislada del wheel 7.5.0 correcta, con prueba de API, generación y descarga del piloto, recursos y procesamiento CSV fuera del repositorio.
- Paquete Windows y wheel reconstruidos con los últimos recursos compilados; hashes disponibles en dist/SHA256SUMS-7.5.0.txt.

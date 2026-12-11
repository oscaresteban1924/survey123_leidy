# Validación de Survey GINF 7.8.0

Fecha: 24 de septiembre de 2026. Cambios locales; sin publicación en GitHub o ArcGIS.

## Entrega

- Recuperación de adaptaciones con autoguardado, revisión optimista y copias históricas verificadas.
- Vínculos y cantidades en repeticiones anidadas, con informes asociados a respuestas y versión exactas.
- Correcciones de respuestas con copia independiente, comprobación automática, responsable, motivo y diferencias por celda.
- Comparación de formulario y archivos de apoyo con el origen y recomendaciones de pruebas.
- Respaldo de las encuestas de la sesión con verificación SHA-256, límites de tamaño y restauración aislada en una sesión nueva.

## Evidencia

- `validation-780-python.txt`: 173 pruebas aprobadas, 5 omitidas por PySide6 no instalado, 2 avisos de deprecación de dependencias.
- `validation-780-targeted.txt`: 16 pruebas específicas aprobadas; recuperación tras corrupción, conflictos, inmutabilidad del original, textos de fórmula literales, conservación de espacios, relaciones anidadas, decisiones vigentes, respaldo y comparación.
- `validation-780-browser.txt`: 11 recorridos Playwright aprobados. Incluyen guardar/cerrar/retomar, corregir desde la tabla, restaurar respaldo y corregir vínculos. Verificación de desbordamiento móvil a 390 píxeles.
- Compilación React con Vite completada.
- `validation-780-package.txt`: wheel y ZIP Windows generados; verificación de correspondencia exacta de recursos compilados.
- `validation-780-wheel.txt`: instalación en entorno limpio y prueba API fuera del repositorio; WHEEL_INSTALL_SMOKE_OK 7.8.0.

Durante la validación se corrigieron un acceso al avance nulo al abrir el asistente y claves React compartidas que duplicaban el editor al repetir comprobaciones. La regresión final incluye esos recorridos.

## Alcance y límites

Las pruebas de portal usan simulación. No se realizó una publicación real en ArcGIS ni prueba de captura de campo. Estas funciones no dependen de ArcPy. La revisión de repeticiones comprueba vínculos y cantidades; no ejecuta todas las expresiones del motor Survey123. El respaldo incluye las encuestas, no credenciales ni lotes de unificación. SHA-256 comprueba integridad, no autoría. La identidad de quien declara una revisión no se autentica y el resultado no sustituye la aprobación institucional. No se realizaron pruebas de usabilidad con participantes reales.

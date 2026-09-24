# Correcciones verificadas — 7.4.1

Se corrigieron los cuatro hallazgos de AUDITORIA_2026-09-24.md. El informe original conserva la evidencia previa.

- GPS agregado: el límite y la restricción se aplican después de resolver o crear la pregunta espacial. El verificador inspecciona el umbral y la condición del XLSForm, y rechaza una condición omitida o combinada mediante OR.
- GPS existente: se conserva la condición original entre paréntesis y se combina con AND; también se conserva el mensaje anterior. Los límites no finitos se bloquean.
- Rangos: literales decimales sin reducción a seis cifras significativas. Probados decimales próximos, enteros grandes y números pequeños.
- Recuperación: los recibos se validan individualmente y los dañados se omiten con aviso visible. Se busca el último paquete válido coincidente. Guardar el borrador no depende de la lectura de recibos; el control de revisión entre ventanas continúa activo. Los JSON del piloto se escriben con sustitución atómica.

## Validación

- Diez nuevas regresiones, más la suite existente: **149 passed, 5 skipped, 2 warnings**, 80.98 segundos. Los saltos siguen asociados al entorno sin PySide6.
- **6 pruebas de navegador aprobadas**, 17.5 segundos.
- Reproductor original ejecutado contra el código corregido: `reproduce_20260924_fixed.json`. Ahora el GPS nuevo tiene umbral 5 y condición efectiva; la restricción original permanece; el rango 1.234567–1.234568 se conserva; abrir y guardar después de dañar un recibo devuelve HTTP 200.
- Compilación e instalador 7.4.1 generados; comparación de los 50 archivos del paquete contra los archivos fuente: `WHEEL_SOURCE_MATCH_OK 50`.
- Instalación limpia fuera del repositorio: `WHEEL_INSTALL_SMOKE_OK 7.4.1`, incluyendo generar/descargar piloto y procesar CSV.
- Registros: `fixes-20260924-python.txt`, `fixes-20260924-browser.txt`, `fixes-20260924-build.txt`, `fixes-20260924-install.txt`.

Paquete: `dist/survey-ginf-7.4.1-windows.zip`. Huellas: `dist/SHA256SUMS-7.4.1.txt`.

Cambios locales, sin publicación en GitHub ni ArcGIS. No se realizó captura real en Survey123; las pruebas de integración con el portal siguen simuladas. Estos resultados no constituyen certificación distrital.

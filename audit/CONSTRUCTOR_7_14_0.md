# Constructor 7.14.0 — evidencia

Cambios: límites de texto y selección múltiple, mensajes exportados, tamaño de almacenamiento, comprobación orientativa de respuestas, protección de dependencias y compatibilidad de huellas anteriores.

- Python: 193 aprobadas, 5 omitidas; `builder-python-full.txt`.
- Navegador: 20 aprobadas; `builder-browser-final.txt`.
- Tras agrupar controles opcionales: 3 pruebas afectadas aprobadas; `builder-controls-final.txt`.
- Instalación aislada y API: `WHEEL_INSTALL_SMOKE_OK 7.14.0`; `builder-wheel.txt`. Paquete reconstruido con la agrupación final de controles.
- Compilación Vite y `git diff --check`: correctos.

La verificación del XLSForm abre el libro real generado y comprueba expresiones, mensajes y longitud del campo. Las pruebas no ejecutan el motor Survey123 ni acreditan captura o publicación real.

Alcance y uso: docs/CREACION_ROBUSTA.md. Los cambios permanecen locales.

# Checklist de aceptación ArcGIS staging — V7.1 FINAL

Ejecute esta lista en una organización de staging antes de permitir publicación productiva.

- [ ] Instalar `survey_ginf-7.1.0` y `arcgis==2.4.3` en un entorno limpio.
- [ ] Autenticar mediante perfil seguro; confirmar que no se imprime token ni contraseña.
- [ ] Ejecutar `portfolio-scan` sobre al menos un Survey XLSForm representativo.
- [ ] Confirmar que `release-prepare` no crea nuevos Items en ArcGIS.
- [ ] Abrir `RELEASE_MANIFEST.json`, `PATCH_REPORT.json` y XLSForm del candidato.
- [ ] Ejecutar `release-verify` y obtener PASS.
- [ ] Aprobar con un actor distinto del preparador.
- [ ] Ejecutar `release-publish`; verificar Form, hosted feature service, web form y delete protection.
- [ ] Abrir la copia en los clientes realmente usados (Web/Mobile/Studio según perfil) y enviar una respuesta de prueba.
- [ ] Verificar GlobalID, códigos territoriales, WGS84, EPSG:9377, start/end, dispositivo/perfil, precisión GPS y observaciones.
- [ ] Intentar repetir `release-publish` sobre el mismo release; debe bloquearse por idempotencia.
- [ ] Revocar/eliminar únicamente los Items de staging creados durante la prueba conforme al procedimiento de la organización.

**Criterio de GO productivo:** todos los puntos anteriores PASS y ningún blocker nuevo de permisos, dominios, vistas o comportamiento del cliente Survey123.

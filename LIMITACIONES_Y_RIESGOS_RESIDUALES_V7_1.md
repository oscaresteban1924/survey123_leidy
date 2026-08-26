# Limitaciones y riesgos residuales — V7.1 FINAL

1. La GUI compila pero no fue renderizada en el runtime de auditoría porque PySide6 no está instalado. Para lotes grandes se recomienda CLI.
2. La publicación real en ArcGIS Online/Enterprise no fue ejecutada por ausencia de credenciales de staging. El flujo create/publish sí fue probado con dobles y contra la API documentada.
3. Proponente/aprobador son identidades locales autodeclaradas. No equivalen a firma digital ni identidad corporativa.
4. Ledger y atestación son controles de integridad local; un atacante con control total del host podría reconstruirlos.
5. La no manipulación histórica de longitud, latitud e inicio/fin no puede demostrarse desde un export antiguo.
6. Survey123 Studio/Mobile son productos en evolución; revalide la matriz de compatibilidad al actualizar Esri.
7. El paralelismo es por threads dentro de un proceso, no ejecución distribuida multi-host.
8. Las reglas personalizadas usan un conjunto deliberadamente limitado de operadores; no ejecutan código arbitrario.
9. El modo break-glass existe para continuidad operativa, pero debe estar respaldado por un procedimiento institucional externo.

# Operación de Survey GINF 7.3.0

## Instalación

El ZIP `dist/survey-ginf-7.3.0-windows.zip` contiene wheel, instalador PowerShell, lanzador y huellas SHA-256.
Requiere Python 3.13 o 3.14 e Internet para descargar dependencias. Extraiga el ZIP completo y ejecute
`./instalar.ps1` desde PowerShell; luego abra `iniciar.bat`. No requiere Node ni permisos de administrador.
El instalador no incluye el SDK de ArcGIS ni PySide6; la interfaz habitual es React en el navegador local.
La versión se instala en `%LOCALAPPDATA%/SurveyGINF/7.3.0` y los datos en `%LOCALAPPDATA%/SurveyGINF/datos`.
Los resultados existentes en la carpeta del repositorio no se migran automáticamente.
Las huellas detectan cambios; no equivalen a una firma digital de editor.

## Revisiones y recuperación

1. Guarde las decisiones, proponga el paquete y registre una aprobación de una persona distinta.
2. Al aplicar, se crean las copias revisadas y una ejecución nueva con tablas, fuentes, capas regeneradas, evidencia y sellos.
3. La entrega anterior conserva sus archivos. La nueva pasa a ser la vigente únicamente al terminar su cierre.
4. Si falla el cierre después de aplicar decisiones, abra **Recuperación → Reconstruir entrega revisada**.
   No vuelva a aplicar el mismo paquete: sus salidas ya existen y se conservan.
5. Para cambiar la entrega vigente, seleccione una ejecución verificada en Recuperación.

La decisión DESCARTAR sigue siendo una **propuesta de exclusión** documentada en el libro; no elimina registros.
Las aprobaciones son declaraciones locales de actores, no autenticación corporativa ni firmas certificadas.
El linaje original se conserva como base; el diff y el recibo explican los cambios posteriores.

Una publicación fallida con ID de borrador conocido puede comprobarse al conectar el mismo portal y propietario.
El reintento reutiliza ese borrador y vuelve a verificar candidato, aprobación, propietario y etiqueta del release.
Estados inciertos sin ID, intentos interrumpidos durante publicación y duplicados permanecen bloqueados para revisión manual.
La reserva SQLite coordina procesos del mismo usuario/equipo; no constituye un bloqueo distribuido entre equipos.
Referencia de los métodos `SurveyManager.get` y `Survey.publish`: [documentación oficial de Esri](https://developers.arcgis.com/python/latest/api-reference/arcgis.apps.survey123.html).

## Progreso y cancelación

El progreso cuenta archivos, no filas. Cancelar deja terminar las escrituras activas y evita iniciar archivos nuevos.
Una ejecución cancelada queda incompleta y nunca se selecciona como entrega vigente. Durante el cierre no se admite cancelación.
El paralelismo mantiene como máximo tantos trabajos pendientes como trabajadores; cada libro aún se carga completo en memoria.
Por ello las mediciones sintéticas no certifican un tamaño máximo de Excel ni sustituyen pruebas con los lotes reales.

## Validación de staging pendiente

Copie `config/staging.example.json` a `config/staging.local.json` e indique portal de pruebas, perfil local,
propietario y formulario de pruebas. No guarde contraseñas o tokens en ese archivo. Instale el SDK compatible
en el entorno de prueba autorizado. El archivo local y la evidencia remota se excluyen del control de versiones.

Comprobar requisitos sin conectarse:
```powershell
python scripts/validate_arcgis_staging.py
```

Preparar una copia local del candidato usando el formulario de pruebas configurado:
```powershell
python scripts/validate_arcgis_staging.py --prepare
```

Revise el XLSForm y el manifiesto generados y registre la aprobación independiente:
```powershell
survey-ginf release-approve --candidate RUTA_DEL_CANDIDATO --approver RESPONSABLE_DISTINTO --note "Revisión de staging documentada"
```

Después, publique exclusivamente ese candidato de staging:
```powershell
python scripts/validate_arcgis_staging.py --publish RUTA_DEL_CANDIDATO
```

La prueba verifica ID distinto, propietario, bloqueo del segundo intento y contenido del formulario fuente antes/después.
La fuente se consulta y descarga; no se edita. La copia queda en el portal para inspección, sin limpieza automática.
No verifica envíos móviles, permisos de otros usuarios ni recuperación de fallos de red reales; esos casos deben
completarse con el responsable del entorno. Ante un error remoto, use el recibo y la pantalla de Recuperación.

## Validación local y CI

```powershell
python -m pytest tests -q
python selftest.py
pnpm --dir web install --frozen-lockfile
pnpm --dir web build
pnpm --dir web exec playwright install chromium
pnpm --dir web exec playwright test
python scripts/build_release.py
python scripts/smoke_wheel.py
```

Para medir rendimiento instale `psutil` y ejecute `scripts/benchmark_batch.py --rows 1000 --files 2 --workers 1 --output audit/benchmark.json`.
El workflow `.github/workflows/verify.yml` configura Windows/Linux, Python 3.13/3.14 y Chromium.
Debe subirse al repositorio para ejecutarse en GitHub; su existencia local no implica que la matriz remota haya pasado.

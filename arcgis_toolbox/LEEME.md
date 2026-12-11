# Respaldo Survey GINF para ArcGIS Pro

Conserve esta carpeta completa y una copia del ZIP en otra unidad. No contiene sus encuestas,
geodatabases, resultados anteriores, perfiles, tokens ni contraseñas: respalde esos datos por separado.
No necesita que el repositorio original permanezca en su equipo para usar esta copia.
La subcarpeta `aplicacion` incluye el código Python, el código editable de la interfaz,
las pruebas y los scripts de construcción, además de los recursos compilados.

## Empezar en este equipo

1. En ArcGIS Pro, abra Catálogo → Cajas de herramientas → Agregar caja de herramientas.
2. Seleccione **SurveyGINF.pyt** dentro de esta carpeta.
3. Ejecute **01 · Comprobar instalación y respaldo**. Elija una carpeta existente donde guardar resultados.
4. Si solicita un intérprete, seleccione el `python.exe` del entorno de Survey GINF. No es el Python de ArcGIS Pro.
5. Ejecute **02 · Abrir aplicación completa**, con el mismo intérprete y carpeta de trabajo.
   El navegador ofrece todos los módulos del desarrollo, con sus controles distritales.

## Restaurar en otro equipo

1. Extraiga el ZIP completo. Instale Python 3.13 de 64 bits.
2. Desde PowerShell, dentro de esta carpeta, ejecute `./instalar.ps1`.
   Requiere Internet para descargar dependencias; no altera el entorno `arcgispro-py3`.
3. La caja detecta la instalación en `%LOCALAPPDATA%/SurveyGINF/<versión>/Scripts/python.exe`.
4. También puede abrir `iniciar.bat` sin ArcGIS Pro para usar la aplicación.
5. Las geodatabases requieren ArcGIS Pro instalado y licenciado. Las operaciones Online
   requieren conexión y permisos; el respaldo no incorpora las credenciales del equipo original.

## Qué hace cada modalidad

| Trabajo | Acceso |
|---|---|
| Crear encuestas, bloques, preguntas, vista previa y plantilla Connect | Abrir aplicación completa → Crear encuesta |
| Adaptar Survey123, consultar portal y preparar publicaciones | Aplicación → Adaptar Survey123 |
| Unificar archivos y formularios, revisar correspondencias y conservar evidencia | Aplicación → Unificar archivos |
| Metadatos Excel, simulación, aplicación controlada y ArcGIS Online | Aplicación → Gestión de metadatos |
| XML de todas las capas y tablas de una geodatabase | Herramienta 03; lectura nativa ArcGIS Pro |
| Inventario, prevalidación, normalización, compatibilidad, contratos y reportes | Herramientas de Procesamiento y control |
| Recetas, revisiones, bitácoras, proyectos, snapshots y versiones para publicar | Herramientas de Procesamiento y control |

La caja reutiliza los motores originales. Los procesos interactivos abren el navegador;
no se presentan como herramientas nativas independientes. No hay una ejecución automática
que apruebe o publique todos los productos: se mantienen las decisiones humanas del desarrollo.

Las herramientas avanzadas reflejan los parámetros del CLI. Los valores de ruta se resuelven
respecto de la carpeta de trabajo; use rutas absolutas para evitar confusiones. Las listas
admiten varias entradas. Use un perfil guardado para operaciones Online; no copie contraseñas
en los parámetros, que ArcGIS Pro puede conservar en el historial de geoprocesamiento.
La vía heredada de revisión sin control dual no se expone como herramienta de uso habitual.

## Resultados y límites

La descarga XML genera una carpeta nueva por ejecución, conserva los XML originales y prepara
el expediente distrital. Revise `resultado.csv`: algunas capas pueden no tener metadatos.
Las herramientas no convierten automáticamente un resultado pendiente en una entrega aprobada.
Consulte la documentación incluida para los formatos oficiales y los controles de cada módulo.
La auditoría estática de un XLSForm no sustituye su apertura, captura, envío y reapertura en Survey123.

`MANIFIESTO.json` permite detectar archivos faltantes o modificados. La huella SHA-256 es una
comprobación de integridad, no una firma digital ni certificación del Distrito. La carpeta es
un respaldo del software; el instalador no es una instalación completamente desconectada.

Referencia de implementación: [cajas de herramientas Python de Esri](https://doc.esri.com/en/arcgis-pro/latest/arcpy/geoprocessing_and_python/a-quick-tour-of-python-toolboxes.html).

# Correcciones de seguridad y SOLID — 7.10.0

Fecha: 24 de septiembre de 2026. Alcance: aplicación local y paquete Windows del repositorio. Cambios locales, sin publicación en GitHub ni despliegue en un portal.

## Hallazgos y tratamiento

| Hallazgo auditado | Corrección y comprobación |
|---|---|
| SEC-01: lectura fuera de sesión por identificador manipulado | Contrato central de registros: UUID, coincidencia entre identificador/directorio y versión, tipo y campos mínimos. Comprobación de confinamiento y rechazo de enlaces al leer registros y archivos. Un respaldo con identificador absoluto y hashes recalculados devuelve 422; el registro local manipulado devuelve 409. |
| SEC-02: API local sin autenticación | Clave aleatoria de 256 bits por arranque, enviada mediante fragmento por el lanzador. Se retira de la dirección y se conserva en sessionStorage; API y descargas usan Authorization. Sin clave: 401; una clave de un arranque anterior deja de funcionar. Se mantienen Host, Origin, CSP y enlace a 127.0.0.1. Salud e interfaz estática son públicas. |
| SEC-03: restauración parcial publicada | Se rechazan conflictos entre archivo y carpeta. Los datos se escriben en staging, se comprueban versiones y registros, y solo entonces se renombra y registra la sesión. Fallos de escritura eliminan el staging propio sin cambiar la sesión más reciente. Prueba con fallo de disco simulado y reinicio del almacén. |
| SEC-04: bloqueo por regex | Motor regex con timeout de 50 ms por valor y presupuesto compartido de 5 s; límites de longitud de patrón y valor. Una regla que no se completa genera error explícito, sin declarar la validación aprobada. Prueba con patrón de retroceso costoso y control válido. |
| SEC-05: recursos sin límites globales | 100 sesiones, 1000 registros por versión, admisión bloqueada al alcanzar 2 GB o 20000 archivos. Cuatro solicitudes activas y 16 en cola con espera máxima de 10 s. Cuerpo real limitado a 210 MB antes del parser multipart, con espera de 30 s entre bloques. Prueba de saturación con 24 solicitudes y recuperación posterior. |
| DEP-01: pip vulnerable | Entorno actualizado a pip 26.2.1. Instalador empaquetado y CI requieren pip >=26.2. Escáneres Python y Node sin vulnerabilidades conocidas reportadas. CI incorpora ambas revisiones. |

Además, las conexiones ArcGIS exigen HTTPS y destino inicial autorizado (www.arcgis.com, subdominios de maps.arcgis.com o dominios exactos configurados en SURVEY_GINF_PORTAL_HOSTS). Los ZIP descargados y los paquetes de versiones usan la validación común de rutas, cantidad y expansión. Los incidentes internos registran identificador y tipo de excepción sin agregar credenciales al mensaje de aplicación.

## Separación de responsabilidades

- `local_security.py`: autenticación local y admisión de solicitudes.
- `path_security.py`: límites de rutas y contrato común de registros.
- `event_repository.py`: lectura y persistencia de eventos, reutilizada por los flujos.
- `backup_storage.py`: formato, integridad y validación de respaldos, separado de las rutas HTTP.
- Restauración encapsulada en el almacén de sesiones. Validación de respaldos, restauración y comprobación de tablas relacionadas se ejecutan fuera del bucle HTTP.

Esto reduce los problemas SRP y el acoplamiento señalado. No constituye una reescritura completa bajo SOLID: la fábrica web sigue creando servicios concretos y SessionState mantiene responsabilidades amplias. La auditoría no había demostrado un incumplimiento de LSP; no se inventó una corrección para él.

## Validación

- Suite Python: 184 aprobadas, 5 omitidas por componentes GUI opcionales; dos advertencias de deprecación en dependencias de pruebas.
- Navegador: 14 aprobadas. Incluye un contexto sin encabezados de autenticación inyectados para comprobar arranque por fragmento, rechazo de otro cliente y descarga autenticada.
- Después de trasladar la comprobación de relaciones al ejecutor de tareas: 18 pruebas focalizadas aprobadas.
- Compilación React, wheel y paquete Windows 7.10.0.
- Instalación del wheel en un entorno nuevo, recursos y API verificados fuera del repositorio.
- Registros: `validation-7100-python.txt`, `validation-7100-browser.txt`, `validation-7100-targeted.txt`, `validation-7100-wheel.txt`, `security-7100-python-dependencies.json`, `security-7100-node-dependencies.json`.

## Límites que permanecen

La clave autoriza una instancia local, no identifica a una persona ni implementa roles institucionales. Los hashes de respaldos detectan alteraciones, no certifican procedencia o autoría. Un proceso con control de la misma cuenta del sistema operativo puede acceder a los archivos del usuario; esta aplicación no crea aislamiento frente a ese nivel de acceso.

La cuota de almacenamiento es de admisión, no una cuota estricta del sistema de archivos: trabajos ya admitidos pueden superar el umbral. No hay borrado automático de proyectos. Las revisiones declaradas siguen sin equivaler a firma o autorización institucional autenticada.

La validación de portal limita la dirección inicial; no controla todas las redirecciones internas del SDK. No se probó conexión/publicación real en ArcGIS ni ArcPy. Continúa siendo necesaria una prueba en el portal institucional antes de usar la integración en producción. No se afirma ausencia absoluta de vulnerabilidades ni una certificación de seguridad.

Referencia del motor regex y su soporte de timeout: https://pypi.org/project/regex/.

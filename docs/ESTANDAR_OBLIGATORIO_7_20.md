# Estándar obligatorio de productos — 7.20.0

El expediente se genera automáticamente como paso obligatorio, no como una opción del usuario. Un producto técnico válido puede conservar pendientes institucionales y servir para revisión o piloto; no se declara apto para entrega oficial.

## Cobertura

| Producto | Control |
| --- | --- |
| Crear encuesta | Paquete con guía, XML borrador, lista de metadatos, diccionario XLSForm, dominios/configuración cuando existen e informe de calidad del diseño |
| Adaptación local | Mismo expediente; los documentos previos se conservan en EVIDENCIA_ANTERIOR, sin mezclarse con el expediente vigente |
| Preparación para ArcGIS | Expediente incorporado a la identidad del Release Candidate, verificado antes de aprobación/publicación; descarga ZIP con formulario y expediente |
| Unificación y revisión aplicada | Expediente de datos, GeoPackage y sello distrital obligatorios antes de la atestación; cada ZIP SHP incorpora el expediente |
| Reportes, bitácoras, métricas y portafolio | Perfil documental con inventario y huellas; no inventa geometrías ni declara calidad de campo |
| Registros de comprobación/revisión de una versión | Estado distrital y referencia a la versión de producto; versión validada contra su expediente antes de acceso |

Los archivos fuente, los adjuntos aportados por el usuario, las copias de respaldo y los archivos internos de configuración conservan su función de entrada o soporte. No se convierten automáticamente en productos geográficos aprobados. Las respuestas de API y mensajes de diagnóstico no son una entrega institucional.

## Regla común

`EXPEDIENTE_DISTRITAL/CONTROL_DISTRITAL.json` declara obligatoriedad, perfil, estado pendiente, impedimento de entrega oficial y huellas de todos los documentos del expediente. La validación exige guía, XML, diccionario, informe de calidad y lista de metadatos. El contenido se incorpora también a los controles de integridad ya existentes de cada producto.

Si falta el control, falta un documento, aparece uno no registrado o cambia su contenido, la descarga o publicación del producto se rechaza. No se permite editar el estado a aprobado. Los paquetes antiguos deben regenerarse; no se les agrega una aprobación retrospectiva. La ruta heredada de creación directa de ArcGIS queda bloqueada incluso con su antiguo parámetro de excepción.

## Uso

1. Genere el producto desde su flujo habitual. El expediente se construye como parte de esa operación.
2. Abra la guía del expediente y revise datos, diccionario, metadatos, calidad y pendientes.
3. Complete los documentos institucionales en una copia de trabajo y conserve la versión original íntegra.
4. Documente pruebas y concepto del supervisor. La revisión técnica o la publicación de un piloto no cierra automáticamente la revisión distrital.

La interfaz muestra esta regla en todos los módulos. No hay una casilla que permita omitirla ni una casilla que transforme documentos incompletos en cumplimiento.

## Límites

La aplicación no expide certificación normativa ni autentica la identidad corporativa del supervisor. FO-GINF-041 y los metadatos oficiales siguen requiriendo contraste y revisión del proyecto. El contenedor de datos normalizados continúa limitado a puntos; pruebas móviles, operación sin conexión, relaciones publicadas y otras geometrías requieren las comprobaciones documentadas en la versión anterior. No se realizó una nueva publicación real en ArcGIS durante este cambio.

## Validación

- Suite completa: 270 pruebas aprobadas, dos avisos de dependencias del cliente de pruebas.
- Ampliación posterior de controles de versiones, registros y métricas: 38 pruebas focalizadas aprobadas; el nuevo test de bloqueo heredado tenía un nombre de clase incorrecto, se corrigió y pasó de forma individual.
- Seis pruebas de interfaz aprobadas: creación, adaptación local, entrega de datos y preparación/revisión de ArcGIS con portal simulado.
- Las primeras comprobaciones detectaron un ZIP adicional y el cambio del contrato de descarga XLSForm a ZIP. Se corrigió la generación y se verificó que el ZIP conserva los mismos bytes del XLSForm más el expediente.

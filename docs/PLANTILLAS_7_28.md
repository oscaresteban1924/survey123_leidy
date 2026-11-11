# Plantillas integradas en Survey GINF 7.28

## Crear una encuesta o una preforma

En Crear encuesta puede diseñar preguntas en la aplicación o elegir Crear encuesta en Survey123 para obtener una preforma editable. Ambas rutas usan la plantilla oficial de Connect, con sus nueve hojas de referencia. La base se genera desde los recursos incluidos en la aplicación, sin depender de archivos del escritorio o de conversaciones anteriores.

La ubicación se selecciona con el pin del mapa o con el GPS. El GPS debe alcanzar la precisión configurada para el proyecto. Un punto colocado con el pin se registra como manual y pendiente de revisión; no acredita precisión GPS. Comuna, barrio o vereda y manzana se consultan en las capas oficiales de Medellín: hace falta internet.

Una vereda confirmada por la capa oficial con cero coincidencias de manzana queda con código vacío y estado `no_aplica_rural`. Una consulta fallida, sin respuesta, con coincidencias múltiples o con jerarquías incoherentes no se confunde con ese caso y bloquea la validación de la nueva encuesta.

X/Y se calculan con fórmulas XLSForm nativas en EPSG:9377, sin JavaScript externo, Python ni ArcPy en Survey123. El motor de la aplicación sigue usando Python. La proyección numérica no certifica exactitud GPS ni transformación geodésica por época.

`hr_fin` es ahora un metadato `end` almacenado como fecha y hora, para evitar el desfase del cálculo de texto. Formatee su hora local como HH:mm:ss en informes. Al actualizar una encuesta publicada cuyo campo era texto, planifique una migración: no acepte eliminar y recrear un servicio con respuestas. El normalizador histórico mantiene su formato de hora de salida.

## Visibilidad y edición

Mapa, comuna, barrio/vereda, latitud, longitud y Observaciones son visibles. ID, X/Y, fecha, horas, dispositivo, manzana y auxiliares quedan ocultos. Las observaciones son humanas, visibles y opcionales.

Las filas `calculate`, `start`, `end` y `deviceid` son metadatos o cálculos invisibles. Para mostrar un valor sin cambiarlo, agregue una nota con un nombre nuevo y una etiqueta como `Coordenada X: ${coord_x}`. Para ocultarla, quite solo esa nota. No borre auxiliares, restricciones ni consultas.

Ocultar una fila de Excel no oculta una pregunta. Para preguntas compatibles use `appearance=hidden`; no use `relevant` para ocultar datos obligatorios, porque puede vaciarlos.

La base no necesita carpetas scripts ni media. Si añade fotografías, listas CSV o scripts propios a sus preguntas, conserve esos recursos: esta actualización no elimina dependencias creadas por el autor.

## Completar una encuesta existente

En Adaptar, importe el Excel o ZIP original y marque **Agregar únicamente los campos distritales que faltan**. Revise y cree una copia. Las adiciones, incluidos auxiliares indispensables, se pintan en rosado. Se reutiliza un único mapa de punto fuera de repeticiones. Si hay varias geometrías, revise su significado antes de completar el formulario.

No se sobrescriben campos existentes ni se certifican por su nombre. El registro de cambios señala los que necesitan revisión. Los códigos calculados corresponden al punto, no necesariamente a la comuna elegida para participar u opinar. Las observaciones se agregan visibles y opcionales. No hay bloqueo de envío nuevo sobre el mapa original en esta modalidad de adición: revise los resultados territoriales antes de aprobar la encuesta.

## Evidencia y límites

La base procede de la plantilla probada en Connect 3.24.31 y Survey123 3.24.22 el 19 de octubre de 2026: envío rural y reapertura de solo lectura, con hora final conservada. Esa prueba no equivale a validar cada nuevo diseño, destino web, edición Inbox o dispositivo. Esta integración dispone de pruebas automatizadas de exportación, conservación, controles rurales y proyección. Cada encuesta requiere su prueba real y revisión institucional. El expediente distrital obligatorio se conserva.

Referencia: DE-GINF-018 V4, apartado 10.4, documento suministrado por el usuario. Fuente de capas: https://www.medellin.gov.co/servidormapas/rest/services/ServiciosCiudad/CartografiaBase/MapServer

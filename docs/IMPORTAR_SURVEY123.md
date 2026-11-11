# Traer respuestas de Survey123 a Unificar archivos

1. Abra **Unificar archivos** y pulse **Seleccionar formularios de Survey123**.
2. Conecte su cuenta y portal, o use un perfil configurado en este equipo. Si la sesión ya tiene una conexión de ArcGIS, se reutiliza. La contraseña se retira del formulario al conectar y no se guarda en el proyecto.
3. Busque y marque los formularios individualmente o use **Seleccionar todos**. Al buscar, **Seleccionar resultados** agrega solo los formularios que coinciden y conserva lo seleccionado en otras búsquedas. Puede usar **Deseleccionar resultados** o **Limpiar selección**. Pulse **Agregar respuestas**; se procesarán automáticamente en lotes de hasta diez.
4. Las capas y tablas con datos aparecen como archivos Excel de entrada. Puede mezclarlas con Excel, CSV o paquetes de puntos cargados desde su equipo.
5. Continúe con **Revisar columnas**. Confirme campos, coordenadas e identificadores antes de generar la entrega.

La consulta es de solo lectura: no publica ni modifica formularios o respuestas en ArcGIS. No crea elementos de exportación en el portal. Importa todos los registros accesibles para la cuenta de cada formulario seleccionado, con un máximo de 100.000 registros por formulario. Los límites normales de archivos y tamaño de la sesión siguen vigentes.

Cada tabla de repetición se incorpora como archivo independiente para que ninguna quede ignorada al analizar las columnas. Conserva GlobalID, parentglobalid y otros atributos, además de la referencia de las relaciones del servicio. Una repetición sin ubicación no hereda automáticamente las coordenadas del padre: revise sus vínculos y resuelva los bloqueos antes de preparar capas. No se aplana la relación uno-a-varios ni se promete reconstruirla en el GeoPackage final.

Las geometrías de punto se consultan en WGS84 y se agregan como longitud y latitud; si esos nombres ya existen se usan nombres con prefijo `gps_` para conservar los datos originales. Revise qué columnas corresponden a la ubicación del servicio. Las líneas, polígonos y multipuntos se rechazan explícitamente. Los adjuntos (fotografías, audio, documentos) no se descargan.

La fecha de importación, los identificadores del formulario y servicio, los nombres de tablas y sus conteos quedan en la procedencia de los archivos de la sesión. La copia no se actualiza automáticamente. Para volver a importar un formulario, quite primero todos sus archivos de entrada; esto evita duplicar sus respuestas por accidente.

Si falla algún formulario, su lote de hasta diez se descarta antes de incorporarse. Los lotes anteriores completados se conservan, y los formularios pendientes permanecen seleccionados para volver a intentar. Los límites de 100 archivos por sesión y 2 GB incluyen las tablas de repeticiones. La consulta verifica que cada página devuelva los identificadores solicitados. No constituye una instantánea transaccional: otras personas pueden editar respuestas durante la descarga. Para entregas oficiales, establezca un corte de captura y contraste los conteos con ArcGIS. La revisión distrital y el expediente obligatorio se mantienen.

Si no aparecen formularios, compruebe el portal, la cuenta propietaria y los permisos. Para renovar la lista, use **Cambiar cuenta o actualizar lista** y vuelva a conectar. Se necesita Internet y el conector ArcGIS instalado; el paquete Windows lo incluye con Python 3.13.

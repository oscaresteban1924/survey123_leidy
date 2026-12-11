# Prueba de envío y persistencia en ArcGIS

Fecha: 28 de septiembre de 2026. Connect 3.24.31. Aplicación local 7.18.1.

## Alcance y método

Se actualizó exclusivamente la encuesta de validación ya publicada, Form
`80135895edb84a8c90ae228fdc71bd99`, servicio
`894e03b6a4104e7682f00a3a59d3fb41`, en el portal de Ingeniería UdeA.
No se modificó la configuración GPS del generador de producción.

`scripts/prepare_synthetic_connect.py` restringe la modificación al form_id
`encuesta_23182fb8cd64`, conserva una copia `.before-synthetic.xlsx`, cambia el
título a «Validacion SINTETICA GINF - no produccion» y usa el punto ficticio
6.25, -75.57. El marcador persistido es `SYNTHETIC_TEST_ONLY|FIXED_POINT`.
La versión publicada de la variante es `2026092803`.

La restricción de precisión se retiró SOLO de este archivo de prueba: Connect
reconoce los 5 m del valor predeterminado, pero el cliente web no conserva esa
precisión y bloqueaba el avance. `gps_acc` quedó vacío en los envíos web.
Esta prueba no acredita precisión, autenticidad ni captura real del GPS.

## Resultado observado

Dos envíos terminaron con «Los datos se han enviado correctamente. Gracias.».
La tabla de ArcGIS mostró dos respuestas. No se eliminaron registros ni adjuntos.

| Comprobación | Resultado |
|---|---|
| Primera respuesta | Marcador `GINF_E2E_20260928_SYNTHETIC`, ObjectID 1 |
| Segunda respuesta | Observaciones `GINF_E2E_CONTROL_TECLADO`, ObjectID 2 |
| Cálculo y JavaScript | Persistidos 4 → 8/8 y 5 → 10/10 |
| Entero y decimal | Primera respuesta: 42 y 12.5 |
| Territorio | Comuna 10, barrio 1019; selección La Candelaria |
| Coordenadas | Longitud -75.57; latitud 6.25 |
| Proyección | Tabla: X 4,715,731.87; Y 2,249,307.75 |
| Referencia independiente | PROJ EPSG:4326 → EPSG:9377: X 4715731.870645085; Y 2249307.7471458744; coincide al redondeo de la tabla |
| Selecciones | select_one: Segunda opción; select_multiple: o1; CSV: o2 y o3 |
| Fecha y hora | Tabla: 28/9/26; time 01:00; dateTime 28/9/26 1:00. Falta validar semántica de zona horaria en otros clientes |
| Texto por teclado | Segunda respuesta conserva `TEXTO_TECLADO_CONTROL`, `CONTROL_TECLADO_SIN_REPETIR` y `MULTILINE_TECLADO_CONTROL` |
| Registros de punto | La primera respuesta creó dos filas en m_geopoint, ambas con ParentGlobalID `c220951c-2f9c-4a87-8fdf-e6268ca4847c` |
| Línea | Una fila relacionada con el mismo ParentGlobalID; Shape__Length no nulo (66.86 en la tabla, sin interpretar sus unidades como metros) |
| Adjuntos de ObjectID 1 | PNG 715 B, MP3 8.38 kB, MP4 2.21 kB y firma JPG 4.97 kB; ObjectID 2 sin adjuntos |
| Recuperación de imagen | Imagen completa recuperada: 160×90, 715 B; píxeles RGB idénticos al original sintético de 160×90. ArcGIS la recodificó |

La primera descarga de imagen fue una miniatura de 100×56; se descartó como
prueba de integridad y se recuperó después la imagen completa desde «Ver adjunto».
La descarga automatizada de audio no produjo un archivo verificable. Su presencia,
tamaño y asociación al campo q_audio están comprobados; no se acredita todavía
integridad binaria ni reproducción acústica. Lo mismo aplica al video; la firma
está almacenada y tiene miniatura, pero no se comparó el archivo original.

## Incidencias y límites

1. **Navegación de repeticiones en web:** agregar un segundo punto mostró
   «Página 0 de 11» y dejó el grupo sin campos. Siguiente regresó a la página 1.
   Recorrer las páginas permitió volver al grupo, completar el segundo punto y
   enviar. Es un fallo observado; la causa y una corrección no están verificadas.
2. **Textos del primer envío:** la pregunta condicional y el texto multilínea
   introducidos mediante `fill` aparecieron vacíos en ArcGIS. En el segundo envío,
   con escritura por teclado y Tab, ambos persistieron. Como también se evitó
   agregar repeticiones en el control, no se aisló causalmente el efecto del método
   de escritura frente al de la navegación. No se declara pérdida de datos del
   exportador ni se declara resuelta esta incidencia.
3. **Identificador del dispositivo:** el navegador guardó `deviceid not found`.
   El fixture fue generado para FIELD; probarlo en web no convierte las funciones
   de dispositivo en compatibles. No usar ese valor como identidad fiable.
4. **Paginación:** 3 páginas observadas en Connect frente a 10 iniciales y 11 al
   elegir comuna en web. No hay equivalencia visual certificada entre clientes.
5. **Polígono:** el intento interactivo no produjo geometría confirmada. No se
   da por validada su captura ni persistencia. La compilación de su capa sí existía.
6. **Advertencias coord_x/coord_y:** se observó persistencia numérica correcta
   para un punto contrastado con PROJ; esto acota las advertencias genéricas del
   analizador, pero no sustituye pruebas de extremos, datos ausentes o otros puntos.

## Pendientes que requieren más cobertura

- Aislar y corregir la navegación de repeticiones y repetir el control de textos.
- Coordenadas exactas de las geometrías hijas, polígono y repeticiones anidadas
  con envío real. La existencia de dos filas hijas no prueba por sí sola sus coordenadas.
- Recuperación binaria de audio/video/firma y adjuntos múltiples por pregunta.
- Dispositivo móvil, cámara, micrófono, lectura real de códigos, GPS real, modo sin
  conexión, reintentos y sincronización sin duplicados.
- Servicios dinámicos remotos, todas las variantes y combinaciones del catálogo.
- Matriz de permisos con usuarios de distintos roles; se trabajó como propietario.
- Contraste con la versión oficial de los lineamientos distritales indicada por el usuario.

## Evidencias

- `connect-submission-success-20260928.png`.
- `connect-persisted-attachments-20260928.png`.
- `connect-portal-preflight-20260928.json` conserva las observaciones del analizador.

La validación es parcial y trazable. No certifica equivalencia total con Survey123,
seguridad por roles, funcionamiento móvil sin conexión ni cumplimiento distrital.


## Seguimiento: corrección de páginas (versión sintética 2026092804)

Se corrigió el exportador: al activar `settings.style=pages`, los módulos raíz
usan `field-list` y las preguntas institucionales/sueltas se agrupan en páginas
generadas. Se conserva la jerarquía de repeticiones. El control de fidelidad
rechaza preguntas fuera de una página. La interfaz explica el alcance global.
Referencia: https://doc.arcgis.com/en/survey123/create/main/xlsform-groups-pages.htm

Connect convirtió el XLSForm y completó la publicación sobre el mismo servicio,
sin reemplazarlo. Tanto Connect como web mostraron 7 páginas. En web, agregar
un segundo registro geopoint mantuvo «Página 4 de 7», renderizó los campos y
permitió volver al primer registro y avanzar a las páginas 5, 6 y 7. No apareció
«Página 0». Se introdujeron puntos sintéticos; sus coordenadas almacenadas aún
no se han contrastado.

Un tercer envío fue aceptado. En la tabla principal se verificaron tres filas y
los valores del nuevo control: q_input=4, q_double=8, q_script=8,
q_condition=CONDICION_CON_DOS_REPETICIONES, q_text=TEXTO_CON_DOS_REPETICIONES y
q_viewmultiline=MULTILINE_CON_DOS_REPETICIONES. Los textos se introdujeron con
teclado y Tab. Esto verifica conservación con repeticiones en la versión
corregida; no determina retrospectivamente la causa de los blancos del primer
ensayo ni prueba todas las combinaciones.

Las incidencias 1 y 4 anteriores quedan resueltas para este caso reproducido;
el control pendiente de textos también se completó. Los demás límites y
pendientes continúan vigentes. Evidencia: connect-pages-text-persisted-20260928.png.

Validación local: 253 pruebas pasaron, 5 omitidas y 2 advertencias de dependencias.
Compilación frontend correcta. Los instalables generados anteriormente no se
reconstruyeron con esta corrección y no deben usarse como evidencia de ella.


## Seguimiento de geometrías y entrega del 28 de septiembre

Se exportó el servicio privado a GeoJSON mediante ArcGIS Online. La primera
exportación mostró que los cinco puntos hijos de los tres ensayos previos estaban
en (0,0). Por tanto, esos ensayos no acreditan captura correcta de puntos hijos.
El punto institucional sí correspondía a (-75.57, 6.25). La línea del primer envío
está presente, con ocho vértices; los polígonos anteriores estaban vacíos.

Se realizó un cuarto envío `GINF_GEOMETRIA_TECLADO`, escribiendo las coordenadas
con eventos de teclado y confirmación Tab. La exportación recuperada contiene
exactamente los dos puntos hijos esperados (-75.571, 6.251) y (-75.572, 6.252),
comparados con tolerancia de 1e-8 grados, vinculados al padre
`d14e38fd-37af-4d13-8802-940de66e39b3`. También contiene un polígono con anillo
cerrado de siete posiciones. Es una figura ficticia dibujada sobre el mapa mundial:
no prueba exactitud territorial ni validez topológica para producción. La línea
no se volvió a dibujar en este cuarto ensayo y queda nula en él.

Se aísla una diferencia del método de automatización: `fill` mostraba valores
sin persistirlos en este control; escribir y confirmar por teclado sí los conserva.
No se cambió el generador para ocultar el problema ni se eliminaron ensayos anteriores.

Evidencias numéricas: `geometry-export-initial-20260928.json` y
`geometry-keyboard-verified-20260928.json`. Las exportaciones privadas se conservaron
en Pruebas: `bc217e2622a441f5a9e77962fccca7f5` y
`ccf1955d933e46e89486e5e552a82e87`. No se cambió el acceso público.

La norma oficial indicada por el usuario se contrastó en
`CONTRASTE_DE_GINF_018_V4_20260928.md`. El constructor ahora distingue explícitamente
los requisitos pendientes de estructura, metadatos, diccionario y calidad.

Las cinco pruebas Qt omitidas se ejecutaron tras instalar PySide6 en el entorno de
prueba. Resultado final Python: 259 aprobadas, ninguna omitida, dos advertencias
de deprecación del cliente de pruebas. Navegador: 23 pruebas pasaron en la primera
corrida y las dos restantes pasaron después de corregir un selector desactualizado
y esperar el guardado asíncrono antes de consultar el diseño. No fueron defectos
nuevos del formulario. Wheel y ZIP reconstruidos; instalación limpia del wheel
confirmada con WHEEL_INSTALL_SMOKE_OK 7.18.1, sin ArcPy.

Continúan pendientes: envío real de repeticiones anidadas; recuperación binaria de
audio/video/firma; adjuntos múltiples; listas remotas; roles distintos de propietario;
cámara, micrófono, códigos, GPS de dispositivo, borradores, modo sin conexión y
sincronización. El inventario de aplicaciones de este equipo devolvió Connect,
pero no una aplicación de campo Survey123 disponible. No se simula su resultado.


## Repeticiones anidadas en Connect

Se creó un proyecto local independiente `Validacion anidada GINF 20260928` con dos
viviendas ficticias y dos registros hijos por vivienda. Connect convirtió el archivo
sin error, mostró la página anidada y calculó 4 para una cantidad de 2. El XML
compilado conserva `/m_house` y `/m_house/m_child`. Evidencias:
`nested-preflight-20260928.json` y `connect-nested-preview-20260928.png`.
Esto verifica conversión y cálculo inicial en Connect; no se publicó este proyecto
ni se comprobó persistencia de sus cuatro hijos en ArcGIS. No se enviaron datos GPS
reales del dispositivo.

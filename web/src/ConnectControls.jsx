import {useState} from 'react'

export const hiddenKinds = ['calculate','hidden','username','email','start','end','deviceid']
export const choiceKinds = ['select_one','select_multiple','rank','select_one_from_file','select_multiple_from_file']
export const kinds = {text:'Texto',integer:'Número entero',decimal:'Número decimal',select_one:'Elegir una opción',select_multiple:'Elegir varias opciones',date:'Fecha',time:'Hora',dateTime:'Fecha y hora',image:'Fotografía',note:'Nota informativa',audio:'Audio',file:'Archivo',barcode:'Código de barras o QR',range:'Deslizador',rank:'Orden de preferencia',geopoint:'Punto en el mapa',geotrace:'Línea en el mapa',geoshape:'Área en el mapa',calculate:'Cálculo',hidden:'Campo oculto',username:'Usuario conectado',email:'Correo de la cuenta',start:'Inicio de captura',end:'Fin de captura',deviceid:'Identificador del dispositivo',select_one_from_file:'Una opción desde CSV',select_multiple_from_file:'Varias opciones desde CSV'}
const groups = {
 'Texto y números': [['text','','Texto corto','Una respuesta de una línea'],['text','multiline','Texto largo','Descripción en varias líneas'],['integer','','Número entero','Cantidad sin decimales'],['decimal','','Número decimal','Medidas y valores'],['range','','Deslizador','Valor dentro de un intervalo'],['barcode','','Código de barras o QR','Lectura con la cámara']],
 'Selección': [['select_one','','Una opción','Lista desplegable'],['select_one','horizontal','Opciones horizontales','Selección única con botones'],['select_one','likert','Escala Likert','Grados de acuerdo o valoración'],['select_multiple','','Varias opciones','Casillas de selección'],['rank','','Orden de preferencia','Ordenar todas las alternativas'],['select_one_from_file','','Una opción desde CSV','Lista externa incluida en el paquete'],['select_multiple_from_file','','Varias opciones desde CSV','Lista externa de selección múltiple']],
 'Fecha y hora': [['date','','Fecha','Día, mes y año'],['time','','Hora','Hora y minutos'],['dateTime','','Fecha y hora','Un instante con fecha y hora']],
 'Archivos y mapas': [['image','','Fotografía','Captura en Survey123'],['image','signature','Firma','Firma manuscrita como imagen'],['image','draw','Dibujo','Dibujar sobre un lienzo'],['image','annotate','Imagen con anotaciones','Marcar una fotografía'],['audio','','Audio','Grabación de voz o sonido'],['file','','Archivo','Adjuntar un documento'],['geopoint','','Punto en el mapa','Geometría de un registro repetido'],['geotrace','','Línea en el mapa','Recorrido en un registro repetido'],['geoshape','','Área en el mapa','Polígono en un registro repetido']],
 'Información y cálculos': [['note','','Nota informativa','Instrucciones sin respuesta'],['calculate','','Cálculo','Resultado de una expresión XLSForm'],['hidden','','Campo oculto','Dato que no se muestra al encuestado'],...['username','email','start','end','deviceid'].map(kind=>[kind,'',kinds[kind],'Valor registrado por Survey123'])],
}
const presentations = {
 text:[['','Una línea'],['multiline','Varias líneas'],['predictivetext','Texto predictivo'],['nopredictivetext','Sin predicción']],
 select_one:[['','Desplegable'],['minimal','Desplegable compacto'],['autocomplete','Buscar en opciones'],['horizontal','Horizontal'],['horizontal-compact','Horizontal compacto'],['likert','Escala Likert']],
 select_multiple:[['','Casillas'],['minimal','Compacta'],['horizontal','Horizontal'],['horizontal-compact','Horizontal compacto']],
 select_one_from_file:[['','Estándar'],['minimal','Compacta'],['autocomplete','Buscar en opciones']],
 select_multiple_from_file:[['','Estándar'],['minimal','Compacta']],
 image:[['','Fotografía'],['signature','Firma'],['draw','Dibujo'],['annotate','Anotación'],['multiline','Varias imágenes']],
 audio:[['','Un audio'],['multiline','Varios audios']],file:[['','Un archivo'],['multiline','Varios archivos']],
 integer:[['','Estándar'],['spinner','Control incremental'],['numbers','Teclado numérico']],decimal:[['','Estándar'],['numbers','Teclado numérico']],date:[['','Fecha completa'],['year','Año'],['month-year','Mes y año']],range:[['','Con marcas'],['no-ticks','Sin marcas']],geopoint:[['','Estándar'],['press-to-locate','Pulsar para localizar']],
}

export function ElementCatalog({onAdd,disabled}) {
 const [query,setQuery]=useState(''), [category,setCategory]=useState('Todas')
 const normalize=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
 const entries=Object.entries(groups).filter(([name])=>category==='Todas'||category===name).flatMap(([name,entries])=>entries.filter(e=>normalize(e.join(' ')).includes(normalize(query))).map(entry=>[name,entry]))
 return <section className="connect-catalog" aria-label="Catálogo de preguntas de Connect"><div className="wizard-form"><label>Buscar un tipo de pregunta<input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Firma, mapa, cálculo…"/></label><label>Categoría de preguntas<select value={category} onChange={e=>setCategory(e.target.value)}>{['Todas',...Object.keys(groups)].map(name=><option key={name}>{name}</option>)}</select></label></div><p role="status">{entries.length} elementos disponibles</p><div className="element-palette">{entries.map(([category,[kind,appearance,label,hint]])=><button key={label} aria-label={`Agregar ${label.toLocaleLowerCase('es')}`} disabled={disabled} onClick={()=>onAdd(kind,appearance)}><small>{category}</small><strong>Agregar {label.toLocaleLowerCase('es')}</strong><small>{hint}</small></button>)}</div>{!entries.length&&<p>No se encontraron elementos. Pruebe otra palabra o categoría.</p>}<p>Referencia: Survey123 Connect. La captura, los cálculos y los servicios de ArcGIS se prueban en Connect y en el dispositivo de destino.</p></section>
}

export function ConnectProperties({q,index,questions,onChange,Field}) {
 const choices=presentations[q.kind]
 return <>
 {choices&&!q.dynamic_choices&&<Field label={`${q.kind==='text'?'Presentación del texto':'Presentación de la pregunta'} ${index+1}`}><select value={q.appearance||''} onChange={e=>onChange({appearance:e.target.value})}>{choices.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></Field>}
 {q.kind==='range'&&<Field label={`Incremento del deslizador ${index+1}`} hint="Distancia entre los valores seleccionables; debe ser mayor que cero."><input type="number" min="0.000001" step="any" value={q.range_step??1} onChange={e=>onChange({range_step:Number(e.target.value)})}/></Field>}
 {['geopoint','geotrace','geoshape'].includes(q.kind)&&<p className="inline-guidance">El GPS institucional ocupa la geometría principal. Agregue este mapa a un módulo de registros repetidos para conservar su geometría. «No almacenar» permite usar un mapa auxiliar, pero su respuesta no se guarda como geometría.</p>}
 <details className="wizard-advanced" open={q.kind==='calculate'?true:undefined}><summary>Propiedades avanzadas de Connect</summary><p>Identificador para fórmulas: <code>{'${'+q.id+'}'}</code>. Estas expresiones se conservan en el XLSForm; su ejecución requiere Survey123.</p>
 <Field label={`Insertar referencia en cálculo ${index+1}`} hint="Seleccione el dato que desea utilizar y complete la operación."><select value="" onChange={e=>{if(e.target.value)onChange({calculation:(q.calculation||'')+'${'+e.target.value+'}'})}}><option value="">Seleccione una pregunta</option>{questions.filter(item=>item.id!==q.id).map(item=><option key={item.id} value={item.id}>{item.label||item.id}</option>)}</select></Field>
 {[
 ['calculation','Cálculo XLSForm',"Ejemplo: ${q_cantidad} * ${q_precio}. No use = al principio."],
 ['default','Valor inicial','Texto literal o expresión XLSForm. En opciones use los códigos o1, o2…'],
 ['relevant','Condición avanzada para mostrar','Ejemplo: ${q_cantidad} > 0. Se combina con la condición guiada.'],
 ['constraint','Restricción avanzada',"Ejemplo: . >= 0. Se combina con los límites configurados."],
 ['required_message','Mensaje de respuesta obligatoria','Explique qué dato falta.'],
 ['guidance_hint','Ayuda ampliada','Requiere una ayuda breve en «Ayuda y cuándo mostrar esta pregunta».'],
 ].map(([key,label,hint])=><Field key={key} label={`${label} ${index+1}`} hint={hint}><textarea rows={2} maxLength={key==='required_message'?500:key==='guidance_hint'?1000:2000} value={q[key]||''} onChange={e=>onChange({[key]:e.target.value})}/></Field>)}
 <label className="wizard-check"><input type="checkbox" checked={q.readonly||false} onChange={e=>onChange({readonly:e.target.checked})}/>Solo lectura</label>
 <Field label={`Almacenamiento del campo ${index+1}`} hint="No almacenar elimina este dato de la capa; el valor solo se usa mientras se responde."><select value={q.field_type||''} onChange={e=>onChange({field_type:e.target.value})}><option value="">Automático según el tipo</option><option value="null">No almacenar</option>{!['geopoint','geotrace','geoshape'].includes(q.kind)&&[['esriFieldTypeString','Texto'],['esriFieldTypeInteger','Entero'],['esriFieldTypeDouble','Decimal'],['esriFieldTypeDate','Fecha']].map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></Field>
 </details></>
}

export function RepeatProperties({module,index,onChange,Field}) {
 return <><Field label={`Estructura del módulo ${index+1}`} hint="Un registro repetido sirve, por ejemplo, para agregar varias personas o elementos en una visita."><select value={module.kind||'group'} onChange={e=>onChange({kind:e.target.value,repeat_count:null,repeat_expression:''})}><option value="group">Grupo de preguntas</option><option value="repeat">Registros repetidos</option></select></Field>{module.kind==='repeat'&&<Field label={`Cantidad fija de registros ${index+1}`} hint="Déjelo vacío para que la persona agregue o elimine registros en Survey123."><input type="number" min="1" max="1000" step="1" value={module.repeat_count??''} onChange={e=>onChange({repeat_count:e.target.value===''?null:Number(e.target.value),repeat_expression:e.target.value?'':module.repeat_expression})}/></Field>}</>
}

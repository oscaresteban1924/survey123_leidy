import {useState} from 'react'
import {choiceKinds} from './ConnectControls'
import {modulePath} from './designStructure'

export function DesignSettings({draft,onChange,Field}) {
 const [code,setCode]=useState('en'),[name,setName]=useState('English'),[error,setError]=useState('')
 const languages=draft.languages||[],resources=draft.resources||[]
 const upload=async event=>{
  const file=event.target.files?.[0];event.target.value='';if(!file)return
  try {
   if(file.size>1000000)throw Error('El archivo debe ocupar como máximo 1 MB.')
   if(resources.length>=12)throw Error('El diseño admite hasta 12 recursos.')
   if(!/\.(png|jpe?g|mp3|mp4|csv|js)$/i.test(file.name))throw Error('Seleccione PNG, JPEG, MP3, MP4, CSV o JavaScript.')
   const content=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('No se pudo leer el archivo.'));reader.readAsDataURL(file)})
   if(resources.reduce((sum,r)=>sum+r.content.length,0)+content.length>4000000)throw Error('El conjunto de recursos supera el máximo aproximado de 3 MB.')
   const parts=file.name.split('.'),extension=parts.pop().toLowerCase(),base=parts.join('_').replace(/[^a-zA-Z0-9_-]/g,'_').slice(0,55)
   const resourceName=`user_${base||'archivo'}.${extension}`
   if(resources.some(r=>r.name.toLowerCase()===resourceName.toLowerCase()))throw Error('Ya existe un recurso con ese nombre. Cambie el nombre del archivo para agregar otra versión.')
   onChange({resources:[...resources,{name:resourceName,content}]});setError('')
  }catch(e){setError(e.message)}
 }
 return <details className="wizard-card design-settings"><summary>Idiomas y archivos de apoyo</summary>
 <h3>Idiomas de la encuesta</h3><p>El texto principal está en español. Agregue idiomas y complete las traducciones en cada pregunta o módulo. Los textos institucionales conservan el español como respaldo.</p>
 <div className="wizard-form"><Field label="Código del nuevo idioma" hint="Ejemplos: en, fr, pt, en-US."><input value={code} maxLength={6} onChange={e=>setCode(e.target.value)}/></Field><Field label="Nombre del nuevo idioma"><input value={name} maxLength={50} onChange={e=>setName(e.target.value)}/></Field></div>
 <button className="secondary" disabled={languages.length>=8} onClick={()=>{if(!/^[a-z]{2,3}(-[A-Z]{2})?$/.test(code)||!name.trim()||!/^[-\w À-ÿ]+$/.test(name)||code==='es'||languages.some(l=>l.code===code)){setError('Revise el código y nombre; el idioma no debe estar agregado.');return}onChange({languages:[...languages,{code,name:name.trim()}]});setError('')}}>Agregar idioma</button>
 <Field label="Idioma inicial"><select value={draft.default_language||'es'} onChange={e=>onChange({default_language:e.target.value})}><option value="es">Español</option>{languages.map(l=><option key={l.code} value={l.code}>{l.name}</option>)}</select></Field>
 <ul>{languages.map(language=><li key={language.code}>{language.name} ({language.code}) <button className="text-action" onClick={()=>{const remove=item=>({...item,translations:Object.fromEntries(Object.entries(item.translations||{}).filter(([key])=>key!==language.code))});onChange({languages:languages.filter(l=>l.code!==language.code),default_language:draft.default_language===language.code?'es':draft.default_language,questions:draft.questions.map(remove),modules:(draft.modules||[]).map(remove)})}}>Retirar idioma y sus traducciones</button></li>)}</ul>
 <h3>Archivos del formulario</h3><p>Cargue imágenes de apoyo, medios, tablas CSV o scripts. Se incluyen en el paquete de Connect. Los scripts no se ejecutan en esta aplicación.</p>
 <label className="wizard-field">Agregar archivo de apoyo<input type="file" accept=".png,.jpg,.jpeg,.mp3,.mp4,.csv,.js" onChange={upload}/></label>
 <ul>{resources.map(resource=><li key={resource.name}><code>{resource.name}</code> <button className="text-action" onClick={()=>{const used=draft.questions.some(q=>[q.media_image,q.media_audio,q.media_video].includes(resource.name)||['calculation','constraint','default','relevant'].some(key=>(q[key]||'').includes(resource.name.replace(/\.csv$/,''))))||(draft.modules||[]).some(m=>(m.repeat_expression||'').includes(resource.name.replace(/\.csv$/,'')));if(used){setError('El archivo está referenciado. Retire primero sus referencias.');return}onChange({resources:resources.filter(r=>r.name!==resource.name)})}}>Retirar archivo</button></li>)}</ul>
 {error&&<p role="alert">{error}</p>}</details>
}

export function TranslationEditor({item,languages,onChange,Field,options=true}) {
 if(!languages?.length)return null
 return <details className="wizard-advanced"><summary>Traducciones de {item.label||'este elemento'}</summary>{languages.map(language=>{
  const translation=item.translations?.[language.code]||{}
  const update=patch=>onChange({translations:{...(item.translations||{}),[language.code]:{...translation,...patch}}})
  return <section key={language.code}><h4>{language.name}</h4>{[['label','Texto',250],['hint','Ayuda',500],...(options?[['guidance_hint','Ayuda ampliada',1000],['required_message','Mensaje obligatorio',500],['constraint_message','Mensaje de validación',500]]:[])].map(([key,label,max])=><Field key={key} label={`${label} (${language.code}) de ${item.id}`} hint="Si queda vacío, se utiliza el texto español."><input maxLength={max} value={translation[key]||''} onChange={e=>update({[key]:e.target.value})}/></Field>)}{options&&item.choices?.length>0&&<Field label={`Opciones (${language.code}) de ${item.id}`} hint="Una línea por opción, en el mismo orden. Una línea vacía conserva la etiqueta española."><textarea value={(translation.choices||[]).join('\n')} onChange={e=>update({choices:e.target.value?e.target.value.split('\n'):[]})}/></Field>}</section>
 })}</details>
}

export function ExtendedQuestion({q,index,draft,onChange,Field}) {
 const prior=draft.questions.slice(0,index)
 return <>
 {choiceKinds.includes(q.kind)&&q.kind!=='rank'&&!q.dynamic_choices&&<details className="wizard-advanced"><summary>Opciones que dependen de otra respuesta</summary><Field label={`Lista principal ${index+1}`} hint="Primero seleccione la pregunta principal y después relacione cada opción."><select value={q.filter_by||''} onChange={e=>onChange({filter_by:e.target.value,choice_parents:e.target.value?q.choices.map(()=>0):[]})}><option value="">Sin dependencia</option>{prior.filter(p=>['select_one','select_one_from_file'].includes(p.kind)&&!p.dynamic_choices).map(p=><option key={p.id} value={p.id}>{p.label||p.id}</option>)}</select></Field>{q.filter_by&&q.choices.map((choice,n)=><Field key={n} label={`Respuesta principal para ${choice||`opción ${n+1}`}`}><select value={q.choice_parents?.[n]||0} onChange={e=>onChange({choice_parents:q.choices.map((_,i)=>i===n?Number(e.target.value):(q.choice_parents?.[i]||0))})}><option value="0">Seleccione una respuesta</option>{(prior.find(p=>p.id===q.filter_by)?.choices||[]).map((label,i)=><option key={i} value={i+1}>{label}</option>)}</select></Field>)}</details>}
 {['select_one','select_multiple'].includes(q.kind)&&<details className="wizard-advanced"><summary>Lista dinámica desde una capa ArcGIS</summary><p>La consulta se ejecuta en Survey123, con los permisos de quien responde. Seleccione el destino «Aplicación de campo clásica (Connect)». La aplicación no consulta la URL ni guarda credenciales.</p><label className="wizard-check"><input type="checkbox" checked={!!q.dynamic_choices} onChange={e=>onChange({dynamic_choices:e.target.checked?{url:'',value_field:'',label_field:'',filter_field:'',filter_question:''}:null,...(e.target.checked?{choices:[],filter_by:'',choice_parents:[],appearance:'',min_selections:null,max_selections:null,translations:Object.fromEntries(Object.entries(q.translations||{}).map(([code,t])=>[code,{...t,choices:[]}]))}:{})})}/>Usar opciones de un servicio en lugar de opciones locales</label>{q.dynamic_choices&&<>{[['url','URL HTTPS de la capa'],['value_field','Campo de código'],['label_field','Campo de etiqueta'],['filter_field','Campo para filtrar (opcional)']].map(([key,label])=><Field key={key} label={`${label} ${index+1}`}><input value={q.dynamic_choices[key]} maxLength={key==='url'?1000:64} onChange={e=>onChange({dynamic_choices:{...q.dynamic_choices,[key]:e.target.value}})}/></Field>)}<Field label={`Respuesta para filtrar el servicio ${index+1}`}><select value={q.dynamic_choices.filter_question} onChange={e=>onChange({dynamic_choices:{...q.dynamic_choices,filter_question:e.target.value}})}><option value="">Sin filtro</option>{prior.map(p=><option key={p.id} value={p.id}>{p.label||p.id}</option>)}</select></Field></>}</details>}
 <details className="wizard-advanced"><summary>Medios de apoyo</summary>{[['media_image','Imagen',/\.(png|jpe?g)$/],['media_audio','Audio',/\.mp3$/]].map(([key,label,pattern])=><Field key={key} label={`${label} de la pregunta ${index+1}`} hint="Cargue los archivos en «Idiomas y archivos de apoyo»."><select value={q[key]||''} onChange={e=>onChange({[key]:e.target.value})}><option value="">Sin archivo</option>{(draft.resources||[]).filter(r=>pattern.test(r.name)).map(r=><option key={r.name}>{r.name}</option>)}</select></Field>)}<p className="field-help">Los videos de apoyo no tienen reproducción validada en Survey123. Para recibir videos del encuestado, utilice una pregunta de archivo.</p>{q.media_video&&<p role="alert">Este diseño contiene un video de apoyo sin compatibilidad validada. <button type="button" className="text-action" onClick={()=>onChange({media_video:''})}>Retirar referencia al video</button></p>}</details>
 <TranslationEditor item={q} languages={draft.languages} onChange={onChange} Field={Field}/>
 </>
}

export function NestedModule({module,index,modules,languages,onChange,Field}) {
 const candidates=modules.filter(m=>m.id!==module.id).filter(m=>{try{return !modulePath(m.id,modules).includes(module.id)}catch{return false}})
 return <><Field label={`Contenedor del módulo ${index+1}`} hint="Los elementos del módulo aparecen antes de sus módulos hijos."><select value={module.parent||''} onChange={e=>onChange({parent:e.target.value,page:e.target.value?false:module.page})}><option value="">Nivel principal</option>{candidates.map(m=><option key={m.id} value={m.id}>{m.label||m.id}</option>)}</select></Field><label className="wizard-check"><input type="checkbox" checked={module.page||false} disabled={!!module.parent} onChange={e=>onChange({page:e.target.checked})}/>Activar organización por páginas</label><p className="field-help">Si algún módulo activa esta opción, cada módulo principal se muestra en una página. Las preguntas generales se agrupan en su propia página; los módulos hijos permanecen dentro de su sección.</p>{module.kind==='repeat'&&<Field label={`Cantidad de registros por expresión ${index+1}`} hint="Alternativa a la cantidad fija. Use una pregunta anterior, por ejemplo ${q_cantidad}."><input maxLength={2000} value={module.repeat_expression||''} onChange={e=>onChange({repeat_expression:e.target.value,repeat_count:e.target.value?null:module.repeat_count})}/></Field>}<TranslationEditor item={module} languages={languages} onChange={onChange} Field={Field} options={false}/></>
}

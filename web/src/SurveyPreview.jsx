import {localizeDraft, optionEntries} from './designStructure'
import { useId, useState } from 'react'
import {hiddenKinds, kinds} from './ConnectControls'
import { answerIssues, visibleQuestionIds } from './designValidation'

export default function SurveyPreview({ draft:original, answers, onAnswer, checked, onCheck, onReset }) {
  const prefix=useId(), [device,setDevice]=useState('phone'), [selectedLanguage,setLanguage]=useState(''), [page,setPage]=useState('')
  const language=(original.languages||[]).some(l=>l.code===selectedLanguage)||selectedLanguage==='es'?selectedLanguage:(original.default_language||'es')
  const draft=localizeDraft(original,language)
  const visible=visibleQuestionIds(draft.questions,answers)
  const activePage=(draft.modules||[]).some(m=>m.page&&m.id===page)?page:''
  const issues=collectIssues(draft,'',answers,{})
  const limited=draft.questions.some(q=>q.input_mask||q.accepted_files||q.required_expression||q.readonly_expression||q.visible_expression||q.warning_expression||q.appearance||q.dynamic_choices||q.calculation||q.relevant||q.constraint||q.default||q.readonly||hiddenKinds.includes(q.kind))
  return <aside id="survey-live-preview" className={`designer-preview preview-${device}`} aria-label="Vista previa orientativa">
    <header className="live-preview-heading"><div><span className="eyebrow">VISTA PREVIA EN VIVO</span><h2 tabIndex={-1}>Pruebe su formulario</h2></div><span className="live-indicator">Actualizada</span></header>
    <div className="preview-device" aria-label="Ancho de la vista previa"><button aria-pressed={device==='phone'} onClick={()=>setDevice('phone')}>Teléfono</button><button aria-pressed={device==='wide'} onClick={()=>setDevice('wide')}>Pantalla amplia</button></div>
    {!!draft.languages?.length&&<label className="wizard-field">Idioma de la vista previa<select aria-label="Idioma de la vista previa" value={language} onChange={e=>setLanguage(e.target.value)}><option value="es">Español</option>{draft.languages.map(l=><option key={l.code} value={l.code}>{l.name}</option>)}</select></label>}
    {(draft.modules||[]).some(m=>m.page)&&<label className="wizard-field">Página de ejemplo<select aria-label="Página de ejemplo" value={activePage} onChange={e=>setPage(e.target.value)}><option value="">Todas las páginas</option>{draft.modules.filter(m=>m.page).map(m=><option key={m.id} value={m.id}>{m.label}</option>)}</select></label>}
    <p className="preview-instructions">Responda las preguntas para probar sus condiciones. Los cambios del editor aparecen aquí.</p>
    {limited&&<p className="inline-guidance" role="status">Vista parcial: las expresiones, formatos especiales, valores iniciales y campos automáticos no se ejecutan aquí. Se muestran controles orientativos; la validación completa se realiza en Connect.</p>}
    <div className="survey-preview-sheet"><div className="preview-form-heading"><span>ENCUESTA · BORRADOR</span><h3>{draft.title || 'Su nueva encuesta'}</h3><p>{draft.purpose || 'El objetivo aparecerá aquí cuando lo escriba.'}</p><small>* Respuesta obligatoria</small></div>
    <details className="preview-territory"><summary>Ubicación y datos de captura incluidos</summary><p>Mapa con pin o GPS · comuna y barrio automáticos · fecha y horas · dispositivo · X/Y sin scripts · identificador{draft.manzana ? ' · manzana catastral' : ''}.</p><p>Precisión configurada: {draft.accuracy ? `${draft.accuracy} metros` : 'por definir'}. ID, X/Y, fecha, horas, dispositivo y manzana permanecen ocultos. Observaciones es visible y opcional. Estos campos se incorporan al XLSForm. Se comprueban en Survey123.</p></details>
    {!draft.questions.length && <div className="preview-empty"><span aria-hidden="true">＋</span><h4>Su formulario empieza aquí</h4><p>En el paso «Preguntas del formulario», agregue una pregunta o elija una plantilla. Podrá responderla en esta vista.</p></div>}
    <TreePreview draft={draft} parent="" values={answers} ancestors={{}} onChange={onAnswer} checked={checked} prefix={prefix} page={activePage} recordCount={countRecords(answers)}/>
    {draft.questions.some(q=>hiddenKinds.includes(q.kind))&&<details className="preview-territory"><summary>Campos automáticos y ocultos del diseño</summary><ul>{draft.questions.filter(q=>hiddenKinds.includes(q.kind)).map(q=><li key={q.id}>{q.label||q.id} · {kinds[q.kind]}{q.calculation&&<code>{q.calculation}</code>}</li>)}</ul><p>No se muestran al encuestado. Sus valores se comprueban en Survey123.</p></details>}
    {!!draft.questions.length && <div className="preview-test-actions"><button className="primary" onClick={onCheck}>Comprobar respuestas de ejemplo</button><button className="text-action" onClick={onReset}>Limpiar respuestas de ejemplo</button></div>}
    {checked && <div role="status" className="preview-checks"><strong>{issues.length ? `${issues.length} respuestas requieren corrección` : 'Las respuestas comprobables superan los controles de ejemplo'}</strong><ul>{issues.map(issue=><li key={issue.id}><strong>{issue.label}:</strong> {issue.message}</li>)}</ul><p>No comprueba adjuntos, mapas, expresiones XLSForm, valores iniciales ni el envío real.</p></div>}
    </div><p className="preview-count">{visible.size} de {draft.questions.length} preguntas propias visibles{draft.questions.length-visible.size>0 ? ` · ${draft.questions.length-visible.size} pendientes de una condición` : ''}.</p><p className="preview-limit">Las respuestas de ejemplo no se envían ni se guardan. Al modificar el diseño se reinician. Esta vista aproxima el formulario; el diseño final y las funciones de captura se comprueban en Survey123.</p>
  </aside>
}

function QuestionList({draft,questions,answers,onAnswer,checked,prefix}) {
 const visible=visibleQuestionIds(draft.questions,answers), issues=answerIssues(questions,answers,draft.questions)
 return questions.filter(q=>visible.has(q.id)&&!hiddenKinds.includes(q.kind)).map((q,index,list)=>{
  const id=`${prefix}-${q.id}`,error=checked&&issues.find(issue=>issue.id===q.id),label=`${q.label||'Pregunta sin título'}${q.required?' *':''}`
  const described=[q.hint?id+'-hint':'',error?id+'-error':''].filter(Boolean).join(' ')||undefined
  const props={id,'aria-label':label,'aria-describedby':described,'aria-invalid':!!error,'aria-required':q.required,disabled:!!q.readonly||!!q.calculation}
  const module=(draft.modules||[]).find(m=>m.id===q.module), kind=q.kind.replace('_from_file','')
  let control
  if(q.dynamic_choices) control=<div className="preview-photo" id={id}><strong>Opciones consultadas en Survey123</strong><small>La conexión, los permisos y el filtro de la capa se prueban en el cliente de destino.</small></div>
  else if(q.appearance==='geocode') control=<div className="preview-photo" id={id}><strong>Búsqueda de dirección</strong><small>La búsqueda y el servicio de direcciones se comprueban en Survey123.</small></div>
  else if(q.calculation) control=<div className="preview-photo" id={id}>Valor calculado en Survey123<code>{q.calculation}</code></div>
  else if(kind==='select_one') control=['horizontal','horizontal-compact','likert'].includes(q.appearance)?<fieldset disabled={props.disabled}><legend>{label}</legend>{optionEntries(q,answers).map(([n,choice])=><label className="preview-option" key={n}><input type="radio" name={id} value={n+1} checked={answers[q.id]===String(n+1)} onChange={e=>onAnswer(q.id,e.target.value)}/>{choice}</label>)}</fieldset>:<select {...props} value={answers[q.id]||''} onChange={e=>onAnswer(q.id,e.target.value)}><option value="">Seleccione una opción</option>{optionEntries(q,answers).map(([n,choice])=><option key={n} value={n+1}>{choice}</option>)}</select>
  else if(kind==='select_multiple') control=<fieldset disabled={props.disabled} aria-describedby={described} aria-invalid={!!error}><legend>{label}</legend>{optionEntries(q,answers).map(([n,choice])=><label className="preview-option" key={n}><input type="checkbox" checked={(answers[q.id]||[]).includes(String(n+1))} onChange={e=>onAnswer(q.id,e.target.checked?[...(answers[q.id]||[]),String(n+1)]:(answers[q.id]||[]).filter(value=>value!==String(n+1)))}/>{choice}</label>)}</fieldset>
  else if(kind==='rank') {const order=answers[q.id]||q.choices.map((_,i)=>String(i+1));control=<div id={id}><ol className="preview-ranking">{order.map((code,i)=><li key={code}><span>{q.choices[Number(code)-1]}</span>{[-1,1].map(offset=><button key={offset} disabled={props.disabled||i+offset<0||i+offset>=order.length} aria-label={`${offset<0?'Subir':'Bajar'} ${q.choices[Number(code)-1]}`} onClick={()=>{const next=[...order];[next[i],next[i+offset]]=[next[i+offset],next[i]];onAnswer(q.id,next)}}>{offset<0?'↑':'↓'}</button>)}</li>)}</ol><button disabled={props.disabled} onClick={()=>onAnswer(q.id,order)}>Confirmar este orden</button></div>}
  else if(['image','audio','file','geopoint','geotrace','geoshape'].includes(kind)) control=<div id={id} className="preview-photo"><span aria-hidden="true">▧</span><strong>{q.appearance==='signature'?'Firma manuscrita':q.appearance==='draw'?'Dibujo':q.appearance==='annotate'?'Imagen con anotaciones':kinds[kind]}</strong><small>La captura y el archivo se prueban en Survey123.</small></div>
  else if(kind==='text'&&q.appearance==='multiline') control=<textarea {...props} rows={3} placeholder="Escriba su respuesta" value={answers[q.id]??''} onChange={e=>onAnswer(q.id,e.target.value)}/>
  else if(kind==='range') control=<><input {...props} type="range" min={q.minimum??0} max={q.maximum??10} step={q.range_step??1} value={answers[q.id]??q.minimum??0} onChange={e=>onAnswer(q.id,e.target.value)}/><output htmlFor={id}>{answers[q.id]??'Seleccione un valor'}</output></>
  else control=<input {...props} type={kind==='dateTime'?'datetime-local':kind==='barcode'?'text':['text','date','time'].includes(kind)?kind:'number'} min={q.minimum??undefined} max={q.maximum??undefined} step={kind==='decimal'?'any':kind==='time'||kind==='dateTime'?60:1} value={answers[q.id]??''} onChange={e=>onAnswer(q.id,e.target.value)}/>
  return <div key={q.id}><div className={`preview-question ${error?'has-error':''}`}>{q.kind==='note'?<div className="preview-note">{q.label||'Nota informativa'}</div>:<>{kind!=='select_multiple'&&<label htmlFor={id}>{label}</label>}{control}</>}{q.media_image&&(draft.resources||[]).find(r=>r.name===q.media_image)&&<img className="preview-media" alt={`Imagen de apoyo: ${q.label}`} src={`data:image/${q.media_image.endsWith('.png')?'png':'jpeg'};base64,${draft.resources.find(r=>r.name===q.media_image).content}`}/>}{['audio','video'].map(type=>{const resource=(draft.resources||[]).find(r=>r.name===q['media_'+type]);if(!resource)return null;return type==='audio'?<audio key={type} className="preview-media" controls preload="none" aria-label={`Audio de apoyo: ${q.label}`} src={`data:audio/mpeg;base64,${resource.content}`}/>:<video key={type} className="preview-media" controls preload="none" aria-label={`Vídeo de apoyo: ${q.label}`} src={`data:video/mp4;base64,${resource.content}`}/>})}{(q.required_expression||q.readonly_expression||q.visible_expression||q.warning_expression||q.input_mask)&&<small>Las reglas y el formato de entrada de esta pregunta se comprueban en Survey123.</small>}{q.relevant&&<small>Visibilidad pendiente de evaluar en Connect.</small>}{q.hint&&<small id={id+'-hint'}>{q.hint}</small>}{q.guidance_hint&&<details><summary>Más información</summary><p>{q.guidance_hint}</p></details>}{error&&<p id={id+'-error'} className="preview-field-error">{error.message}</p>}</div></div>
 })
}

function countRecords(values) {
 return Object.entries(values).filter(([key,value])=>key.startsWith('m_')&&Array.isArray(value)).reduce((sum,[,records])=>sum+records.length+records.reduce((n,record)=>n+countRecords(record),0),0)
}
function collectIssues(draft,parent,values,ancestors,prefix='',depth=0) {
 if(depth>6)return [{id:'structure-'+prefix,label:'Estructura',message:'Revise los módulos anidados.'}]
 const context={...ancestors,...values}
 const issues=answerIssues(draft.questions.filter(q=>(q.module||'')===parent),context,draft.questions).map(issue=>({...issue,id:prefix+issue.id,label:prefix?`${prefix}: ${issue.label}`:issue.label}))
 for(const module of (draft.modules||[]).filter(m=>(m.parent||'')===parent)) {
  if(module.kind==='repeat') (values[module.id]||[{}]).forEach((record,index)=>issues.push(...collectIssues(draft,module.id,record,context,`${prefix} ${module.label} ${index+1}`,depth+1)))
  else issues.push(...collectIssues(draft,module.id,values,ancestors,prefix,depth+1))
 }
 return issues
}
function TreePreview({draft,parent,values,ancestors,onChange,checked,prefix,page,recordCount,depth=0}) {
 if(depth>6)return <p role="alert">Revise la profundidad de los módulos.</p>
 const context={...ancestors,...values}
 return <><QuestionList draft={draft} questions={draft.questions.filter(q=>(q.module||'')===parent)} answers={context} onAnswer={onChange} checked={checked} prefix={prefix}/>
 {(draft.modules||[]).filter(m=>(m.parent||'')===parent&&(!page||parent||!m.page||m.id===page)).map(module=>{
  const heading=<header className="preview-module-heading"><h4>{module.label||'Módulo sin título'}</h4>{module.page&&<small>Página del formulario</small>}{module.hint&&<p>{module.hint}</p>}</header>
  if(module.kind!=='repeat') return <section className="preview-group" key={module.id}>{heading}<TreePreview draft={draft} parent={module.id} values={values} ancestors={ancestors} onChange={onChange} checked={checked} prefix={prefix} page={page} recordCount={recordCount} depth={depth+1}/></section>
  const records=values[module.id]||[{}]
  const set=(index,id,value)=>onChange(module.id,records.map((record,i)=>i===index?{...record,[id]:value}:record))
  return <section key={module.id} className="preview-repeat" aria-label={`Registros de ${module.label}`}>{heading}<small>{module.repeat_expression?`Cantidad calculada en Connect: ${module.repeat_expression}. Aquí puede probar registros manualmente.`:module.repeat_count?`${module.repeat_count} registros en Survey123; aquí puede probar hasta 10.`:'Agregue registros de ejemplo para probar las preguntas.'}</small>{records.map((record,index)=><section className="preview-repeat-record" key={index}><strong>Registro {index+1}</strong><TreePreview draft={draft} parent={module.id} values={record} ancestors={context} onChange={(id,value)=>set(index,id,value)} checked={checked} prefix={`${prefix}-${module.id}-${index}`} page={page} recordCount={recordCount} depth={depth+1}/>{records.length>1&&<button onClick={()=>onChange(module.id,records.filter((_,i)=>i!==index))}>Quitar registro de ejemplo {index+1}</button>}</section>)}<button disabled={recordCount>=50||records.length>=Math.min(module.repeat_count||10,10)} onClick={()=>onChange(module.id,[...records,{}])}>Agregar registro de ejemplo</button></section>
 })}</>
}

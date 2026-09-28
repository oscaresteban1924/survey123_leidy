import {useEffect,useRef,useState} from 'react'

const formats = [
  ['text','Escribir una respuesta','Por ejemplo: nombre del lugar o una observación.','Respuesta escrita'],
  ['yesno','Responder sí o no','Por ejemplo: ¿El lugar necesita mantenimiento?','○ Sí   ○ No'],
  ['select_one','Elegir una respuesta','Por ejemplo: Bueno, Regular o Malo.','○ Bueno   ○ Regular   ○ Malo'],
  ['select_multiple','Elegir varias respuestas','Por ejemplo: iluminación, limpieza y seguridad.','☑ Iluminación   ☑ Limpieza'],
  ['integer','Indicar una cantidad','Por ejemplo: número de personas o de elementos.','123'],
  ['decimal','Indicar una medida','Por ejemplo: distancia o superficie con decimales.','12,5'],
  ['date','Elegir una fecha','Por ejemplo: fecha de la visita.','Día / Mes / Año'],
  ['image','Tomar una fotografía','Por ejemplo: una imagen del estado del lugar.','Fotografía'],
]

export default function QuestionAssistant({onAdd,onClose,sectionName}) {
  const dialog=useRef(null), title=useRef(null), returnFocus=useRef(null)
  const [step,setStep]=useState(0),[label,setLabel]=useState(''),[format,setFormat]=useState(''),[choices,setChoices]=useState(['','']),[required,setRequired]=useState(true),[error,setError]=useState('')
  const selected=formats.find(item=>item[0]===format)
  const needsChoices=['select_one','select_multiple'].includes(format)
  useEffect(()=>{returnFocus.current=document.activeElement;dialog.current.showModal();return ()=>returnFocus.current?.focus()},[])
  useEffect(()=>{title.current?.focus()},[step])
  const next=()=>{
    if(step===0&&!label.trim()){setError('Escriba la pregunta que leerá la persona.');return}
    if(step===1&&!format){setError('Seleccione cómo quiere que le respondan.');return}
    if(step===2&&needsChoices&&(choices.length<2||choices.some(c=>!c.trim())||new Set(choices.map(c=>c.trim().toLocaleLowerCase('es'))).size!==choices.length)){setError('Escriba al menos dos respuestas diferentes. Complete o quite las opciones vacías.');return}
    setError('');setStep(step+1)
  }
  const add=()=>{onAdd({label:label.trim(),kind:format==='yesno'?'select_one':format,required,choices:format==='yesno'?['Sí','No']:needsChoices?choices.map(c=>c.trim()):[]});onClose()}
  return <dialog ref={dialog} className="question-assistant" aria-labelledby="question-assistant-title" onCancel={e=>{e.preventDefault();onClose()}}>
    <header><span>Nueva pregunta · {step+1} de 4</span><button type="button" onClick={onClose} aria-label="Cerrar asistente de pregunta">Cerrar</button></header>
    <h2 id="question-assistant-title" ref={title} tabIndex={-1}>{['¿Qué quiere preguntar?','¿Cómo deben responder?','Complete las respuestas','Revise su nueva pregunta'][step]}</h2>
    <p className="assistant-destination">Se agregará en: <strong>{sectionName||'Preguntas generales'}</strong>.</p>
    {step===0&&<><label className="assistant-label">Escriba su pregunta<textarea maxLength={250} value={label} onChange={e=>{setLabel(e.target.value);setError('')}} placeholder="Por ejemplo: ¿En qué estado se encuentra el lugar?"/></label><p>Escriba tal como se lo preguntaría a una persona. Podrá cambiarlo después.</p><div className="assistant-examples"><span>Puede partir de un ejemplo:</span>{['¿En qué estado se encuentra el lugar?','¿Requiere mantenimiento?','¿Cuántas personas asistieron?'].map(text=><button type="button" key={text} onClick={()=>{setLabel(text);setError('')}}>{text}</button>)}</div></>}
    {step===1&&<div className="answer-formats" role="group" aria-label="Formas de responder">{formats.map(([kind,name,hint,sample])=><button type="button" key={kind} aria-pressed={format===kind} onClick={()=>{setFormat(kind);setError('')}}><strong>{name}</strong><span>{hint}</span><small aria-hidden="true">{sample}</small></button>)}</div>}
    {step===2&&<><p><strong>{label}</strong></p>{needsChoices?<section className="assistant-options"><p>Escriba las respuestas que podrá elegir. Agregue tantas como necesite.</p>{choices.map((choice,n)=><div key={n}><label>Respuesta {n+1}<input maxLength={200} value={choice} placeholder={['Por ejemplo: Bueno','Por ejemplo: Regular'][n]||'Otra respuesta'} onChange={e=>{setChoices(choices.map((c,i)=>i===n?e.target.value:c));setError('')}}/></label><button type="button" aria-label={`Quitar respuesta ${n+1}`} onClick={()=>setChoices(choices.filter((_,i)=>i!==n))}>Quitar</button></div>)}<button type="button" disabled={choices.length>=100} onClick={()=>setChoices([...choices,''])}>Añadir otra respuesta</button></section>:<div className="assistant-sample"><strong>{selected?.[1]}</strong><p>{format==='yesno'?'Las respuestas serán Sí y No.':selected?.[2]}</p></div>}<label className="assistant-required"><input type="checkbox" checked={required} onChange={e=>setRequired(e.target.checked)}/>La persona debe responder para continuar</label><p>Desmarque esta casilla si puede dejar la respuesta vacía.</p></>}
    {step===3&&<><p>Así quedará el contenido. Después de agregarlo podrá probar la encuesta.</p><section className="assistant-sample"><h3>{label}</h3><p>{selected?.[1]} · {required?'Respuesta obligatoria':'Respuesta opcional'}</p>{(needsChoices||format==='yesno')&&<ul>{(format==='yesno'?['Sí','No']:choices).map((c,i)=><li key={i}>{c}</li>)}</ul>}</section><p>Para archivos, firmas, cálculos y otras funciones, el editor conserva el catálogo completo.</p></>}
    {error&&<p className="assistant-error" role="alert">{error}</p>}
    <footer><button type="button" onClick={()=>{if(step===0)onClose();else {setStep(step-1);setError('')}}}>{step===0?'Cancelar':'Anterior'}</button><button type="button" className="primary" onClick={step===3?add:next}>{step===3?'Agregar a mi encuesta':'Continuar'}</button></footer>
  </dialog>
}

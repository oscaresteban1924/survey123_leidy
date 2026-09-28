import {useRef,useState} from 'react'

const entries=[
 ['text','Respuesta escrita','La persona escribe con sus palabras.','Aa'],
 ['yesno','Sí o no','La persona elige entre Sí y No.','✓'],
 ['select_one','Una opción','La persona elige una de sus respuestas.','○'],
 ['select_multiple','Varias opciones','La persona puede marcar varias respuestas.','☑'],
 ['integer','Cantidad','Número de personas o elementos.','123'],
 ['date','Fecha','Día, mes y año.','▦'],
 ['image','Fotografía','Tomar o adjuntar una imagen.','▧'],
 ['longtext','Descripción larga','Escribir una respuesta de varias líneas.','¶'],
]
export default function QuestionPalette({onAdd,onMore,onCancel,disabled}){
 const [label,setLabel]=useState(''),[selected,setSelected]=useState('text'),[choices,setChoices]=useState(['','']),[required,setRequired]=useState(true),[error,setError]=useState('')
 const title=useRef(null),alert=useRef(null)
 const needsChoices=['select_one','select_multiple'].includes(selected)
 const submit=()=>{
   let message=!label.trim()?'Escriba lo que quiere preguntarle a la persona.':needsChoices&&(choices.length<2||choices.some(c=>!c.trim())||new Set(choices.map(c=>c.trim().toLocaleLowerCase('es'))).size!==choices.length)?'Complete al menos dos respuestas diferentes. Quite las filas que no vaya a utilizar.':''
   if(message){setError(message);requestAnimationFrame(()=>{const target=!label.trim()?title.current:alert.current;target?.focus();target?.scrollIntoView({block:'center'})});return}
   onAdd(selected==='yesno'?'select_one':selected==='longtext'?'text':selected,{label:label.trim(),required,appearance:selected==='longtext'?'multiline':'',choices:selected==='yesno'?['Sí','No']:needsChoices?choices.map(c=>c.trim()):[]})
 }
 return <section className="question-palette question-composer" aria-label="Agregar una pregunta">
  <header><h3>Nueva pregunta</h3><p>Complete esta tarjeta y pulse «Agregar a la encuesta» al terminar.</p></header>
  <label className="composer-title"><strong>1. ¿Qué quiere preguntar?</strong><input ref={title} maxLength={250} value={label} placeholder="Ejemplo: ¿En qué estado se encuentra el lugar?" onChange={e=>{setLabel(e.target.value);setError('')}}/></label>
  <div className="composer-formats"><strong>2. ¿Cómo deben responder?</strong><div className="question-palette-grid" role="group" aria-label="Forma de respuesta">{entries.slice(0,4).map(([kind,name,hint,icon])=><button type="button" key={kind} disabled={disabled} aria-pressed={selected===kind} onClick={()=>{setSelected(kind);setError('')}}><span aria-hidden="true">{icon}</span><span><strong>{name}</strong><small>{hint}</small></span></button>)}</div><details className="composer-extra-types"><summary>Fecha, fotografía y otras respuestas</summary><div className="question-palette-grid">{entries.slice(4).map(([kind,name,hint,icon])=><button type="button" key={kind} disabled={disabled} aria-pressed={selected===kind} onClick={()=>{setSelected(kind);setError('')}}><span aria-hidden="true">{icon}</span><span><strong>{name}</strong><small>{hint}</small></span></button>)}</div></details></div>
  {needsChoices?<section className="composer-choices"><h4>3. Escriba las respuestas que podrá elegir</h4>{choices.map((value,n)=><div key={n}><label>Respuesta {n+1}<input maxLength={200} value={value} placeholder={n===0?'Ejemplo: Bueno':n===1?'Ejemplo: Necesita mantenimiento':'Otra respuesta'} onChange={e=>{setChoices(choices.map((c,i)=>i===n?e.target.value:c));setError('')}}/></label><button type="button" aria-label={`Quitar respuesta ${n+1}`} onClick={()=>setChoices(choices.filter((_,i)=>i!==n))}>Quitar</button></div>)}<button type="button" disabled={choices.length>=100} onClick={()=>setChoices([...choices,''])}>+ Añadir respuesta</button></section>:<div className="composer-answer" aria-label="Ejemplo del formato de respuesta"><strong>La persona verá:</strong><p>{selected==='yesno'?'○ Sí     ○ No':selected==='image'?'Un control para tomar o adjuntar una fotografía.':selected==='date'?'Un campo para elegir día, mes y año.':selected==='integer'?'Un campo para escribir una cantidad.':selected==='longtext'?'Un espacio para escribir una respuesta larga.':'Un campo para escribir su respuesta.'}</p></div>}
  <label className="composer-required"><input type="checkbox" checked={required} onChange={e=>setRequired(e.target.checked)}/>La persona debe responder esta pregunta</label>
  {error&&<p ref={alert} tabIndex={-1} role="alert" className="composer-error">{error}</p>}
  <footer><button type="button" className="secondary" onClick={onCancel}>Cancelar</button><button type="button" className="primary" disabled={disabled} onClick={submit}>Agregar a la encuesta</button></footer>
  <details className="composer-other"><summary>Necesito otro tipo de pregunta</summary><p>El catálogo incluye firmas, archivos, cálculos y otras opciones.</p><button type="button" onClick={onMore}>Ver todos los tipos de pregunta</button></details>
 </section>
}

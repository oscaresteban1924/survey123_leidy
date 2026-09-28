import {useRef} from 'react'

export default function ChoiceEditor({q,index,advanced,Field,onChange}) {
  const list = useRef(null), addButton = useRef(null)
  const focusOption = n => requestAnimationFrame(()=>(list.current?.querySelectorAll('input')[n] || addButton.current)?.focus())
  const reshape = indices => onChange({
    choices: indices.map(i=>i===null?'':q.choices[i]),
    choice_parents: q.filter_by ? indices.map(i=>i===null?0:(q.choice_parents?.[i]||0)) : [],
    translations: Object.fromEntries(Object.entries(q.translations||{}).map(([code,t])=>[code,{...t,choices:indices.map(i=>i===null?'':(t.choices?.[i]||''))}]))
  })
  return <section className="choice-editor" aria-label={`Respuestas disponibles de la pregunta ${index+1}`}>
    <h3>¿Qué respuestas puede elegir?</h3>
    <p>{q.kind==='select_multiple'||q.kind==='select_multiple_from_file' ? 'La persona podrá marcar varias respuestas.' : q.kind==='rank' ? 'La persona ordenará estas opciones.' : 'La persona podrá elegir una respuesta.'}</p>
    <div ref={list}>{q.choices.map((value,n)=><div className="choice-row" key={n}>
      <span aria-hidden="true">{n+1}</span><label><span className="choice-label">Opción {n+1} de la pregunta {index+1}</span><input maxLength={200} placeholder={`Escriba la opción ${n+1}`} value={value} onChange={e=>onChange({choices:q.choices.map((item,i)=>i===n?e.target.value:item)})}/></label>
      <button type="button" aria-label={`Quitar opción ${n+1} de la pregunta ${index+1}`} onClick={()=>{reshape(q.choices.map((_,i)=>i).filter(i=>i!==n));focusOption(Math.max(0,n-1))}}>Quitar</button>
    </div>)}</div>
    <button ref={addButton} type="button" className="secondary" disabled={q.choices.length>=100} onClick={()=>{reshape([...q.choices.map((_,i)=>i),null]);focusOption(q.choices.length)}}>+ Añadir opción</button>
    {!q.choices.length && <small>Por ejemplo: Bueno, Regular y Malo. Agregue cada respuesta con el botón anterior.</small>}
    <small>Al cambiar las opciones, revise las condiciones que dependan de esta pregunta.</small>
    {advanced && <Field label={`Opciones de la pregunta ${index+1}`} hint="Edición en bloque: una opción por línea."><textarea value={q.choices.join('\n')} onChange={e=>onChange({choices:e.target.value.split('\n')})}/></Field>}
  </section>
}

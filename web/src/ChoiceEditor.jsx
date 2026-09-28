import {useRef} from 'react'

export default function ChoiceEditor({q,index,advanced,Field,onChange}) {
  const list = useRef(null), addButton = useRef(null)
  const focusOption = n => requestAnimationFrame(()=>(list.current?.querySelectorAll('input')[n] || addButton.current)?.focus())
  const reshape = indices => onChange({
    choice_codes: q.choice_codes?.length ? indices.map(i=>i===null?`opcion_${crypto.randomUUID().replaceAll('-','').slice(0,8)}`:q.choice_codes[i]) : [],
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
    <details className="wizard-advanced"><summary>Códigos de respuesta y listas reutilizables</summary><p>Los códigos son los valores que se guardan en ArcGIS. Manténgalos estables si ya existen respuestas o fórmulas.</p>
    <label className="wizard-check"><input type="checkbox" checked={!!q.choice_codes?.length} onChange={e=>onChange({choice_codes:e.target.checked?q.choices.map((_,n)=>`o${n+1}`):[]})}/>Definir mis propios códigos</label>
    {!!q.choice_codes?.length&&q.choices.map((label,n)=><Field key={n} label={`Código de ${label||`opción ${n+1}`} (${index+1})`}><input maxLength={64} value={q.choice_codes[n]||''} onChange={e=>onChange({choice_codes:q.choice_codes.map((c,i)=>i===n?e.target.value:c)})}/></Field>)}
    {!q.kind.endsWith('_from_file')&&!q.filter_by&&<Field label={`Lista compartida ${index+1}`} hint="Opcional. Use el mismo nombre en preguntas con idénticas opciones y códigos; por ejemplo estado_conservacion. Si difieren, se le pedirá corregirlas antes de exportar."><input maxLength={40} value={q.choice_list||''} onChange={e=>onChange({choice_list:e.target.value})}/></Field>}
    </details>
    {advanced && !q.choice_codes?.length && <Field label={`Opciones de la pregunta ${index+1}`} hint="Edición en bloque: una opción por línea."><textarea value={q.choices.join('\n')} onChange={e=>onChange({choices:e.target.value.split('\n')})}/></Field>}
  </section>
}

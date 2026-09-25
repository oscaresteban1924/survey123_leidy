import { useId, useState } from 'react'
import { answerIssues, visibleQuestionIds } from './designValidation'

export default function SurveyPreview({ draft, answers, onAnswer, checked, onCheck, onReset }) {
  const prefix=useId(), [device,setDevice]=useState('phone')
  const visible=visibleQuestionIds(draft.questions,answers)
  const issues=answerIssues(draft.questions,answers)
  return <aside id="survey-live-preview" className={`designer-preview preview-${device}`} aria-label="Vista previa orientativa">
    <header className="live-preview-heading"><div><span className="eyebrow">VISTA PREVIA EN VIVO</span><h2 tabIndex={-1}>Pruebe su formulario</h2></div><span className="live-indicator">Actualizada</span></header>
    <div className="preview-device" aria-label="Ancho de la vista previa"><button aria-pressed={device==='phone'} onClick={()=>setDevice('phone')}>Teléfono</button><button aria-pressed={device==='wide'} onClick={()=>setDevice('wide')}>Pantalla amplia</button></div>
    <p className="preview-instructions">Responda las preguntas para probar sus condiciones. Los cambios del editor aparecen aquí.</p>
    <div className="survey-preview-sheet"><div className="preview-form-heading"><span>ENCUESTA · BORRADOR</span><h3>{draft.title || 'Su nueva encuesta'}</h3><p>{draft.purpose || 'El objetivo aparecerá aquí cuando lo escriba.'}</p><small>* Respuesta obligatoria</small></div>
    <details className="preview-territory"><summary>Ubicación y datos de captura incluidos</summary><p>GPS · comuna · barrio · fecha y horas · dispositivo · X/Y · identificador{draft.manzana ? ' · manzana catastral' : ''}.</p><p>Precisión configurada: {draft.accuracy ? `${draft.accuracy} metros` : 'por definir'}. Estos campos se incorporan al XLSForm. Se comprueban en Survey123.</p></details>
    {!draft.questions.length && <div className="preview-empty"><span aria-hidden="true">＋</span><h4>Su formulario empieza aquí</h4><p>En el paso «Preguntas del formulario», agregue una pregunta o elija una plantilla. Podrá responderla en esta vista.</p></div>}
    {draft.questions.filter(q=>visible.has(q.id)).map((q,index,visibleQuestions)=>{
      const id=`${prefix}-${q.id}`, error=checked && issues.find(issue=>issue.id===q.id), label=`${q.label || 'Pregunta sin título'}${q.required ? ' *' : ''}`
      const described=[q.hint ? id+'-hint' : '',error ? id+'-error' : ''].filter(Boolean).join(' ') || undefined
      const props={id,'aria-label':label,'aria-describedby':described,'aria-invalid':!!error,'aria-required':q.required}
      const module=(draft.modules || []).find(m=>m.id===q.module)
      return <div key={q.id}>{module && visibleQuestions[index-1]?.module!==q.module && <header className="preview-module-heading"><h4>{module.label || 'Módulo sin título'}</h4>{module.hint && <p>{module.hint}</p>}</header>}<div className={`preview-question ${error ? 'has-error' : ''}`}>
        {q.kind==='note' ? <div className="preview-note">{q.label || 'Nota informativa'}</div> : q.kind==='select_multiple' ? <fieldset aria-describedby={described} aria-invalid={!!error}><legend>{label}</legend>{q.choices.map((choice,n)=><label className="preview-option" key={n}><input type="checkbox" checked={(answers[q.id] || []).includes(String(n+1))} onChange={e=>onAnswer(q.id,e.target.checked ? [...(answers[q.id] || []),String(n+1)] : (answers[q.id] || []).filter(value=>value!==String(n+1)))}/>{choice}</label>)}</fieldset> : <><label htmlFor={id}>{label}</label>{q.kind==='select_one' ? <select {...props} value={answers[q.id] || ''} onChange={e=>onAnswer(q.id,e.target.value)}><option value="">Seleccione una opción</option>{q.choices.map((c,n)=><option value={String(n+1)} key={n}>{c}</option>)}</select> : q.kind==='image' ? <div id={id} className="preview-photo"><span aria-hidden="true">▧</span><strong>Fotografía</strong><small>La captura y el archivo se prueban en Survey123.</small></div> : q.kind==='text' && q.appearance==='multiline' ? <textarea {...props} rows={3} placeholder="Escriba su respuesta" value={answers[q.id] ?? ''} onChange={e=>onAnswer(q.id,e.target.value)}/> : <input {...props} type={['text','date','time'].includes(q.kind) ? q.kind : 'number'} min={q.minimum ?? undefined} max={q.maximum ?? undefined} step={q.kind==='decimal' ? 'any' : 1} value={answers[q.id] ?? ''} onChange={e=>onAnswer(q.id,e.target.value)}/>}</>}
        {q.hint && <small id={id+'-hint'}>{q.hint}</small>}{error && <p id={id+'-error'} className="preview-field-error">{error.message}</p>}
      </div></div>
    })}
    {!!draft.questions.length && <div className="preview-test-actions"><button className="primary" onClick={onCheck}>Comprobar respuestas de ejemplo</button><button className="text-action" onClick={onReset}>Limpiar respuestas de ejemplo</button></div>}
    {checked && <div role="status" className="preview-checks"><strong>{issues.length ? `${issues.length} respuestas requieren corrección` : 'Las respuestas visibles superan los controles de ejemplo'}</strong><ul>{issues.map(issue=><li key={issue.id}><strong>{issue.label}:</strong> {issue.message}</li>)}</ul><p>No comprueba fotografías, GPS ni el envío real.</p></div>}
    </div><p className="preview-count">{visible.size} de {draft.questions.length} preguntas propias visibles{draft.questions.length-visible.size>0 ? ` · ${draft.questions.length-visible.size} pendientes de una condición` : ''}.</p><p className="preview-limit">Las respuestas de ejemplo no se envían ni se guardan. Al modificar el diseño se reinician. Esta vista aproxima el formulario; el diseño final y las funciones de captura se comprueban en Survey123.</p>
  </aside>
}

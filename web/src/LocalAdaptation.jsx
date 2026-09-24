import useAdaptationProgress from './useAdaptationProgress'
import GuidedRules from './GuidedRules'
import VersionWorkspace from './VersionWorkspace'
import { useState, useEffect, useRef } from 'react'

export default function LocalAdaptation({ entry, session, request, open, onToggle }) {
  const [source, setSource] = useState(null), [edits, setEdits] = useState({}), [review, setReview] = useState(false)
  const [result, setResult] = useState(null), [error, setError] = useState(''), [pending, setPending] = useState(false), [search, setSearch] = useState('')
  const [rules,setRules] = useState([]), [preparedBy,setPreparedBy] = useState('')
  const [objective,setObjective] = useState('texts')
  const base = `/api/sessions/${session?.id}/adaptations`
  const perform = async action => { setPending(true); setError(''); try { await action() } catch (e) { setError(e.message) } finally { setPending(false) } }
  const [savedProjects,setSavedProjects] = useState([]), [recoveryWarnings,setRecoveryWarnings] = useState([])
  const progress = useAdaptationProgress(base,source,{edits,rules,prepared_by:preparedBy,objective,step:review?'review':'edit',result_id:result?.id || ''},request)
  const refreshSaved = async () => { const data=await request(base);setSavedProjects(data.items);setRecoveryWarnings(data.warnings) }
  useEffect(() => { if(session && open) refreshSaved().catch(e => setError(e.message)) },[session?.id,open])
  const restore = async id => {
    const data=await request(`${base}/${id}/progress`)
    progress.install(data);setObjective(data.draft.objective || 'texts');setSource(data.source);setEdits(data.draft.edits);setRules(data.draft.rules);setPreparedBy(data.draft.prepared_by);setReview(data.draft.step==='review');setResult(data.result);setRecoveryWarnings(data.warnings);setSearch('')
    await refreshSaved()
  }
  const handled = useRef(null)
  useEffect(() => { if ((!entry?.key && !entry?.adaptationId) || !session || handled.current === entry.token) return; handled.current = entry.token; perform(async () => { await progress.flush(); if(entry.adaptationId) {await restore(entry.adaptationId);return} const inspected = await request(`/api/sessions/${session.id}/version-work/${entry.key}/copy`,{method:'POST'}); await restore(inspected.id) }) },[entry,session?.id])
  const upload = event => {
    const file = event.target.files?.[0]; event.target.value = ''; if (!file) return
    perform(async () => { await progress.flush(); const data = new FormData(); data.append('file', file); const inspected = await request(base, { method: 'POST', body: data }); await restore(inspected.id) })
  }
  const key = c => `${c.sheet}:${c.cell}`
  const changes = source?.cells.filter(c => key(c) in edits && edits[key(c)] !== c.value).map(c => ({ sheet: c.sheet, cell: c.cell, value: edits[key(c)], before: c.value })) || []
  return <details className="wizard-card local-adaptation" open={open} onToggle={event => onToggle(event.currentTarget.open)}><summary>Adaptar un archivo XLSForm de este equipo, sin conectar ArcGIS</summary>
    <p>Puede ajustar textos y ayudas conservando grupos, repeticiones, cálculos y listas. También puede configurar reglas de bloques existentes. Las expresiones avanzadas que no modifique se conservan y necesitan prueba real.</p>
    <label className="wizard-field">Seleccione el XLSForm original o proyecto ZIP<input type="file" accept=".xlsx,.zip" disabled={pending} onChange={upload}/></label>
    <details><summary>Continuar una adaptación guardada ({savedProjects.length})</summary><button className="secondary" disabled={pending} onClick={() => perform(refreshSaved)}>Actualizar adaptaciones</button>{savedProjects.map(item => <p key={item.id}>{item.title} · {item.saved_at ? new Date(item.saved_at).toLocaleString('es-CO') : 'Original importado'} <button className="secondary" disabled={pending || progress.saving} onClick={() => perform(async () => {await progress.flush();await restore(item.id)})}>Continuar adaptación {item.id.slice(-8)}</button></p>)}</details>
    {recoveryWarnings.map((message,i) => <p role="status" key={i}>{message}</p>)}
    {source && <><p role="status">{progress.saving ? 'Guardando avance…' : progress.dirty ? 'Cambios pendientes de guardar.' : progress.savedAt ? `Avance guardado: ${new Date(progress.savedAt).toLocaleString('es-CO')}` : 'Formulario original recuperable. Sus cambios se guardarán automáticamente.'}</p>
      <button className="secondary" disabled={pending || progress.saving} onClick={() => perform(progress.flush)}>Guardar avance ahora</button>
      {progress.error && <p role="alert">No se pudo guardar: {progress.error} Mantenga esta ventana abierta y conserve sus cambios antes de recargar.</p>}
      {progress.error && <button className="secondary" onClick={() => {const url=URL.createObjectURL(new Blob([JSON.stringify({source_id:source.id,edits,rules,prepared_by:preparedBy},null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='avance_pendiente.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}}>Descargar cambios pendientes</button>}
<h2>{review ? 'Revise los cambios antes de crear la copia' : 'Componentes encontrados y textos que puede adaptar'}</h2>
      <ul><li>{source.features.groups} grupos</li><li>{source.features.repeats} repeticiones</li><li>{source.features.calculations} cálculos</li><li>{source.features.external_lists} listas externas declaradas</li></ul>
      <p>Se conservan los nombres y archivos internos. El ZIP de salida incluye las carpetas de apoyo recibidas. Los scripts se conservan sin ejecutarlos.</p>
      <label className="wizard-field">Persona que prepara esta versión<input maxLength={120} value={preparedBy} onChange={e => {setPreparedBy(e.target.value); setResult(null)}}/></label>
      {source.dependencies && <details open={!!source.dependencies.missing.length}><summary>Archivos de apoyo y dependencias</summary><p>{source.dependencies.files.length} archivos de apoyo conservados.</p>{source.dependencies.missing.map(name => <p role="status" key={name}>Falta: {name}. Inclúyalo en el ZIP y vuelva a importar antes de solicitar aceptación.</p>)}{source.dependencies.unresolved.map(message => <p key={message}>{message}</p>)}</details>}
      {!review && <fieldset className="adapt-objectives" disabled={pending}><legend>¿Qué necesita cambiar?</legend><p>Elija una tarea. Puede cambiar de tarea sin perder sus modificaciones.</p>{[['texts','Preguntas y ayudas','Ajustar la redacción para que las preguntas sean claras.'],['choices','Opciones de respuesta','Cambiar el texto visible de las opciones conservando sus códigos.'],['rules','Condiciones y obligatoriedad','Definir cuándo aparece una pregunta o cuándo debe responderse.'],['project','Información del proyecto','Revisar el responsable y los archivos de apoyo.']].map(([value,label,hint]) => <label className="objective-choice" key={value}><input type="radio" name={`objective-${source.id}`} value={value} checked={objective===value} onChange={()=>setObjective(value)}/><span><strong>{label}</strong><small>{hint}</small></span></label>)}</fieldset>}
      {!review ? <><div hidden={!['texts','choices'].includes(objective)}><label className="wizard-field">Buscar una pregunta o ayuda<input value={search} onChange={e => setSearch(e.target.value)}/></label>
        {source.cells.filter(c => (objective === 'choices' ? c.sheet === 'choices' : c.sheet !== 'choices') && `${c.name} ${c.value}`.toLocaleLowerCase().includes(search.toLocaleLowerCase())).map(c => <div className="wizard-field" key={key(c)}><label htmlFor={`adapt-${key(c)}`}>{c.sheet === 'choices' ? 'Opción de respuesta' : c.field.startsWith('hint') ? 'Ayuda de la pregunta' : 'Texto de la pregunta'}: {c.value}</label><textarea id={`adapt-${key(c)}`} disabled={pending} maxLength={2000} value={edits[key(c)] ?? c.value} onChange={e => { setEdits({ ...edits, [key(c)]: e.target.value }); setResult(null) }}/></div>)}
        </div><div hidden={objective !== 'rules'}><p>Ejemplo: mostrar una pregunta de seguimiento únicamente si la respuesta anterior fue «Sí».</p><GuidedRules source={source} rules={rules} setRules={next => {setRules(next);setResult(null)}} disabled={pending}/></div>
        <button className="primary" disabled={pending} onClick={() => setReview(true)}>{changes.length + rules.length ? `Revisar ${changes.length + rules.length} cambios` : 'Revisar copia del proyecto'}</button></> : <><ul>{changes.map(c => <li key={key(c)}><strong>{c.sheet} · {c.cell}</strong><p>Antes: {c.before}</p><p>Después: {c.value || '(vacío)'}</p></li>)}</ul>
        <ul>{rules.map(rule => <li key={rule.name}>Regla de {rule.name}: {{keep:'conservar condición',always:'mostrar siempre',answered:'si tiene respuesta',equals:'si es igual',greater:'si es mayor',less:'si es menor'}[rule.mode]} {rule.parent} {rule.value}{rule.required !== null ? ` · Obligatoria: ${rule.required ? 'sí' : 'no'}` : ''}{rule.repeat_count !== null ? ` · Repeticiones: ${rule.repeat_count}` : ''}</li>)}</ul>
        {!preparedBy.trim() && <p role="status">Indique la persona responsable de preparar esta versión.</p>}
        <button className="secondary" disabled={pending} onClick={() => setReview(false)}>Volver a editar</button>
        <button className="primary" disabled={pending || !!result || !preparedBy.trim()} onClick={() => perform(async () => setResult(await request(`${base}/${source.id}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ rules, prepared_by: preparedBy, changes: changes.map(({ before, ...change }) => change) }) })))}>Crear copia con estos cambios</button></>}
      {result && <div role="status"><a className="primary wizard-download" href={`${import.meta.env.VITE_API_BASE || ''}${base}/${source.id}/${result.id}/download`}>Descargar copia y registro de cambios</a><h3>Antes de utilizarla</h3><ol>{result.pending.map(item => <li key={item}>{item}</li>)}</ol></div>}
      {result && <VersionWorkspace key={result.id} session={session} request={request} versionKey={`adapt_${source.id}_${result.id}`}/>}
    </>}{error && <p role="alert">{error}</p>}{pending && <p role="status">Comprobando el formulario…</p>}
  </details>
}

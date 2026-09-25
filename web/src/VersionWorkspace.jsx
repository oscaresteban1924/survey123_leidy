import {VersionComparison, ResponseCorrections, RepeatReview} from './ProjectTools'
import WorkspaceGuidance from './WorkspaceGuidance'
import { useEffect, useState, useRef } from 'react'

export default function VersionWorkspace({ session, request, versionKey, goDesigner, goSurvey, onWorkspaceOpen, onBack, compactEmpty = false }) {
  const [items, setItems] = useState([]), [key, setKey] = useState(versionKey || ''), [detail, setDetail] = useState(null)
  const [error, setError] = useState(''), [warnings, setWarnings] = useState([]), [pending, setPending] = useState(false)
  const [decision, setDecision] = useState({ reviewer:'', role:'', decision:'pending', note:'', evidence_reference:'', manual_checks_confirmed:false })
  const [panel,setPanel]=useState('overview'),[target,setTarget]=useState(null)
  const panelRef=useRef(null)
  const base = `/api/sessions/${session?.id}`
  const reload = async () => {
    if (key) setDetail(await request(`${base}/version-work/${key}`))
    if (!versionKey) { const data = await request(`${base}/projects`); setItems(data.items); setWarnings(data.warnings) }
  }
  useEffect(() => { let alive = true; setDetail(null); setError(''); if (session && key) request(`${base}/version-work/${key}`).then(data => { if(alive) setDetail(data) }).catch(e => { if(alive) setError(e.message) }); return () => { alive = false } }, [key, base])
  useEffect(() => { if (session && !versionKey) request(`${base}/projects`).then(data => { setItems(data.items); setWarnings(data.warnings) }).catch(e => setError(e.message)) }, [base, versionKey])
  useEffect(() => { if(versionKey) setKey(versionKey) }, [versionKey])
  useEffect(()=>{onWorkspaceOpen?.(!!detail)},[!!detail,onWorkspaceOpen])
  const perform = async action => { setPending(true); setError(''); try { await action(); await reload() } catch(e) { setError(e.message) } finally { setPending(false) } }
  const report = detail?.events.find(event => event.kind === 'responses')
  const select = next => { setKey(next);setPanel('overview');setTarget(null); setDecision({reviewer:'', role:'', decision:'pending', note:'', evidence_reference:'', manual_checks_confirmed:false}) }
  const nextPanel = detail?.warnings.length || detail?.dependencies.missing.length ? 'overview' : !report || report.result.errors || (detail?.repeats.length && (!detail.relations_current || detail.relations_current.result.errors)) ? 'responses' : detail?.guidance_blocked ? 'guidance' : 'review'
  const groups = [...new Set(items.map(item=>item.group))].map(group=>items.filter(item=>item.group===group))
  const navigate = value => {setPanel(value);requestAnimationFrame(()=>{panelRef.current?.focus();panelRef.current?.scrollIntoView({block:'start'})})}
  if (compactEmpty && !items.length && !detail && !error && !warnings.length) return <section className="compact-followup" aria-label="Seguimiento de encuestas"><div><h2>Seguimiento de versiones</h2><p>Cuando prepare una copia, aquí encontrará sus pruebas, respuestas y revisión institucional.</p></div><button className="text-action" disabled={pending} onClick={() => perform(async () => {})}>Actualizar seguimiento</button></section>
  return <section className="wizard-card version-workspace" aria-label="Seguimiento de encuestas">
    <h2>{versionKey ? 'Ficha de esta versión' : 'Encuestas: versiones, pruebas y revisión'}</h2>
    {!versionKey && !detail && <><p>Seleccione una versión para revisar sus respuestas, decisiones y pendientes. Cada cambio genera una versión que necesita su propia revisión.</p><div className="button-row">{goDesigner && <button className="secondary" onClick={goDesigner}>Continuar el borrador</button>}{goSurvey && <button className="secondary" onClick={() => goSurvey()}>Adaptar otro formulario</button>}<button className="secondary" disabled={pending} onClick={() => perform(async () => {})}>Actualizar seguimiento</button></div>
      {!items.length && <p>Aún no hay versiones generadas. Cree o adapte una encuesta para iniciar su seguimiento.</p>}
      <ul>{groups.map(versions => {const item=versions[0];return <li key={item.group}><strong>{item.title}</strong><p>{item.created_at} · {item.key.slice(-8)}</p><p>Siguiente acción: {item.next_action}</p><button className="secondary" disabled={pending} onClick={() => select(item.key)}>Abrir ficha {item.key.slice(-8)}</button>{versions.length>1 && <details><summary>Versiones anteriores ({versions.length-1})</summary>{versions.slice(1).map(previous=><p key={previous.key}>{new Date(previous.created_at).toLocaleString('es-CO')} · {previous.next_action} <button className="secondary" onClick={()=>select(previous.key)}>Abrir ficha {previous.key.slice(-8)}</button></p>)}</details>}</li>})}</ul></>}
    {warnings.map((warning, i) => <p role="status" key={i}>{warning}</p>)}
    {detail && <>{!versionKey && <button className="secondary" onClick={()=>{setKey('');setDetail(null);onBack?.()}}>Volver a mis encuestas</button>}<h3>{detail.title}</h3>{detail.parent_version && <p>Derivada de la versión {detail.parent_version.slice(-8)}. Sus comprobaciones y decisiones no se transfieren.</p>}<p>Preparó: {detail.prepared_by || 'Sin identificar; genere otra versión indicando al responsable.'}</p><p className="inline-guidance"><strong>Siguiente acción:</strong> {detail.next_action}</p>
      <p>Última actividad: {new Date(detail.events[0]?.created_at || detail.created_at).toLocaleString('es-CO')}</p>
      <button className="primary" disabled={pending} onClick={()=>navigate(nextPanel)}>Continuar con el siguiente paso</button>
      <nav className="workspace-tabs" aria-label="Pasos de esta encuesta">{[['overview','Resumen'],['responses','Respuestas y errores'],['guidance','Pruebas y requisitos'],['review','Revisión institucional'],['history','Historial']].map(([value,label])=><button key={value} className={panel===value?'primary':'secondary'} aria-current={panel===value?'step':undefined} onClick={()=>navigate(value)}>{label}</button>)}</nav>
      <div ref={panelRef} tabIndex={-1} className="workspace-panel">
      <div hidden={panel!=='overview'}>
      {goSurvey && <button className="secondary" disabled={pending} onClick={() => goSurvey(key)}>Editar una copia de esta versión</button>}
      <p>Esta ficha corresponde únicamente a la versión {detail.key.slice(-8)}. Una nueva carga de respuestas requiere revisar de nuevo la decisión.</p>
      {detail.warnings.map((warning, i) => <p role="alert" key={i}>{warning}</p>)}
      {!!detail.dependencies.missing.length && <div role="alert"><strong>Archivos faltantes</strong><ul>{detail.dependencies.missing.map(name => <li key={name}>{name}</li>)}</ul></div>}
      <details><summary>Archivos y cambios de esta versión</summary><ul>{detail.dependencies.files.map(file => <li key={file.name}>{file.name}</li>)}</ul><ul>{detail.changes.map((change, i) => <li key={i}>{change.sheet} · {change.cell}: {change.before || '(vacío)'} → {change.value || '(vacío)'}</li>)}</ul></details>
      <VersionComparison endpoint={`${base}/version-work/${key}`} request={request}/>
      </div><div hidden={panel!=='responses'}>
      <h3>1. Comprobar respuestas de prueba</h3><p>Exporte las respuestas con nombres de campo originales. Las tablas de repeticiones se revisan por separado. El archivo original se conserva.</p>
      <label className="wizard-field">Respuestas de esta versión (CSV o XLSX)<input type="file" accept=".csv,.xlsx" disabled={pending} onChange={event => { const file=event.target.files?.[0]; event.target.value=''; if(file) perform(async () => { const data=new FormData(); data.append('file',file); await request(`${base}/version-work/${key}/responses`,{method:'POST',body:data}) }) }}/></label>
      {report && <div role="status"><h4>{report.result.errors ? 'Hay respuestas que corregir' : 'Comprobación automática terminada'}</h4><p>{report.result.rows} respuestas · {report.result.errors} errores</p><p>{report.result.scope}</p>
        <ol>{report.result.findings.map((finding,i) => <li key={i}>Fila {finding.row} · {finding.field}: {finding.message} {finding.row>=2 && <button className="secondary" onClick={()=>setTarget({...finding,token:Date.now()})}>Corregir fila {finding.row}, {finding.field}</button>}</li>)}</ol>{report.result.truncated && <p>Se muestran los primeros 500 errores. Corrija y vuelva a comprobar.</p>}
        {!!report.result.pending.length && <><h4>Revisión manual necesaria</h4><ul>{report.result.pending.map(item => <li key={item}>{item}</li>)}</ul></>}
        <a href={`${import.meta.env.VITE_API_BASE || ''}${base}/version-work/${key}/records/${report.id}`}>Descargar informe de comprobación</a><p>Puede corregir en esta ficha o cargar otro archivo. Cada comprobación permanece en el historial.</p></div>}
      {report && <ResponseCorrections key={`corrections:${key}:${report.id}`} endpoint={`${base}/version-work/${key}`} report={report} request={request} target={target} onSaved={async()=>{setTarget(null);await reload()}}/>}
      <RepeatReview key={`relations:${key}:${report?.id || ''}`} endpoint={`${base}/version-work/${key}`} repeats={detail.repeats || []} report={report} current={detail.relations_current} request={request} onSaved={reload}/>
      {target && <button className="secondary" onClick={()=>setTarget(null)}>Volver a explorar todas las respuestas</button>}
      </div><div hidden={panel!=='guidance'}><WorkspaceGuidance key={key} endpoint={`${base}/version-work/${key}`} request={request} onSaved={reload}/></div>
      <div hidden={panel!=='review'}>
      <h3>2. Registrar la revisión institucional</h3><p>{detail.review_notice}</p>
      <form onSubmit={event => { event.preventDefault(); perform(async () => { await request(`${base}/version-work/${key}/review`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...decision,report_id:report?.id || '',relation_id:detail.relations_current?.id || '',guidance_id:detail.guidance_id || ''})}) }) }}>
        <fieldset disabled={pending} className="designer-fields">
          <label className="wizard-field">Nombre de quien revisa<input required minLength={2} maxLength={120} value={decision.reviewer} onChange={e => setDecision({...decision,reviewer:e.target.value})}/></label>
          <label className="wizard-field">Cargo o función institucional<input required minLength={2} maxLength={120} value={decision.role} onChange={e => setDecision({...decision,role:e.target.value})}/></label>
          <label className="wizard-field">Decisión<select aria-label="Decisión de revisión" value={decision.decision} onChange={e => setDecision({...decision,decision:e.target.value})}><option value="pending">Dejar pendiente</option><option value="changes">Solicitar correcciones</option><option value="accept">Registrar aceptación de esta versión</option></select></label>
          <label className="wizard-field">Decisión, alcance y justificación<textarea required minLength={15} maxLength={4000} value={decision.note} onChange={e => setDecision({...decision,note:e.target.value})}/></label>
          <label className="wizard-field">Referencia al acta o evidencia institucional<input required minLength={5} maxLength={1000} value={decision.evidence_reference} onChange={e => setDecision({...decision,evidence_reference:e.target.value})}/></label>
          <label className="wizard-check"><input type="checkbox" checked={decision.manual_checks_confirmed} onChange={e => setDecision({...decision,manual_checks_confirmed:e.target.checked})}/>Confirmo que revisé las pruebas de campo y los puntos no verificables automáticamente, según la evidencia indicada.</label>
          <button className="primary" type="submit">Registrar decisión para esta versión</button>
        </fieldset>
      </form>
      {!!detail.field_evidence?.length && <details><summary>Evidencias de campo registradas para esta versión ({detail.field_evidence.length})</summary><ul>{detail.field_evidence.map(record => <li key={record.id}>{record.case_id || 'Registro general'} · {record.reviewer} · {record.device}<p>{record.observations}</p><a href={`${import.meta.env.VITE_API_BASE || ''}${base}/designer/${detail.key.slice(6)}/evidence/${record.id}`}>Descargar evidencia: {record.filename}</a></li>)}</ul></details>}
      </div><div hidden={panel!=='history'}>
      <h3>Historial de comprobaciones y decisiones</h3><ul>{detail.events.map(event => <li key={event.id}><strong>{event.kind === 'responses' ? `Comprobación: ${event.result.errors} errores` : event.kind === 'relations' ? `Repeticiones: ${event.result.errors} errores` : event.kind === 'test' ? `Prueba registrada: ${event.case_id}` : event.kind === 'requirement' ? `Requisito: ${event.title}` : `Decisión: ${{accept:'Aceptación declarada',changes:'Correcciones solicitadas',pending:'Pendiente'}[event.decision]}`}</strong><p>{event.created_at}</p>{event.corrections && <details><summary>{event.corrections.length} correcciones · {event.actor}</summary><p>{event.reason}</p><ul>{event.corrections.map((c,i)=><li key={i}>Fila {c.row} · {c.field}: {c.before || '(vacío)'} → {c.value || '(vacío)'}</li>)}</ul></details>}{event.kind === 'review' && <p>{event.reviewer} · {event.role}: {event.note} · Evidencia: {event.evidence_reference}</p>}<a href={`${import.meta.env.VITE_API_BASE || ''}${base}/version-work/${key}/records/${event.id}`}>Descargar registro</a></li>)}</ul>
      </div></div>
    </>}{error && <p role="alert">{error}</p>}{pending && <p role="status">Comprobando y guardando el registro…</p>}
  </section>
}

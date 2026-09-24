import { useEffect, useState, useRef } from 'react'

export function BackupWorkspace({session,request}) {
  const [error,setError]=useState(''), [busy,setBusy]=useState(false), [restored,setRestored]=useState(null)
  return <section className="wizard-card"><h2>Respaldo y recuperación</h2><p>Conserve las encuestas de esta sesión: originales, archivos de apoyo, borradores, versiones, respuestas, historial y evidencias. Espere el aviso de avance guardado antes de descargar. El respaldo no incluye la conexión a ArcGIS ni los lotes de unificación.</p>
    <a className="secondary wizard-download" href={`${import.meta.env.VITE_API_BASE || ''}/api/sessions/${session?.id}/survey-backup`}>Descargar respaldo de encuestas</a>
    <label className="wizard-field">Restaurar un respaldo de encuestas<input type="file" accept=".zip" disabled={busy || !session} onChange={async e => {const file=e.target.files?.[0];e.target.value='';if(!file)return;setBusy(true);setError('');setRestored(null);try{const body=new FormData();body.append('file',file);setRestored(await request('/api/survey-backups/restore',{method:'POST',body}))}catch(e){setError(e.message)}finally{setBusy(false)}}}/></label>
    <p>Se comprobará cada archivo y se creará una sesión nueva. Su trabajo actual permanece disponible.</p>
    {busy && <p role="status">Verificando el respaldo…</p>}{error && <p role="alert">{error}</p>}
    {restored && <div role="status"><p>{restored.message} {restored.files} archivos recuperados.</p><p>Guarde los cambios pendientes antes de abrir la sesión recuperada.</p><button className="primary" onClick={() => {localStorage.setItem('survey-ginf-session-id',restored.id);location.reload()}}>Abrir sesión recuperada</button></div>}
  </section>
}

export function VersionComparison({endpoint,request}) {
  const [data,setData]=useState(null),[error,setError]=useState('')
  useEffect(()=>{let alive=true;setData(null);setError('');request(endpoint+'/compare').then(d=>{if(alive)setData(d)}).catch(e=>{if(alive)setError(e.message)});return()=>{alive=false}},[endpoint])
  return <details><summary>Qué cambió y qué pruebas debe repetir</summary>{error && <p role="alert">{error}</p>}{data && <><p>Comparación con: {data.compared_to}.</p>{!data.changes.length && <p>No se detectaron diferencias en los componentes comparados.</p>}<ul>{data.changes.map((c,i)=><li key={i}><strong>{c.subject} · {c.field}</strong><p>Antes: {String(c.before) || '(vacío)'}</p><p>Ahora: {String(c.after) || '(vacío)'}</p></li>)}</ul><h4>Pruebas recomendadas para esta versión</h4><ol>{data.recommended_tests.map(t=><li key={t}>{t}</li>)}</ol></>}</details>
}

export function ResponseCorrections({endpoint,report,request,onSaved,target}) {
  const [table,setTable]=useState(null),[offset,setOffset]=useState(0),[edits,setEdits]=useState({}),[actor,setActor]=useState(''),[reason,setReason]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[opened,setOpened]=useState(false)
  const container=useRef(null)
  useEffect(()=>{if(target){setOpened(true);setOffset(0)}},[target])
  useEffect(()=>{if(!opened)return;let alive=true;setTable(null);setError('');request(`${endpoint}/responses/${report.id}/table?offset=${offset}${target ? `&row=${target.row}` : ''}`).then(d=>{if(alive){setTable(d)}}).catch(e=>{if(alive)setError(e.message)});return()=>{alive=false}},[endpoint,report.id,offset,opened,target])
  useEffect(()=>{if(!table || !target)return;const input=Array.from(container.current?.querySelectorAll('input') || []).find(node=>node.getAttribute('aria-label')===`Fila ${target.row}, ${target.field}`);if(input){input.focus();input.scrollIntoView({block:'center',inline:'nearest'})}else{setError('Este hallazgo requiere revisar las columnas del archivo original y volver a cargarlo.')}},[table,target])
  const changes=Object.values(edits).filter(c=>c.before!==c.value)
  const changeCell=(row,field,before,value)=>setEdits(previous=>({...previous,[JSON.stringify([row,field])]:{row,field,before,value}}))
  return <details ref={container} open={opened} onToggle={e=>{if(e.target===e.currentTarget)setOpened(e.currentTarget.open)}}><summary>Corregir respuestas y guardar una copia</summary><p>{target && `Hallazgo seleccionado: ${target.message} `}Edite los valores, identifique al responsable y explique el motivo. Se conserva el archivo original y se comprueba una copia nueva contra esta versión del formulario.</p>
    {table && <><p>{table.headers.length} columnas · {table.total} respuestas. Desplace la tabla horizontalmente para consultar otras columnas.</p><div style={{overflowX:'auto',maxWidth:'100%'}}><table><thead><tr><th>Fila</th>{table.headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{table.rows.map(r=><tr key={r.row}><th>{r.row}</th>{table.headers.map(h=><td key={h}><input aria-label={`Fila ${r.row}, ${h}`} disabled={busy} maxLength={32767} value={edits[JSON.stringify([r.row,h])]?.value ?? r.values[h]} onChange={e=>changeCell(r.row,h,r.values[h],e.target.value)}/>{report.result.findings.filter(f=>f.row===r.row && f.field===h).map((f,i)=><small role="status" key={i}>{f.message}</small>)}</td>)}</tr>)}</tbody></table></div><p>Respuestas {table.offset+1} a {Math.min(table.offset+25,table.total)} de {table.total}</p><button className="secondary" disabled={busy || !!target || table.offset===0} onClick={()=>setOffset(offset-25)}>Página anterior</button><button className="secondary" disabled={busy || !!target || table.offset+25>=table.total} onClick={()=>setOffset(offset+25)}>Página siguiente</button></>}
    <label className="wizard-field">Persona que corrige<input maxLength={120} value={actor} onChange={e=>setActor(e.target.value)}/></label><label className="wizard-field">Motivo de las correcciones<textarea maxLength={2000} value={reason} onChange={e=>setReason(e.target.value)}/></label>
    <p>{changes.length} celdas modificadas.</p>{!!changes.length && <details><summary>Revisar valores anteriores y nuevos</summary><ul>{changes.map(c=><li key={JSON.stringify([c.row,c.field])}>Fila {c.row} · {c.field}: {c.before || '(vacío)'} → {c.value || '(vacío)'}</li>)}</ul></details>}
    <button className="primary" disabled={busy || !changes.length || actor.trim().length<2 || reason.trim().length<10} onClick={async()=>{setBusy(true);setError('');try{await request(`${endpoint}/responses/${report.id}/correct`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({actor,reason,changes})});await onSaved()}catch(e){setError(e.message)}finally{setBusy(false)}}}>Guardar copia corregida y volver a comprobar</button>
    <a href={`${import.meta.env.VITE_API_BASE || ''}${endpoint}/responses/${report.id}/download`}>Descargar respuestas de esta comprobación</a>{error && <p role="alert">{error}</p>}
  </details>
}

export function RepeatReview({endpoint,repeats,report,current,request,onSaved}) {
  const [mapping,setMapping]=useState({}),[files,setFiles]=useState({}),[error,setError]=useState(''),[busy,setBusy]=useState(false)
  if(!repeats.length)return null
  const config=q=>mapping[q.name] || {id_field:'globalid',parent_field:'parentglobalid',parent_key:'globalid'}
  return <section><h4>Comprobar registros relacionados</h4><p>Adjunte una tabla por repetición. Confirme las columnas que identifican cada registro y lo vinculan a su principal; los nombres sugeridos pueden variar según la exportación.</p>
    {repeats.map(q=><fieldset key={q.name} disabled={busy}><legend>{q.label} · {q.name}</legend><p>Se vincula a: {q.parent || 'tabla principal de respuestas'}. Si no hay registros, adjunte un archivo con los encabezados.</p><label className="wizard-field">Tabla de {q.name}<input type="file" accept=".csv,.xlsx" onChange={e=>setFiles({...files,[q.name]:e.target.files?.[0]})}/></label>{[['id_field','Columna que identifica cada registro'],['parent_field','Columna que enlaza con su principal'],['parent_key','Columna identificadora en la tabla principal']].map(([key,label])=><label className="wizard-field" key={key}>{label}<input value={config(q)[key]} onChange={e=>setMapping({...mapping,[q.name]:{...config(q),[key]:e.target.value}})}/></label>)}</fieldset>)}
    <button className="primary" disabled={busy || !report || repeats.some(q=>!files[q.name] || Object.values(config(q)).some(v=>!v.trim()))} onClick={async()=>{setBusy(true);setError('');try{const body=new FormData();const relations=repeats.map(q=>({...config(q),repeat:q.name,filename:files[q.name].name}));body.append('mapping',JSON.stringify({report_id:report.id,relations}));for(const q of repeats)body.append('files',files[q.name]);await request(endpoint+'/relations',{method:'POST',body});await onSaved()}catch(e){setError(e.message)}finally{setBusy(false)}}}>Comprobar vínculos y cantidades</button>
    {!report && <p>Cargue primero las respuestas de la tabla principal.</p>}{error && <p role="alert">{error}</p>}
    {current && <div role="status"><p>Repeticiones: {current.result.errors} errores.</p><ul>{current.result.counts.map(c=><li key={c.repeat}>{c.repeat}: {c.rows} registros, {c.linked} con vínculo inequívoco.</li>)}</ul><ol>{current.result.findings.map((f,i)=><li key={i}>{f.table} · fila {f.row} · {f.field}: {f.message}</li>)}</ol>{current.result.pending.map(p=><p key={p}>{p}</p>)}</div>}
  </section>
}

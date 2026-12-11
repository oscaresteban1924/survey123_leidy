import { authorizedFetch } from './localAccess'
import { useEffect, useState } from 'react'
import './recovery.css'

async function api(path, method = 'GET') {
  const response = await authorizedFetch(`${import.meta.env.VITE_API_BASE || ''}${path}`, { method })
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail || 'No se pudo completar la recuperación')
  return data
}

export function BatchProgress({ sessionId, active }) {
  const [progress, setProgress] = useState(null)
  const [message, setMessage] = useState('')
  useEffect(() => {
    if (!active) return
    setMessage('')
    let alive = true
    const poll = () => api(`/api/sessions/${sessionId}/progress`).then(p => { if (alive) setProgress(p) }).catch(() => {})
    poll()
    const timer = setInterval(poll, 700)
    return () => { alive = false; clearInterval(timer) }
  }, [active, sessionId])
  if (!active) return null
  const cancel = async () => {
    try { const result = await api(`/api/sessions/${sessionId}/cancel`, 'POST'); setMessage(result.message) }
    catch (error) { setMessage(error.message) }
  }
  return <section className="panel" aria-label="Progreso del lote">
    <p role="status">{progress?.phase === 'FINALIZING' ? 'Verificando la entrega' : 'Procesando archivos'}: {progress?.completed || 0} / {progress?.total || 0}</p>
    <progress value={progress?.completed || 0} max={progress?.total || 1}/>
    <p>{progress?.file || ''}</p>
    <button className="secondary" onClick={cancel} disabled={Boolean(message) || progress?.phase !== 'PROCESSING'}>Cancelar al terminar el archivo</button>
    <p>{message || 'La cancelación conserva los archivos fuente y la entrega anterior.'}</p>
  </section>
}

export default function RecoveryPage({ session, busy, setBusy, notify, goSurvey, goWorkflow }) {
  const [data, setData] = useState({ runs: [], reviews: [], publications: [], warnings: [] })
  const [checks, setChecks] = useState({})
  const base = `/api/sessions/${session?.id}`
  const load = async () => {
    try { setData(await api(`${base}/recovery`)) } catch (e) { notify(e.message, 'error') }
  }
  useEffect(() => { if (session) load() }, [session?.id])
  const act = async (path, message, after) => {
    setBusy(true)
    try { const result = await api(`${base}${path}`, 'POST'); after?.(result); notify(message, 'success'); await load() }
    catch (e) { notify(e.message, 'error') }
    finally { setBusy(false) }
  }
  return <main className="page module-page recovery-page">
    <h1>Recuperación</h1><p>Consulte las ejecuciones conservadas y continúa operaciones pendientes con evidencia verificada.</p>
    <button className="secondary" disabled={busy} onClick={load}>Actualizar estado</button>
    {data.warnings.map((warning, i) => <p key={i} role="status">{warning}</p>)}
    <section className="panel"><h2>Entregas y ejecuciones</h2>
      {!data.runs.length && <p>No hay ejecuciones guardadas.</p>}
      {data.runs.map(run => <article key={run.id}><h3>{run.id}</h3><p>{run.current ? 'Entrega vigente' : run.valid ? 'Entrega verificada' : 'Ejecución incompleta o no verificable'}</p>
        {run.valid ? <button className="secondary" disabled={busy || run.current} onClick={() => act(`/recovery/runs/${run.id}/select`, 'Entrega seleccionada')}>Usar esta entrega</button>
          : <button className="secondary" disabled={busy} onClick={goWorkflow}>Revisar entradas y ejecutar de nuevo</button>}
      </article>)}
    </section>
    <section className="panel"><h2>Revisiones aplicadas</h2>
      {!data.reviews.length && <p>No hay revisiones aplicadas pendientes de entrega.</p>}
      {data.reviews.map(review => <article key={review.id}><p>Paquete {review.id.slice(0, 12)} · {review.pending ? 'Entrega pendiente' : 'Entrega construida'}</p>
        <button className="secondary" disabled={busy} onClick={() => act(`/recovery/reviews/${review.id}`, 'Entrega revisada verificada y seleccionada')}>{review.pending ? 'Reconstruir entrega revisada' : 'Usar entrega revisada'}</button>
      </article>)}
    </section>
    <section className="panel"><h2>Publicaciones de Survey123</h2>
      <p>Conecte la cuenta y el portal originales. Reanudar utiliza el mismo borrador aprobado y no crea otro formulario.</p>
      <button className="secondary" disabled={busy} onClick={goSurvey}>Conectar a ArcGIS</button>
      {!data.publications.length && <p>No hay intentos de publicación registrados.</p>}
      {data.publications.map(item => <article key={item.attempt_id}><h3>{item.subject[2]?.slice(0, 12)} · {item.status}</h3><p>{item.subject[0]} · {item.subject[1]}</p>
        <button className="secondary" disabled={busy || !data.arcgisConnected} onClick={() => act(`/recovery/publications/${item.attempt_id}/check`, 'Consulte remota completada', result => setChecks(old => ({...old, [item.attempt_id]: result})))}>Comprobar estado remoto</button>
        {checks[item.attempt_id] && <><p>{checks[item.attempt_id].note}</p><ul>{checks[item.attempt_id].remoteItems.map(remote => <li key={remote.id}>{remote.title} · {remote.id}</li>)}</ul>
          <button className="primary" disabled={busy || !checks[item.attempt_id].canResume} onClick={() => act(`/recovery/publications/${item.attempt_id}/resume`, 'Borrador publicado', () => setChecks({}))}>Reanudar este borrador</button></>}
      </article>)}
    </section>
  </main>
}

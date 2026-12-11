import { useEffect, useState, useId } from 'react'

const outcomes = { observations: 'Observaciones registradas', tested: 'Prueba realizada según el responsable', changes_required: 'Requiere correcciones' }

export default function DesignEvidence({ base, bundle, request }) {
  const [records, setRecords] = useState([]), [error, setError] = useState(''), [pending, setPending] = useState(false)
  const [reviewer, setReviewer] = useState(''), [device, setDevice] = useState(''), [observations, setObservations] = useState(''), [outcome, setOutcome] = useState('observations')
  const caseInputId = useId()
  const [cases, setCases] = useState([]), [caseId, setCaseId] = useState('general')
  const selectedCase = cases.find(c => c.id === caseId)
  const endpoint = `${base}/${bundle.id}/evidence`
  const load = async () => { const result = await request(endpoint); setRecords(result.records); setCases(result.test_cases || []) }
  useEffect(() => { load().catch(e => setError(e.message)) }, [endpoint])
  const submit = async event => {
    event.preventDefault(); setPending(true); setError('')
    const form = event.currentTarget
    try {
      const params = new URLSearchParams({ reviewer, device, observations, outcome, case_id: caseId })
      await request(`${endpoint}?${params}`, { method: 'POST', body: new FormData(form) })
      await load(); form.reset(); setObservations('')
    } catch (e) { setError(e.message) }
    finally { setPending(false) }
  }
  return <section className="wizard-card">
    <h3>Expediente de prueba de esta versión</h3>
    <p>Adjunte respuestas de prueba, informes o capturas. Cada registro queda vinculado al paquete generado y conserva el archivo original. Un cambio en el diseño requiere un nuevo paquete y nuevas evidencias.</p>
    <p>Registrar una prueba no verifica su contenido ni sustituye la autorización institucional.</p>
    <details><summary>Cómo realizar la prueba, paso a paso</summary><ol>{cases.map(c => <li key={c.id}><strong>{c.title}</strong><p>{c.instruction}</p><p>Resultado esperado: {c.expected}</p><button className="secondary" onClick={() => setCaseId(c.id)}>Registrar este caso: {c.title}</button><p>{records.some(r => r.case_id === c.id && r.integrity_ok) ? 'Tiene evidencia registrada; requiere revisión de contenido y entorno.' : 'Sin evidencia registrada para esta versión.'}</p></li>)}</ol><p>Repita los casos en cada dispositivo y destino de captura. Declare el entorno en cada registro.</p></details>
    <form onSubmit={submit}><fieldset disabled={pending} className="designer-fields">
      <div className="wizard-field"><label htmlFor={caseInputId}>Caso de prueba</label><select id={caseInputId} value={caseId} onChange={e => setCaseId(e.target.value)}><option value="general">Registro general</option>{cases.map(c => <option value={c.id} key={c.id}>{c.title}</option>)}</select></div>
      {selectedCase && <div className="inline-guidance"><p>{selectedCase.instruction}</p><p>Resultado esperado: {selectedCase.expected}</p></div>}
      <label className="wizard-field">Persona que registra la prueba<input required maxLength={2000} value={reviewer} onChange={e => setReviewer(e.target.value)}/></label>
      <label className="wizard-field">Dispositivo, versión de Survey123 y entorno<input required maxLength={2000} value={device} onChange={e => setDevice(e.target.value)}/></label>
      <label className="wizard-field">Resultado declarado<select value={outcome} onChange={e => setOutcome(e.target.value)}>{Object.entries(outcomes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label className="wizard-field">Comprobaciones, resultados y pendientes<textarea required maxLength={2000} value={observations} onChange={e => setObservations(e.target.value)}/></label>
      <label className="wizard-field">Archivo de evidencia (hasta 10 MB)<input required type="file" name="file"/></label>
      <button className="primary" type="submit">{pending ? 'Registrando…' : 'Registrar evidencia de esta versión'}</button>
    </fieldset></form>
    {error && <p role="alert">{error}</p>}
    <ul>{records.map((record, index) => <li key={record.id || index}><strong>{outcomes[record.outcome] || 'Registro pendiente de revisión'}</strong><p>{cases.find(c => c.id === record.case_id)?.title || 'Registro general'}</p><p>{record.reviewer} · {record.device} · {record.created_at}</p><p>{record.observations}</p>{record.integrity_ok ? <a href={`${import.meta.env.VITE_API_BASE || ''}${endpoint}/${record.id}`} download>Descargar evidencia: {record.filename}</a> : <p role="alert">La integridad de esta evidencia no pudo comprobarse.</p>}</li>)}</ul>
  </section>
}

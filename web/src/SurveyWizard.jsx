import TaskProgress from './TaskProgress'
import LocalAdaptation from './LocalAdaptation'
import { useEffect, useRef, useState } from 'react'

const stages = ['Conecte su cuenta', 'Seleccione el formulario', 'Elija cómo continuar', 'Revise la copia', 'Publique la copia']
const destinations = { HYBRID: 'Navegador y aplicación de campo', MOBILE: 'Aplicación de campo', WEB: 'Navegador web' }
function Input({ label, children, hint }) {
  return <label className="wizard-field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>
}

export default function SurveyWizard({ entry, session, active, busy, setBusy, notify, request, goRecovery }) {
  const [step, setStep] = useState(0)
  const [localMode, setLocalMode] = useState(false)
  const [workingEntry, setWorkingEntry] = useState(null)
  const [mode, setMode] = useState('credentials')
  const [auth, setAuth] = useState({ portal: 'https://www.arcgis.com', username: '', password: '', profile: '', save_profile: false })
  const [user, setUser] = useState('')
  const [surveys, setSurveys] = useState([])
  const [search, setSearch] = useState('')
  const [options, setOptions] = useState({ survey_id: '', capture_target: 'HYBRID', manzana_aplica: false, use_js_projection: true, gps_accuracy_threshold: '', gps_accuracy_block: true, prepared_by: '' })
  const [candidate, setCandidate] = useState(null)
  const [approval, setApproval] = useState({ approver: '', note: '' })
  const [reviewed, setReviewed] = useState(false)
  const [approved, setApproved] = useState(false)
  const [publication, setPublication] = useState({ new_title: '', folder: '' })
  const [receipt, setReceipt] = useState(null)
  const [error, setError] = useState(null)
  const [progress, setProgress] = useState('')
  const [diagnostic, setDiagnostic] = useState(null)
  const heading = useRef(null)
  const selected = surveys.find(survey => survey.id === options.survey_id)
  const base = `/api/sessions/${session?.id}/arcgis`
  useEffect(() => {
    if (!session) return
    let alive = true
    request(base).then(data => {
      if (!alive || !data.connected) return
      setUser(data.user); setSurveys(data.surveys || []); setStep(1)
      setOptions(current => ({ ...current, prepared_by: data.user || '' }))
    }).catch(() => {})
    return () => { alive = false }
  }, [session?.id])
  useEffect(() => { if(entry) {setWorkingEntry(null);setStep(0);setLocalMode(true)} }, [entry])
  useEffect(() => { if (!active) setAuth(current => ({ ...current, password: '' })) }, [active])
  useEffect(() => { if (active) { heading.current?.focus({ preventScroll: true }); window.scrollTo(0, 0) } }, [step, receipt, active])
  const invalidate = () => { setCandidate(null); setApproved(false); setReviewed(false); setReceipt(null) }
  const edit = patch => { setOptions(current => ({ ...current, ...patch })); invalidate(); setError(null); setDiagnostic(null) }
  const post = async (route, body) => {
    const data = await request(`${base}${route}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    if (data.ok !== true) {
      const issue = new Error('Hay asuntos que resolver antes de continuar.')
      issue.details = [...(data.blockers || []), ...(data.failures || [])]
      if (data.unresolvedChoices) issue.details.push(`${data.unresolvedChoices} opciones requieren revisión.`)
      throw issue
    }
    return data
  }
  const perform = async (label, action) => {
    setBusy(true); setProgress(label); setError(null)
    try { await action() }
    catch (issue) { setError({ message: issue.message, details: issue.details || [] }); notify('No se completó la operación. Revise las instrucciones indicadas en pantalla.', 'error') }
    finally { setBusy(false); setProgress('') }
  }
  const connect = () => {
    const body = mode === 'profile' ? { portal: auth.portal, profile: auth.profile } : { ...auth, profile: auth.save_profile ? auth.profile : null }
    setAuth(current => ({ ...current, password: '' }))
    perform('Conectando y buscando sus formularios…', async () => {
      const data = await post('/connect', body)
      invalidate(); setUser(data.user); setSurveys(data.surveys || []); setSearch('')
      setOptions(current => ({ ...current, survey_id: '', prepared_by: data.user || '' })); setStep(1)
    })
  }
  const openEditor = () => perform('Abriendo una copia editable del formulario…', async () => {
    const data = await post(`/forms/${options.survey_id}/adapt`, {})
    setWorkingEntry({ adaptationId: data.adaptationId, token: crypto.randomUUID(), fromArcGIS: true, preparedBy: user })
    setLocalMode(true); setStep(0)
  })
  const prepare = () => {
    if (!selected || !options.prepared_by.trim() || !Number.isFinite(Number(options.gps_accuracy_threshold)) || !(Number(options.gps_accuracy_threshold) > 0) || !options.gps_accuracy_block) {
      setError({ message: 'Complete la configuración de la copia.', details: [
        ...(!selected ? ['Seleccione el formulario original.'] : []),
        ...(!options.prepared_by.trim() ? ['Indique la persona que prepara la copia.'] : []),
        ...(!Number.isFinite(Number(options.gps_accuracy_threshold)) || !(Number(options.gps_accuracy_threshold) > 0) ? ['Indique una precisión GPS mayor que cero, en metros.'] : []),
        ...(!options.gps_accuracy_block ? ['Active el control de precisión GPS para preparar esta copia para publicación.'] : []),
      ] });
      document.getElementById(!options.prepared_by.trim() ? 'copy-preparer' : 'copy-accuracy')?.focus();
      return
    }
    perform('Preparando y comprobando su copia…', async () => {
    invalidate()
    const body = { ...options, gps_accuracy_threshold: options.gps_accuracy_threshold === '' ? null : Number(options.gps_accuracy_threshold) }
    const prepared = await post('/release/prepare', body)
    await post('/release/verify', { release_id: prepared.releaseId })
    setCandidate(prepared); setStep(3)
    setPublication(current => ({ ...current, new_title: current.new_title || `${selected?.title || 'Formulario'} - GINF` }))
  })
  }
  const diagnose = route => perform('Comprobando los formularios…', async () => {
    const body = { ...options, gps_accuracy_threshold: options.gps_accuracy_threshold === '' ? null : Number(options.gps_accuracy_threshold) }
    setDiagnostic(await post(route, body))
  })
  const approve = () => perform('Guardando la aprobación…', async () => {
    await post('/release/approve', { ...approval, release_id: candidate.releaseId })
    setApproved(true); setStep(4)
  })
  const publish = () => perform('Publicando la copia en ArcGIS…', async () => {
    const data = await post('/release/publish', { ...publication, release_id: candidate.releaseId })
    setReceipt(data)
  })
  const back = next => { setError(null); setStep(next) }
  const visible = surveys.filter(survey => `${survey.title} ${survey.owner}`.toLocaleLowerCase().includes(search.toLocaleLowerCase()))
  const invalidAccuracy = !Number.isFinite(Number(options.gps_accuracy_threshold)) || !(Number(options.gps_accuracy_threshold) > 0)
  const differentPerson = approval.approver.trim().toLocaleLowerCase() !== options.prepared_by.trim().toLocaleLowerCase()
  return <main className="page survey-wizard">
    <header className="task-heading"><p className="eyebrow">ADAPTAR SURVEY123</p><h1>Adaptar un formulario existente</h1><p>{receipt ? 'La copia se publicó correctamente.' : localMode ? 'Seleccione el archivo, adapte los textos y revise los cambios antes de descargar la copia.' : 'Abra un formulario del portal o de su equipo. Después elija qué necesita modificar.'}</p></header>
    {step===0 && <nav className="source-route" aria-label="Origen del formulario"><button aria-pressed={localMode} disabled={busy} onClick={()=>setLocalMode(true)}><strong>Archivo de este equipo</strong><span>Editar un XLSForm o proyecto ZIP</span></button><button aria-pressed={!localMode} disabled={busy} onClick={()=>setLocalMode(false)}><strong>Cuenta de ArcGIS</strong><span>Consultar los formularios del portal</span></button></nav>}
    <div hidden={step !== 0 || !localMode}><LocalAdaptation entry={workingEntry || entry} session={session} request={request} open={localMode && step === 0} onToggle={setLocalMode}/></div>
    {localMode && step === 0 && <button className="secondary" onClick={() => {setLocalMode(false);if(user) setStep(1)}}>Volver a los formularios de ArcGIS</button>}
    <div hidden={localMode && step === 0}>
    <TaskProgress steps={candidate || step>=3 ? stages : stages.slice(0,3)} current={step} label="Pasos para copiar el formulario"/>
    {step > 0 && <div className="wizard-account"><span>Conectado como <strong>{user}</strong></span><button className="text-action" disabled={busy} onClick={() => { invalidate(); back(0) }}>Cambiar cuenta</button></div>}
    <section className="wizard-card" aria-busy={busy}>
      {step === 0 && <>
        <h2 ref={heading} tabIndex={-1}>Conecte su cuenta de ArcGIS</h2><p>Utilice la cuenta con la que administra sus formularios de Survey123.</p>
        <div className="login-options" role="group" aria-label="Forma de conexión"><button aria-pressed={mode === 'credentials'} disabled={busy} onClick={() => { setMode('credentials'); setError(null) }}>Usuario y contraseña</button><button aria-pressed={mode === 'profile'} disabled={busy} onClick={() => { setMode('profile'); setAuth(current => ({...current,password:''})); setError(null) }}>Utilizar un perfil guardado</button></div>
        {mode === 'credentials' ? <div className="wizard-form"><Input label="Usuario de ArcGIS"><input autoComplete="username" disabled={busy} value={auth.username} onChange={e => setAuth({ ...auth, username: e.target.value })}/></Input><Input label="Contraseña"><input type="password" autoComplete="current-password" disabled={busy} value={auth.password} onChange={e => setAuth({ ...auth, password: e.target.value })}/></Input></div> : <Input label="Nombre del perfil guardado" hint="El perfil debe existir en este equipo. Si su organización utiliza inicio de sesión corporativo, utilice su perfil configurado."><input disabled={busy} value={auth.profile} onChange={e => setAuth({ ...auth, profile: e.target.value })}/></Input>}
        <details className="wizard-advanced"><summary>Otro portal u opciones de conexión</summary><Input label="Dirección del portal"><input disabled={busy} type="url" value={auth.portal} onChange={e => setAuth({ ...auth, portal: e.target.value })}/></Input>{mode === 'credentials' && <><label className="wizard-check"><input type="checkbox" disabled={busy} checked={auth.save_profile} onChange={e => setAuth({ ...auth, save_profile: e.target.checked })}/>Guardar la conexión como perfil en este equipo</label>{auth.save_profile && <Input label="Nombre del nuevo perfil"><input disabled={busy} value={auth.profile} onChange={e => setAuth({ ...auth, profile: e.target.value })}/></Input>}</>}</details>
        <div className="wizard-actions"><span>La contraseña se retira de la pantalla al conectar.</span><button className="primary" disabled={busy || !session || (mode === 'profile' ? !auth.profile.trim() : !auth.username.trim() || !auth.password || (auth.save_profile && !auth.profile.trim()))} onClick={connect}>{busy ? 'Conectando…' : 'Conectar y consultar formularios'}</button></div>
      </>}
      {step === 1 && <>
        <h2 ref={heading} tabIndex={-1}>Seleccione el formulario que desea adaptar</h2><p>Seleccione el original. La publicación creará un formulario nuevo.</p>
        <Input label="Buscar un formulario"><input type="search" disabled={busy} placeholder="Escriba parte del nombre" value={search} onChange={e => setSearch(e.target.value)}/></Input>
        <fieldset className="survey-options"><legend>Formularios disponibles ({surveys.length})</legend>{visible.map(survey => <label key={survey.id} className={survey.id === options.survey_id ? 'selected' : ''}><input type="radio" name="survey" disabled={busy} checked={survey.id === options.survey_id} onChange={() => { edit({ survey_id: survey.id }); setPublication(current => ({ ...current, new_title: `${survey.title} - GINF` })) }}/><span><strong>{survey.title}</strong><small>Propietario: {survey.owner}</small></span></label>)}{!visible.length && <p>{surveys.length ? 'No se encontraron coincidencias. Busque con otro nombre.' : 'Esta cuenta no muestra formularios disponibles. Compruebe el portal y los permisos, o cambie de cuenta.'}</p>}</fieldset>
        <div className="wizard-actions"><span>{selected ? `Seleccionado: ${selected.title}` : 'Seleccione un formulario para continuar.'}</span><button className="primary" disabled={busy || !selected} onClick={() => back(2)}>Continuar con este formulario</button></div>
      </>}
      {step === 2 && <>
        <h2 ref={heading} tabIndex={-1}>¿Qué desea hacer con este formulario?</h2><p>Formulario seleccionado: <strong>{selected?.title}</strong>.</p>
        <section className="adapt-route-card"><span className="eyebrow">EDITAR UNA COPIA</span><h3>Adapte las preguntas a su proyecto</h3><p>Revise las preguntas, cambie su redacción y sus opciones, ajuste condiciones y agregue los campos distritales que falten.</p><ul><li>Conserva el formulario original y sus archivos de apoyo.</li><li>Guarda el avance y permite revisar cada cambio.</li><li>Descarga una copia para continuar en Survey123 Connect.</li></ul><button className="primary" disabled={busy || !selected} onClick={openEditor}>Abrir en el editor</button><p className="muted">No necesita configurar el GPS ni publicar para comenzar a editar. Se requiere que el formulario contenga un archivo XLSForm.</p></section>
        <button className="text-action" disabled={busy} onClick={() => back(1)}>Cambiar formulario</button>
        <details className="wizard-advanced"><summary>Preparar una copia distrital para publicar en ArcGIS</summary><p>Este recorrido aplica la configuración al original seleccionado y solicita revisión antes de publicar. Los cambios realizados en el editor se descargan y se publican desde Survey123 Connect.</p>
        <div className="wizard-form"><Input label="¿Dónde se responderá la encuesta?"><select disabled={busy} value={options.capture_target} onChange={e => edit({ capture_target: e.target.value })}>{Object.entries(destinations).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></Input><Input label="Persona que prepara la copia"><input id="copy-preparer" aria-invalid={Boolean(error && !options.prepared_by.trim())} disabled={busy} value={options.prepared_by} onChange={e => edit({ prepared_by: e.target.value })}/></Input></div>
        <Input label="Precisión GPS máxima, en metros" hint={error && invalidAccuracy ? 'Indique una precisión GPS mayor que cero, en metros.' : 'Utilice el límite definido por el responsable del proyecto. Es obligatorio para preparar una nueva captura.'}><input id="copy-accuracy" aria-invalid={Boolean(error && invalidAccuracy)} type="number" min="0.1" step="any" disabled={busy} value={options.gps_accuracy_threshold} onChange={e => edit({ gps_accuracy_threshold: e.target.value })}/></Input><details className="wizard-advanced"><summary>Ajustar ubicación, GPS y manzana catastral</summary><label className="wizard-check"><input type="checkbox" disabled={busy} checked={options.manzana_aplica} onChange={e => edit({ manzana_aplica: e.target.checked })}/>Incluir manzana catastral</label><p>Las coordenadas X/Y se calculan automáticamente sin scripts externos.</p><label className="wizard-check"><input type="checkbox" disabled={busy} checked={options.gps_accuracy_block} onChange={e => edit({ gps_accuracy_block: e.target.checked })}/>Impedir el envío cuando el GPS supere el límite</label></details>
        <p className="inline-guidance">Para publicar desde este asistente se requieren territorio obligatorio, coordenadas X/Y automáticas y bloqueo por precisión GPS. Una copia preparada aún necesita prueba real y autorización del responsable.</p><div className="wizard-actions"><span>{selected ? `Seleccionado: ${selected.title}` : 'Seleccione un formulario para continuar.'}</span><button className="primary" disabled={busy} onClick={prepare}>{busy ? 'Preparando…' : 'Preparar copia para revisar'}</button></div>
        <details className="wizard-advanced"><summary>Comprobaciones adicionales</summary><p>Consulte problemas del formulario o genere un inventario de los formularios accesibles en su cuenta.</p><div className="button-row"><button className="secondary" disabled={busy || !selected} onClick={() => diagnose('/preflight')}>Comprobar el formulario elegido</button><button className="secondary" disabled={busy} onClick={() => diagnose('/portfolio')}>Revisar formularios disponibles</button></div>{diagnostic && <div role="status"><p>{diagnostic.records ? `${diagnostic.records.length} formularios revisados.` : 'Comprobación terminada.'}</p>{diagnostic.warnings?.map((warning, index) => <p key={index}>{warning}</p>)}<details><summary>Ver informe detallado</summary><pre>{JSON.stringify(diagnostic, null, 2)}</pre></details></div>}</details>
        </details>
      </>}
      {step === 3 && candidate && <>
        <h2 ref={heading} tabIndex={-1}>La copia está preparada. Revise antes de publicar</h2><p>Otra persona debe comprobar el formulario preparado y aprobarlo. Todavía no se ha publicado en ArcGIS.</p>
        <dl className="wizard-summary"><div><dt>Formulario original</dt><dd>{selected?.title}</dd></div><div><dt>Se responderá en</dt><dd>{destinations[options.capture_target]}</dd></div><div><dt>Preparado por</dt><dd>{options.prepared_by}</dd></div><div><dt>Estado de los archivos</dt><dd>Verificados</dd></div></dl>
        <a className="secondary wizard-download" href={`${import.meta.env.VITE_API_BASE || ''}${base}/release/${candidate.releaseId}/form`} download>Descargar formulario y expediente para revisar</a>
        {candidate.warnings?.length > 0 && <div className="inline-guidance"><strong>Aspectos que debe revisar</strong><ul>{candidate.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul></div>}
        <div className="wizard-form"><Input label="Persona que revisa y aprueba" hint="Debe ser distinta de quien preparó la copia."><input disabled={busy} value={approval.approver} onChange={e => { setApproval({ ...approval, approver: e.target.value }); setApproved(false) }}/></Input><Input label="Nota de revisión"><textarea disabled={busy} placeholder="Describa las comprobaciones realizadas en la copia" value={approval.note} onChange={e => { setApproval({ ...approval, note: e.target.value }); setApproved(false) }}/></Input></div>
        <label className="wizard-check"><input type="checkbox" disabled={busy} checked={reviewed} onChange={e => { setReviewed(e.target.checked); setApproved(false) }}/>He revisado el formulario preparado y sus avisos.</label>
        {approval.approver.trim() && !differentPerson && <p className="inline-guidance" role="status">Solicite a otra persona que revise la copia. Quien la prepara no puede aprobarla.</p>}
        <details className="wizard-advanced"><summary>Ver identificador y archivos de respaldo</summary><p>{candidate.releaseId}</p><p>{candidate.directory}</p></details>
        <div className="wizard-actions"><button className="secondary" disabled={busy} onClick={() => { invalidate(); back(2) }}>Volver a la configuración</button><button className="primary" disabled={busy || !reviewed || !differentPerson || !approval.approver.trim() || !approval.note.trim()} onClick={approve}>Aprobar y continuar</button></div>
      </>}
      {step === 4 && approved && !receipt && <>
        <h2 ref={heading} tabIndex={-1}>Copia aprobada para publicación</h2><p>Se creará un formulario nuevo en la cuenta de <strong>{user}</strong>. El original seguirá disponible.</p>
        <Input label="Nombre de la nueva copia"><input disabled={busy} value={publication.new_title} onChange={e => setPublication({ ...publication, new_title: e.target.value })}/></Input>
        <details className="wizard-advanced"><summary>Elegir una carpeta de ArcGIS</summary><Input label="Carpeta de destino" hint="Opcional. Si lo deja vacío, ArcGIS administrará la carpeta de la copia."><input disabled={busy} value={publication.folder} onChange={e => setPublication({ ...publication, folder: e.target.value })}/></Input></details>
        <p className="approval-note">Revisado por {approval.approver}: {approval.note}</p>
        <div className="wizard-actions"><button className="secondary" disabled={busy} onClick={() => back(3)}>Volver a la revisión</button><button className="primary" disabled={busy || !publication.new_title.trim()} onClick={publish}>Publicar nueva copia</button></div>
      </>}
      {receipt && <div className="wizard-success"><span aria-hidden="true">✓</span><h2 ref={heading} tabIndex={-1}>Copia publicada</h2><p><strong>{receipt.title}</strong></p><p>El original se conservó. Puede consultar el identificador y el recibo de publicación.</p><details className="wizard-advanced"><summary>Ver datos de la publicación</summary><p>Formulario: {receipt.itemId}</p><p>{receipt.receipt}</p></details><div className="wizard-actions"><button className="secondary" disabled={busy} onClick={goRecovery}>Ver publicaciones y entregas</button><button className="primary" disabled={busy} onClick={() => { invalidate(); setApproval({ approver: '', note: '' }); back(1) }}>Adaptar otro formulario</button></div></div>}
      {progress && <p className="wizard-progress" role="status">{progress}</p>}
      {error && <div className="wizard-error" role="alert"><strong>No se completó este paso</strong><p>{error.message}</p>{error.details.length > 0 && <ul>{error.details.map((detail, index) => <li key={index}>{String(detail)}</li>)}</ul>}{step === 4 && <><p>Antes de volver a publicar, consulte si ArcGIS alcanzó a crear un borrador.</p><button className="secondary" onClick={goRecovery}>Consultar intento de publicación</button></>}</div>}
    </section>
  </div></main>
}

import { authorizedFetch } from './localAccess'
import { useEffect, useMemo, useRef, useState } from 'react'
import './deliverables.css'
import RecoveryPage, { BatchProgress } from './RecoveryPage'
import { StartPage, ColumnReview } from './TaskExperience'
import SurveyWizard from './SurveyWizard'
import SurveyDesigner from './SurveyDesigner'

const API = import.meta.env.VITE_API_BASE || ''
const steps = ['Archivos de entrada', 'Revisar columnas', 'Archivos de entrega']

const isCompleteDelivery = result => Boolean(
  result?.ok === true && Number(result?.blocked || 0) === 0 && result?.preservation === 'COMPLETA'
)

function Icon({ name, size = 20 }) {
  const paths = {
    home: <><path d="m3 11 9-8 9 8"/><path d="M5 10v10h14V10"/><path d="M9 20v-6h6v6"/></>,
    merge: <><path d="M7 3v5c0 2 2 4 5 4h5"/><path d="m14 9 3 3-3 3"/><path d="M7 21v-4c0-3 2-5 5-5"/></>,
    cloud: <><path d="M17.5 19H6a4 4 0 0 1-.5-7.97A6 6 0 0 1 17 9.5h.5a4.75 4.75 0 0 1 0 9.5Z"/><path d="m9 14 3-3 3 3"/><path d="M12 11v7"/></>,
    review: <><path d="M9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></>,
    settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.83 2.83-.06-.06a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1 1.55V21h-4v-.08A1.7 1.7 0 0 0 9 19.37a1.7 1.7 0 0 0-1.88.34l-.06.06-2.83-2.83.06-.06A1.7 1.7 0 0 0 4.63 15a1.7 1.7 0 0 0-1.55-1H3v-4h.08A1.7 1.7 0 0 0 4.63 9a1.7 1.7 0 0 0-.34-1.88l-.06-.06 2.83-2.83.06.06A1.7 1.7 0 0 0 9 4.63a1.7 1.7 0 0 0 1-1.55V3h4v.08a1.7 1.7 0 0 0 1 1.55 1.7 1.7 0 0 0 1.88-.34l.06-.06 2.83 2.83-.06.06A1.7 1.7 0 0 0 19.37 9a1.7 1.7 0 0 0 1.55 1H21v4h-.08a1.7 1.7 0 0 0-1.52 1Z"/></>,
    upload: <><path d="M12 3v12"/><path d="m7 8 5-5 5 5"/><path d="M5 21h14a2 2 0 0 0 2-2v-3"/><path d="M3 16v3a2 2 0 0 0 2 2"/></>,
    file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6"/><path d="M8 13h8M8 17h6"/></>,
    shield: <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/></>,
    arrow: <><path d="M5 12h14"/><path d="m13 6 6 6-6 6"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    close: <><path d="m6 6 12 12M18 6 6 18"/></>,
    folder: <><path d="M3 6h6l2 2h10v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/><path d="M3 6V5a2 2 0 0 1 2-2h4l2 3"/></>,
  }
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>
}

async function request(path, options = {}) {
  const response = await authorizedFetch(`${API}${path}`, options)
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    const error = new Error(Array.isArray(payload.detail) ? payload.detail.map(item => `${item.loc?.slice(1).join(' · ')}: ${item.msg}`).join('; ') : payload.detail || 'No se pudo completar la operación.')
    error.status = response.status
    throw error
  }
  return payload
}

async function recoverSession() {
  const savedId = globalThis.localStorage?.getItem('survey-ginf-session-id')
  if (savedId) {
    try { return await request(`/api/sessions/${encodeURIComponent(savedId)}`) }
    catch (error) { if (error.status !== 404) throw error }
  }
  try { return await request('/api/sessions/latest') }
  catch (error) {
    if (error.status !== 404) throw error
    return request('/api/sessions',{method:'POST'})
  }
}

function Sidebar({ view, setView, health, busy }) {
  const nav = [
    ['home', 'Inicio', 'home'], ['file', 'Crear encuesta', 'designer'], ['cloud', 'Adaptar Survey123', 'survey'],
    ['merge', 'Unificar archivos', 'workflow'], ['review', 'Revisiones', 'reviews'],
    ['shield', 'Recuperación', 'recovery'], ['settings', 'Ajustes', 'settings'],
  ]
  return <aside className="sidebar">
    <div className="brand"><div className="brand-mark">S</div><div><strong>Survey GINF</strong><span>Gestión de encuestas</span></div></div>
    <p className="nav-label">ESPACIO DE TRABAJO</p>
    <nav aria-label="Navegación principal">{nav.map(([icon,label,key]) => <button key={key} aria-label={label} aria-current={view === key ? 'page' : undefined} className={view === key ? 'active' : ''} disabled={busy} onClick={() => setView(key)}><Icon name={icon}/><span>{label}</span></button>)}</nav>
    <div className="sidebar-spacer"/>
    <div className="catalog-card"><span className="status-dot"/><strong>Catálogo listo</strong><p>{health?.catalog?.territories || '—'} barrios y veredas<br/>{health?.catalog?.districts || '—'} comunas y corregimientos</p></div>
    <div className="version">Survey GINF {health?.version || '—'}</div>
  </aside>
}

function Topbar({ title, busy, online }) {
  return <header className="topbar"><div className="breadcrumb"><span>Survey GINF</span><b>/</b>{title}</div><div className={`system-pill ${busy ? 'busy' : ''} ${!online ? 'offline' : ''}`}><span/>{busy ? 'Procesando…' : online ? 'Sistema listo' : 'Sin conexión local'}</div></header>
}

function Stepper({ current, onNavigate, busy }) {
  return <ol className="stepper" aria-label="Progreso de unificación">{steps.map((label,index) => <li key={label}><button aria-label={`${label}, paso ${index + 1} de ${steps.length}`} disabled={busy || index > current} onClick={() => index <= current && onNavigate?.(index)} aria-current={index === current ? 'step' : undefined} className={`${index === current ? 'current' : ''} ${index < current ? 'done' : ''}`}><span>{index < current ? <Icon name="check" size={15}/> : index + 1}</span><b>{label}</b></button></li>)}</ol>
}

function FilesStep({ files, onUpload, onDelete, onAnalyze, busy, issue }) {
  const input = useRef(null)
  const [dragging,setDragging] = useState(false)
  const receive = list => list?.length && onUpload(Array.from(list))
  const invalidFiles = files.filter(file => file.validation_status === 'ERROR')
  return <div className="workflow-content">
    <div className="section-heading"><p>PASO 1 DE 3</p><h2>Seleccione los archivos que desea preparar</h2><span>Aceptamos Excel, CSV y paquetes Shapefile en ZIP. Los originales nunca se modifican.</span></div>
    <div className={`dropzone ${dragging ? 'dragging' : ''}`} role="button" tabIndex="0" aria-label="Agregar archivos Excel, CSV o paquetes Shapefile ZIP" onKeyDown={e => ['Enter',' '].includes(e.key) && input.current?.click()} onDragOver={e => {e.preventDefault();setDragging(true)}} onDragLeave={() => setDragging(false)} onDrop={e => {e.preventDefault();setDragging(false);receive(e.dataTransfer.files)}} onClick={() => input.current?.click()}>
      <input ref={input} type="file" accept=".xlsx,.xls,.csv,.zip" multiple hidden onChange={e => receive(e.target.files)}/>
      <div className="upload-icon"><Icon name="upload" size={25}/></div><h3>Arrastre los archivos aquí</h3><p>o seleccione esta área para buscarlos en su equipo</p><span>Excel · CSV · Shapefile ZIP · varios archivos a la vez</span>
    </div>
    <details className="shp-help"><summary>Requisitos para cargar un Shapefile ZIP</summary><div><p>Comprima una sola capa por ZIP. No cargue los componentes por separado.</p><ul><li>Obligatorios: <code>.shp</code>, <code>.shx</code>, <code>.dbf</code> y <code>.prj</code> con el mismo nombre base.</li><li>Opcional: <code>.cpg</code> para declarar la codificación de caracteres.</li><li>Geometrías admitidas: Punto, Punto M y Punto Z. La salida utiliza X/Y; M/Z permanecen íntegros únicamente en la fuente original.</li><li>Líneas, polígonos y multipuntos se bloquean para no alterar el significado.</li><li>El CRS se lee del <code>.prj</code> y la salida se reproyecta a EPSG:9377. Nunca se asume un CRS faltante.</li><li>Límites: 250 MB por archivo y 2 GB por sesión.</li></ul></div></details>
    {issue && <div className="upload-issue" role="alert"><Icon name="close"/><div><strong>No se pudo incorporar el archivo o paquete</strong><p>{issue}</p><span>Corrige el archivo indicado y vuelve a cargar el lote; ninguna carga parcial fue conservada.</span></div></div>}
    {files.length > 0 && <div className="file-list"><div className="list-header"><strong>{files.length} archivo{files.length !== 1 ? 's' : ''}</strong><span>{invalidFiles.length ? `${invalidFiles.length} requiere${invalidFiles.length === 1 ? '' : 'n'} atención` : 'Listos para analizar'}</span></div>{files.map(file => {const invalid=file.validation_status === 'ERROR';return <div className={`file-row ${invalid ? 'invalid' : ''}`} key={file.id}><div className="file-type"><Icon name="file"/></div><div><strong>{file.name}</strong><span>{invalid ? 'El archivo cambió o ya no puede validarse' : file.kind === 'shapefile' ? `${file.layer_name} · ${file.geometry_type} · ${file.source_crs} · ${file.feature_count} registros · ${file.null_geometries || 0} sin geometría` : `${file.source_format || 'TABLA'} · ${(file.size / 1024).toFixed(1)} KB`}</span>{file.warnings?.map((warning,index) => <small className={invalid ? 'file-error' : 'file-warning'} key={index}>{warning}</small>)}</div><span className={`ready-tag ${invalid ? 'invalid' : ''}`}>{invalid ? <Icon name="close" size={14}/> : <Icon name="check" size={14}/>} {invalid ? 'Reemplazar' : file.kind === 'shapefile' ? 'SHP validado' : 'Cargado'}</span><button className="icon-button" onClick={() => onDelete(file.id)} aria-label={`Quitar ${file.name}`}><Icon name="close" size={18}/></button></div>})}</div>}
    <div className="protection-banner"><Icon name="shield"/><div><strong>Los archivos originales se conservan</strong><span>Trabajaremos sobre copias. Podrá consultar los datos originales en la entrega.</span></div></div>
    <div className="workflow-actions"><span>{invalidFiles.length ? 'Quite o reemplace los archivos con error para continuar' : files.length ? `${files.length} archivo${files.length !== 1 ? 's' : ''} preparado${files.length !== 1 ? 's' : ''}` : 'Agregue al menos un archivo para continuar'}</span><button className="primary" disabled={!files.length || invalidFiles.length > 0 || busy} onClick={onAnalyze}>Revisar columnas <Icon name="arrow" size={18}/></button></div>
  </div>
}

function ValidationStep({ result, onValidate, onBack, onContinue, busy }) {
  return <div className="center-step"><div className="center-icon"><Icon name="review" size={30}/></div><p className="eyebrow">PASO 3 DE 3</p><h2>{result?.ok ? 'Archivos preparados para generar la entrega' : result ? 'Hay archivos que necesitan atención' : 'Estamos revisando sus archivos'}</h2><p>{result?.ok ? 'Revisamos las columnas y la ubicación. Crearemos copias organizadas de sus datos y sus capas geográficas.' : result ? 'Revise los archivos indicados. Puede volver a las columnas para corregir la selección.' : 'La comprobación se realiza automáticamente después de confirmar las columnas.'}</p>{result && <><div className={`validation-result ${result.ok ? 'ok' : 'error'}`} role="status"><Icon name={result.ok ? 'check' : 'close'}/><div><strong>{result.ok ? 'Comprobación terminada' : 'No pudimos continuar con todos los archivos'}</strong><span>{result.ready} archivos listos · {result.blocked} necesitan atención</span></div></div>{!result.ok && <div className="blocker-list">{result.files?.filter(file => !file.ok).map(file => <div key={file.archivo}><strong>{file.archivo}</strong><details><summary>Ver el problema detectado</summary><span>{[...(file.blockers || []),...(file.mapping_risks || [])].join(' · ') || 'Requiere revisión'}</span></details></div>)}</div>}</>}<div className="button-row"><button className="secondary" disabled={busy} onClick={onBack}>Volver a revisar columnas</button>{!result?.ok && <button className="primary" disabled={busy} onClick={onValidate}>{busy ? 'Comprobando…' : 'Volver a comprobar'}</button>}{result?.ok && <button className="primary" disabled={busy} onClick={onContinue}>{busy ? 'Creando su entrega…' : 'Generar archivos de entrega'} <Icon name="arrow" size={18}/></button>}</div></div>
}

function ResultsStep({ result, onRun, onOpen, onBack, onCorrect, onNew, busy }) {
  const complete = isCompleteDelivery(result)
  const partial = Boolean(result && !complete)
  return <div className={`center-step results-step ${partial ? 'partial-result' : ''}`}><div className={`center-icon ${complete ? 'success' : partial ? 'warning' : ''}`}><Icon name={complete ? 'check' : partial ? 'close' : 'folder'} size={32}/></div><p className="eyebrow">ARCHIVOS DE ENTREGA</p><h2>{complete ? 'Archivos de entrega preparados' : partial ? 'El lote quedó incompleto' : 'Cree la entrega definitiva'}</h2><p>{complete ? 'La entrega incluye los datos organizados, las capas geográficas y los archivos originales.' : partial ? 'No se creó una entrega definitiva publicable. Revise los archivos bloqueados antes de usar estas salidas.' : 'Se crearán capas punto SHP en EPSG:9377, tablas XLSX y evidencia. Las fuentes permanecen intactas.'}</p>{result ? <><div className="result-metrics"><div><strong>{result.processed || 0}</strong><span>archivos procesados</span></div><div><strong>{result.blocked || 0}</strong><span>archivos bloqueados</span></div><div><strong>{complete ? 'Conservados' : 'Revisar'}</strong><span>archivos originales</span></div></div>{partial && <div className="partial-banner" role="alert"><Icon name="close"/><div><strong>Resultado parcial: no debe publicarse</strong><p>{result.blocked || 0} archivo{Number(result.blocked || 0) === 1 ? '' : 's'} presentaron bloqueos. La preservación reportada es {result.preservation || 'no confirmada'}.</p></div></div>}{complete && <><div className="delivery-hero"><div className="feature-icon green"><Icon name="folder"/></div><div><span>SALIDA DEFINITIVA</span><strong>Datos y capas listos para consultar</strong><details><summary>Ver ubicación en mi equipo</summary><code>{result.definitiveOutput}</code></details></div><button className="primary" onClick={onOpen}>Abrir entrega</button></div><div className="deliverable-explainer"><div><Icon name="cloud"/><span><b>CAPAS_SHP</b>ZIP y componentes SHP · EPSG:9377</span></div><div><Icon name="file"/><span><b>TABLAS_XLSX</b>Datos estándar, originales y auditoría</span></div><div><Icon name="shield"/><span><b>EVIDENCIA</b>Manifiesto, bitácora y reporte</span></div></div></>}<div className="layer-list"><div className="list-header"><strong>{complete ? 'Capas geográficas exportadas' : 'Capas disponibles en el resultado parcial'}</strong><span>Formato ESRI Shapefile</span></div>{result.layers?.length ? result.layers.map((layer,index) => <div className="layer-row" key={`${layer.name}-${index}`}><div><strong>{layer.name}</strong><span>{layer.records} registros · {layer.geometries} geometrías · {layer.nullGeometries} sin geometría · {layer.crs}</span></div><a className="secondary" aria-label={`Descargar capa ${layer.name} en ZIP SHP`} href={`${API}${layer.downloadUrl}`} download>Descargar ZIP SHP</a></div>) : <div className="layer-empty">No se generaron capas geográficas utilizables.</div>}</div><div className="button-row">{partial ? <><button className="secondary" onClick={onNew}>Iniciar otra unificación</button><button className="primary" onClick={onCorrect}>Corregir archivos y correspondencias</button></> : <><button className="secondary" onClick={onNew}>Nueva unificación</button><button className="primary large" onClick={onOpen}>Abrir carpeta de entrega</button></>}</div></> : <div className="button-row"><button className="secondary" onClick={onBack}>← Volver</button><button className="primary large" disabled={busy} onClick={onRun}>Crear entrega final <Icon name="arrow"/></button></div>}</div>
}

function Workflow({ session, setSession, busy, setBusy, notify }) {
  const [step,setStep] = useState(0), [structures,setStructures] = useState([]), [activeIndex,setActiveIndex] = useState(0), [validation,setValidation] = useState(null), [result,setResult] = useState(null), [uploadIssue,setUploadIssue] = useState(''), [running,setRunning] = useState(false)
  const files = session?.files || []
  const upload = async list => {if(!session)return notify('La sesión todavía se está preparando.','error');setBusy(true);setUploadIssue('');try{const data=new FormData();list.forEach(file => data.append('files',file));await request(`/api/sessions/${session.id}/files`,{method:'POST',body:data});setSession(await request(`/api/sessions/${session.id}`));notify('Archivos cargados. Continúa para revisar sus columnas.','success')}catch(e){setUploadIssue(e.message);notify(e.message,'error')}finally{setBusy(false)}}
  const remove = async id => {setBusy(true);try{await request(`/api/sessions/${session.id}/files/${id}`,{method:'DELETE'});setSession(await request(`/api/sessions/${session.id}`))}catch(e){notify(e.message,'error')}finally{setBusy(false)}}
  const analyze = async () => {setBusy(true);try{const data=await request(`/api/sessions/${session.id}/analyze`,{method:'POST'});setStructures(data.structures);setStep(1);setActiveIndex(0)}catch(e){notify(e.message,'error')}finally{setBusy(false)}}
  const save = async structure => {setBusy(true);try{const values=Object.fromEntries(structure.fields.map(field => [field.name,field.selected || []]));await request(`/api/sessions/${session.id}/structures/${structure.fingerprint}/mapping`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({values,input_crs:structure.inputCrs || 'AUTO',coordinate_authority:structure.coordinateAuthority || 'AUTO'})});const updated=structures.map(item => item.fingerprint === structure.fingerprint ? {...item,reviewed:true} : item);setStructures(updated);const next=updated.findIndex(item => !item.reviewed);if(next >= 0){setActiveIndex(next);notify('Columnas confirmadas. Revise el siguiente grupo de archivos.','success')}else{setValidation(null);setStep(2);setValidation(await request(`/api/sessions/${session.id}/preflight`,{method:'POST'}));notify('Columnas confirmadas. Revise el resultado de la comprobación.','success')}}catch(e){notify(e.message,'error')}finally{setBusy(false)}}
  const validate = async () => {setBusy(true);try{setValidation(await request(`/api/sessions/${session.id}/preflight`,{method:'POST'}))}catch(e){notify(e.message,'error')}finally{setBusy(false)}}
  const run = async () => {setBusy(true);setRunning(true);try{const data=await request(`/api/sessions/${session.id}/run`,{method:'POST'});setResult(data);if(data.cancelled){setResult(null);notify('Proceso cancelado. Puede intentarlo de nuevo cuando quieras.','info');return}if(isCompleteDelivery(data))notify('Entrega completa creada con preservación confirmada.','success');else notify(`El lote terminó con ${data.blocked || 0} archivo(s) bloqueado(s) o preservación incompleta.`,'error')}catch(e){notify(e.message,'error')}finally{setBusy(false);setRunning(false)}}
  const open = () => request(`/api/sessions/${session.id}/open-delivery`,{method:'POST'}).catch(e => notify(e.message,'error'))
  const reset = async () => {setBusy(true);try{setSession(await request('/api/sessions',{method:'POST'}));setStructures([]);setValidation(null);setResult(null);setStep(0)}catch(e){notify(e.message,'error')}finally{setBusy(false)}}
  return <main className="page workflow-page"><div className="workflow-title"><div><p className="eyebrow">ASISTENTE DE UNIFICACIÓN</p><h1>Prepara sus archivos</h1><span>Cargue sus datos, confirme las columnas y crea su entrega.</span></div></div><BatchProgress sessionId={session?.id} active={running}/><div className="workflow-card"><Stepper current={step} busy={busy} onNavigate={target => {if(target === step)return;setStep(target);if(target < 2)setValidation(null);if(target < 3)setResult(null)}}/>{step === 0 && <FilesStep files={files} onUpload={upload} onDelete={remove} onAnalyze={analyze} busy={busy || !session} issue={uploadIssue}/>} {step === 1 && <ColumnReview structures={structures} setStructures={setStructures} activeIndex={activeIndex} setActiveIndex={setActiveIndex} onSave={save} onBack={() => setStep(0)} busy={busy}/>} {step === 2 && !result && <ValidationStep result={validation} onValidate={validate} onBack={() => setStep(1)} onContinue={run} busy={busy}/>} {step === 2 && result && <ResultsStep result={result} onRun={run} onOpen={open} onBack={() => setStep(2)} onCorrect={() => {setResult(null);setValidation(null);setStep(0)}} onNew={reset} busy={busy}/>}</div></main>
}

function ModuleHeader({ eyebrow, title, description, action }) {
  return <div className="module-header"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p>{description}</p></div>{action}</div>
}

function Field({ label, hint, children }) {
  return <label className="form-field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>
}

function Toggle({ checked, onChange, label, description }) {
  return <label className="toggle-row"><input type="checkbox" checked={checked} onChange={e => onChange(e.target.checked)}/><span className="toggle-control"/><span><b>{label}</b><small>{description}</small></span></label>
}

function OperationResult({ result }) {
  if (!result) return null
  const data = result.data || {}
  const lists = [
    ['Bloqueadores', data.blockers], ['Fallos de integridad', data.failures], ['Advertencias', data.warnings],
  ].filter(([,items]) => Array.isArray(items) && items.length)
  return <div className={`operation-result ${result.ok === false ? 'error' : 'ok'}`} role={result.ok === false ? 'alert' : 'status'} aria-live={result.ok === false ? 'assertive' : 'polite'}><Icon name={result.ok === false ? 'close' : 'check'}/><div><strong>{result.title || (result.ok === false ? 'Requiere atención' : 'Operación terminada')}</strong><p>{result.message}</p>{data.releaseId && <div className="release-reference"><span>IDENTIFICADOR DEL CANDIDATO</span><code>{data.releaseId}</code></div>}{Number.isFinite(data.unresolvedChoices) && <p><b>Decisiones sin resolver:</b> {data.unresolvedChoices}</p>}{lists.map(([title,items]) => <section className="operation-detail" key={title}><b>{title}</b><ul>{items.map((item,index) => <li key={`${title}-${index}`}>{typeof item === 'string' ? item : JSON.stringify(item)}</li>)}</ul></section>)}{Array.isArray(data.records) && <details className="operation-records"><summary>Ver los {data.records.length} registros auditados del portafolio</summary><div>{data.records.map((record,index) => <article key={record.id || record.item_id || index}>{Object.entries(record).map(([key,value]) => <p key={key}><b>{key.replaceAll('_',' ')}</b><span>{Array.isArray(value) ? value.join(', ') : typeof value === 'object' && value !== null ? JSON.stringify(value) : String(value ?? '—')}</span></p>)}</article>)}</div></details>}{result.path && <code>{result.path}</code>}</div></div>
}

function ReviewsPage({ session, busy, setBusy, notify, goWorkflow }) {
  const [data,setData] = useState({available:false,records:[],correctable:[],pending:0}), [page,setPage] = useState(0)
  const [proposal,setProposal] = useState({proposer:'',note:''}), [approval,setApproval] = useState({approver:'',note:''}), [actor,setActor] = useState('')
  const [packet,setPacket] = useState(null), [packetApproved,setPacketApproved] = useState(false), [result,setResult] = useState(null), [dirty,setDirty] = useState(false)
  const load = async () => {if(!session)return;setBusy(true);try{setData(await request(`/api/sessions/${session.id}/reviews`))}catch(e){notify(e.message,'error')}finally{setBusy(false)}}
  useEffect(() => {setPacket(null);setPacketApproved(false);setDirty(false);load()},[session])
  const change = (recordIndex,key,value) => {setPacket(null);setPacketApproved(false);setDirty(true);setData(current => ({...current,records:current.records.map((row,index) => index === recordIndex ? {...row,[key]:value} : row)}))}
  const act = async (path, body, success, after) => {setBusy(true);try{const response=await request(`/api/sessions/${session.id}${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const ok=response.ok === true;if(ok)after?.(response);setResult({ok,title:ok ? success : `${success}: requiere atención`,message:response.blockers?.join(' · ') || `Aplicados: ${response.applied ?? '—'} · pendientes: ${response.pending ?? '—'}`,path:response.delivery || response.directory || response.receipt || response.path,data:response});notify(ok ? success : 'La operación requiere atención.',ok ? 'success':'error')}catch(e){setPacket(null);setPacketApproved(false);setResult({ok:false,title:'No se pudo completar',message:e.message,data:{failures:[e.message]}});notify(e.message,'error')}finally{setBusy(false)}}
  const save = async () => {setBusy(true);try{await request(`/api/sessions/${session.id}/reviews`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({records:data.records})});setPacket(null);setPacketApproved(false);setDirty(false);notify('Decisiones guardadas.','success');await load()}catch(e){notify(e.message,'error')}finally{setBusy(false)}}
  const pageSize=20, pages=Math.max(1,Math.ceil(data.records.length/pageSize)), visible=data.records.slice(page*pageSize,(page+1)*pageSize)
  return <main className="page module-page"><ModuleHeader eyebrow="CONTROL DE CALIDAD" title="Revise los registros pendientes" description="Indique qué debe corregirse, explique el cambio y pide a otra persona que lo revise antes de crear la nueva entrega." action={<button className="secondary" disabled={busy} onClick={load}>Actualizar cola</button>}/>
    {!data.available ? <section className="empty-state"><div className="center-icon"><Icon name="review" size={28}/></div><h2>Aún no hay registros que revisar</h2><p>La cola se crea al ejecutar una unificación. Si todos los registros cumplen las reglas, permanecerá vacía.</p><button className="primary" onClick={goWorkflow}>Ir a unificar archivos</button></section> : <>
      <section className="review-toolbar"><div><strong>{data.records.length}</strong><span>registros en cola</span></div><div><strong>{data.pending}</strong><span>decisiones pendientes</span></div><div className="pagination"><button aria-label="Página anterior" disabled={page===0} onClick={() => setPage(page-1)}>←</button><span>Página {page+1} de {pages}</span><button aria-label="Página siguiente" disabled={page>=pages-1} onClick={() => setPage(page+1)}>→</button></div><button className="primary" disabled={busy} onClick={save}>Guardar decisiones</button></section>
      <div className="review-list">{visible.map((row,localIndex) => {const index=page*pageSize+localIndex;const id=String(row.record_id || row.actual__id_enc || index);return <article className="review-card" key={`${id}-${index}`}><div className="review-card-head"><div><span>REGISTRO</span><strong>{id}</strong><small>{row.archivo_fuente}</small></div><Field label="Decisión"><select value={row.decision || 'PENDIENTE'} onChange={e => change(index,'decision',e.target.value)}><option>PENDIENTE</option><option>APROBAR_SIN_CAMBIO</option><option>CORREGIR</option><option>DESCARTAR</option></select></Field><Field label="Revisor"><input value={row.revisor || ''} onChange={e => change(index,'revisor',e.target.value)}/></Field></div><Field label="Justificación"><textarea value={row.justificacion_revision || ''} onChange={e => change(index,'justificacion_revision',e.target.value)} placeholder="Explica la decisión para que pueda auditarse."/></Field>{row.decision === 'CORREGIR' && <details><summary>Editar valores corregibles</summary><div className="correction-grid">{data.correctable.map(field => <Field key={field} label={field}><input value={row[`corregir__${field}`] || ''} onChange={e => change(index,`corregir__${field}`,e.target.value)} placeholder={String(row[`actual__${field}`] ?? '')}/></Field>)}</div></details>}</article>})}</div>
      <section className="panel governance-panel"><div className="panel-title"><span>✓</span><div><h2>Aprobar y aplicar el paquete</h2><p>La persona que aprueba debe ser distinta de quien propone.</p></div></div>{dirty && <p role="status">Guarde las decisiones antes de proponer el paquete.</p>}{packet && <p>Paquete en revisión: <code>{packet.packet_id}</code></p>}<div className="approval-grid"><div><div className="form-grid two"><Field label="Propuesto por"><input value={proposal.proposer} onChange={e => setProposal({...proposal,proposer:e.target.value})}/></Field><Field label="Nota de propuesta"><input value={proposal.note} onChange={e => setProposal({...proposal,note:e.target.value})}/></Field></div><button className="secondary" disabled={busy || dirty || !proposal.proposer.trim()} onClick={() => act('/reviews/propose',proposal,'Paquete de revisión preparado',data => {setPacket({packet_id:data.packetId,manifest_sha256:data.manifestSha256});setPacketApproved(false)})}>Proponer paquete</button></div><div><div className="form-grid two"><Field label="Aprobado por"><input value={approval.approver} onChange={e => setApproval({...approval,approver:e.target.value})}/></Field><Field label="Nota de aprobación"><input value={approval.note} onChange={e => setApproval({...approval,note:e.target.value})}/></Field></div><button className="secondary" disabled={!packet || busy || !approval.approver.trim() || !approval.note.trim()} onClick={() => act('/reviews/approve',{...approval,...packet},'Paquete aprobado',() => setPacketApproved(true))}>Aprobar paquete</button></div></div><div className="apply-row"><Field label="Actor de aplicación"><input value={actor} onChange={e => setActor(e.target.value)} placeholder="Responsable"/></Field><button className="primary" disabled={!packetApproved || busy} onClick={() => act('/reviews/apply',{actor:actor || null,...packet},'Revisión aplicada y nueva entrega creada',() => {setPacket(null);setPacketApproved(false)})}>Aplicar sobre copias nuevas</button></div><OperationResult result={result}/></section>
    </>}
  </main>
}

function SettingsPage({ session, busy, setBusy, notify }) {
  const [settings,setSettings] = useState(null), [result,setResult] = useState(null)
  const load = async () => {if(!session)return;try{setSettings(await request(`/api/sessions/${session.id}/settings`))}catch(e){notify(e.message,'error')}}
  useEffect(() => {load()},[session])
  const save = async () => {setBusy(true);try{const body={workers:Number(settings.workers),resume:settings.resume,require_approved_recipe:settings.requireApprovedRecipe,policy_path:settings.selectedPolicy || null,rules_path:settings.selectedRules || null};const data=await request(`/api/sessions/${session.id}/settings`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});setSettings({...settings,...data});notify('Configuración guardada.','success')}catch(e){notify(e.message,'error')}finally{setBusy(false)}}
  const action = async (name,title) => {setBusy(true);try{const data=await request(`/api/sessions/${session.id}/governance/${name}`,{method:'POST'});setResult({ok:data.ok !== false,title,message:data.reason || `${data.events ?? ''} eventos verificados`,path:data.path});notify(title,data.ok === false?'error':'success')}catch(e){setResult({ok:false,title:'No se pudo completar',message:e.message});notify(e.message,'error')}finally{setBusy(false)}}
  if(!settings)return <main className="page module-page"><ModuleHeader eyebrow="CONFIGURACIÓN" title="Preparando ajustes" description="Leyendo catálogo, reglas y controles de ejecución."/></main>
  return <main className="page module-page"><ModuleHeader eyebrow="CONFIGURACIÓN" title="Ajustes operativos y gobierno" description="Controla el uso de memoria, la reanudación, la aprobación humana y verifica la cadena de auditoría." action={<button className="primary" disabled={busy} onClick={save}>Guardar ajustes</button>}/>
    <div className="settings-grid"><section className="panel"><div className="panel-title"><span>1</span><div><h2>Rendimiento seguro</h2><p>Excel consume memoria por archivo; dos trabajadores es el equilibrio recomendado.</p></div></div><Field label="Archivos procesados en paralelo" hint="Rango 1–8. Utilice 1 si trabajas con libros muy grandes."><input type="number" min="1" max="8" value={settings.workers} onChange={e => setSettings({...settings,workers:e.target.value})}/></Field><Toggle checked={settings.resume} onChange={value => setSettings({...settings,resume:value})} label="Reutilizar resultados íntegros" description="Solo reutiliza artefactos que superen la verificación de huella."/><Toggle checked={settings.requireApprovedRecipe} onChange={value => setSettings({...settings,requireApprovedRecipe:value})} label="Exigir correspondencias aprobadas" description="Bloquea el pipeline si una estructura no fue confirmada por una persona."/></section>
      <section className="panel"><div className="panel-title"><span>2</span><div><h2>Política y reglas</h2><p>Puede usar los valores internos o indicar archivos TOML del proyecto.</p></div></div><Field label="Archivo de política"><input value={settings.selectedPolicy || ''} onChange={e => setSettings({...settings,selectedPolicy:e.target.value})} placeholder={settings.policy}/></Field><Field label="Paquete de reglas"><input value={settings.selectedRules || ''} onChange={e => setSettings({...settings,selectedRules:e.target.value})} placeholder={settings.rules}/></Field><div className="path-note"><span>Valores internos</span><code>{settings.policy}</code><code>{settings.rules}</code></div></section>
      <section className="panel catalog-panel"><div className="panel-title"><span>3</span><div><h2>Catálogo territorial</h2><p>Resumen del catálogo autoritativo cargado en esta ejecución.</p></div></div><div className="catalog-metrics"><div><strong>{settings.catalog?.barrios_veredas ?? '—'}</strong><span>barrios y veredas</span></div><div><strong>{settings.catalog?.comunas_corregimientos_con_nombre ?? '—'}</strong><span>comunas y corregimientos</span></div><div><strong>{settings.catalogValid ? 'Íntegro' : 'Revisar'}</strong><span>validación</span></div></div><code className="fingerprint">{settings.catalogFingerprint}</code></section>
      <section className="panel"><div className="panel-title"><span>4</span><div><h2>Evidencia y auditoría</h2><p>Compruebe la cadena criptográfica y genera artefactos legibles.</p></div></div><div className="stack-actions"><button className="secondary" onClick={() => action('verify','Cadena de auditoría verificada')}>Verificar bitácora</button><button className="secondary" onClick={() => action('export','Bitácora JSONL exportada')}>Exportar bitácora</button><button className="secondary" onClick={() => action('report','Reporte HTML generado')}>Generar reporte HTML</button><button className="secondary" onClick={() => request(`/api/sessions/${session.id}/open-output`,{method:'POST'})}>Abrir carpeta de la sesión</button></div><OperationResult result={result}/></section>
    </div>
  </main>
}

export default function App() {
  const [view,setView] = useState('home'), [health,setHealth] = useState(null), [session,setSession] = useState(null), [busy,setBusy] = useState(false), [toast,setToast] = useState(null), [bootError,setBootError] = useState('')
  const [surveyEntry, setSurveyEntry] = useState(null)
  const [designerEntry, setDesignerEntry] = useState(null)
  const [designerVisited,setDesignerVisited] = useState(false)
  const [workflowVisited,setWorkflowVisited] = useState(false), [surveyVisited,setSurveyVisited] = useState(false)
  const toastTimer = useRef(null)
  const bootStarted = useRef(false)
  const notify = (message,type='info') => {setToast({message,type});clearTimeout(toastTimer.current);toastTimer.current=setTimeout(() => setToast(null),4500)}
  const boot = () => {setBootError('');Promise.all([request('/api/health'),recoverSession()]).then(([h,s]) => {setHealth(h);setSession(s);if(s.recoveryWarnings?.length)notify(s.recoveryWarnings.join(' '),'error')}).catch(e => {setBootError(e.message);notify(e.message,'error')})}
  useEffect(() => {if(!bootStarted.current){bootStarted.current=true;boot()}return () => clearTimeout(toastTimer.current)},[])
  useEffect(() => {if(session?.id)globalThis.localStorage?.setItem('survey-ginf-session-id',session.id)},[session?.id])
  useEffect(() => { window.scrollTo(0, 0); if(view === 'workflow')setWorkflowVisited(true); if(view === 'survey')setSurveyVisited(true); if(view === 'designer')setDesignerVisited(true) }, [view])
  const title = useMemo(() => ({home:'Inicio',designer:'Crear encuesta',workflow:'Unificar archivos',survey:'Adaptar Survey123',reviews:'Revisiones',recovery:'Recuperación',settings:'Ajustes'}[view]),[view])
  return <div className="app-shell"><Sidebar view={view} setView={setView} health={health} busy={busy}/><section className="main-shell"><Topbar title={title} busy={busy} online={Boolean(health && session)}/>{bootError && <div className="boot-error" role="alert"><span>{bootError}</span><button onClick={boot}>Reintentar conexión</button></div>}{view === 'home' && <StartPage session={session} request={request} fileCount={session?.files?.length || 0} onNavigate={(target, entry) => { if(entry) { if(target === 'survey') setSurveyEntry({...entry,token:crypto.randomUUID()}); else setDesignerEntry({...entry, token: crypto.randomUUID()}); } setView(target) }} ready={Boolean(session) && !busy}/>} {(view === 'workflow' || workflowVisited) && <div hidden={view !== 'workflow'}><Workflow session={session} setSession={setSession} busy={busy} setBusy={setBusy} notify={notify}/></div>} {(view === 'survey' || surveyVisited) && <div hidden={view !== 'survey'}><SurveyWizard entry={surveyEntry} key={session?.id} session={session} active={view === 'survey'} busy={busy} setBusy={setBusy} notify={notify} request={request} goRecovery={() => setView('recovery')}/></div>} {(view === 'designer' || designerVisited) && <div hidden={view !== 'designer'}><SurveyDesigner entry={designerEntry} goWorkflow={() => setView('workflow')} key={session?.id} session={session} request={request} busy={busy} setBusy={setBusy} notify={notify}/></div>} {view === 'reviews' && <ReviewsPage session={session} busy={busy} setBusy={setBusy} notify={notify} goWorkflow={() => setView('workflow')}/>} {view === 'recovery' && <RecoveryPage session={session} busy={busy} setBusy={setBusy} notify={notify} goSurvey={() => setView('survey')} goWorkflow={() => setView('workflow')}/>} {view === 'settings' && <SettingsPage session={session} busy={busy} setBusy={setBusy} notify={notify}/>}</section>{busy && <div className="loading-line" role="progressbar" aria-label="Operación en curso"/>}{toast && <div className={`toast ${toast.type}`} role={toast.type === 'error' ? 'alert' : 'status'} aria-live={toast.type === 'error' ? 'assertive' : 'polite'}><span>{toast.type === 'success' ? <Icon name="check"/> : toast.type === 'error' ? <Icon name="close"/> : null}</span>{toast.message}</div>}</div>
}

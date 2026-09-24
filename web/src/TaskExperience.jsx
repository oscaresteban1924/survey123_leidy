import {BackupWorkspace} from './ProjectTools'
import VersionWorkspace from './VersionWorkspace'
import './experience.css'
import { useEffect, useState } from 'react'

export function StartPage({ onNavigate, fileCount, ready, session, request }) {
  const [workspaceOpen,setWorkspaceOpen]=useState(false),[adaptations,setAdaptations]=useState([])
  useEffect(()=>{let alive=true;if(session)request(`/api/sessions/${session.id}/adaptations`).then(data=>{if(alive)setAdaptations(data.items)}).catch(()=>{});return()=>{alive=false}},[session?.id])
  const [recent, setRecent] = useState(null), [recentError, setRecentError] = useState(''), [library, setLibrary] = useState([])
  useEffect(() => { let alive = true; if (session) request(`/api/sessions/${session.id}/designer`).then(data => { if (alive) setRecent(data) }).catch(() => { if (alive) setRecentError('No se pudo consultar el borrador. Abra Continuar trabajo para reintentar.') }); return () => { alive = false } }, [session?.id])
  useEffect(() => { let alive = true; if(session) request(`/api/sessions/${session.id}/designer/library`).then(data => { if(alive) setLibrary(data.items.sort((a,b) => (b.created_at || '').localeCompare(a.created_at || '')).slice(0,3)) }).catch(() => {}); return () => { alive = false } }, [session?.id])
  const next = recent?.bundle ? 'Realizar la prueba y registrar evidencias' : !recent?.design?.purpose || !recent?.design?.author ? 'Completar el objetivo y responsable' : !recent?.design?.accuracy ? 'Definir las condiciones de captura' : !recent?.design?.questions?.length ? 'Agregar preguntas' : 'Revisar requisitos y preparar el formulario'
  const tasks = [
    { view: 'designer', mark: '01', title: 'Crear encuesta', description: 'Defina el objetivo, las preguntas y las condiciones de captura.', action: 'Crear nueva encuesta', detail: 'Su borrador anterior permanece en el historial.', entry: {kind:'new'} },
    { view: 'survey', mark: '02', title: 'Adaptar una existente', description: 'Seleccione un XLSForm de su equipo o conecte ArcGIS para preparar una copia.', action: 'Comenzar con Survey123', detail: 'Revise lo que se conserva y lo que cambiará.' },
    { view: recent?.revision ? 'designer' : 'recovery', mark: '03', title: 'Continuar trabajo', description: recent?.revision ? `${recent.design.title || 'Encuesta sin título'}. Siguiente paso: ${next}.` : 'Retome sus diseños y consulte las entregas disponibles.', action: 'Continuar trabajo', detail: 'Su avance queda guardado en este equipo.' },
  ]
  return <main className="page task-start">
    <header className="task-heading"><p className="eyebrow">ESPACIO DE TRABAJO</p><h1>Crear y adaptar encuestas de Survey123</h1><p>Seleccione una tarea. Cada proceso incluye instrucciones y revisión de requisitos.</p></header>
    <div hidden={workspaceOpen}>
    {fileCount > 0 && <section className="resume-work" aria-label="Trabajo en curso"><div><strong>Hay {fileCount} archivo{fileCount === 1 ? '' : 's'} cargado{fileCount === 1 ? '' : 's'}</strong><p>Puede continuar con estos archivos o consultar sus entregas anteriores.</p></div><button className="secondary" disabled={!ready} onClick={() => onNavigate('workflow')}>Retomar trabajo</button></section>}
    <div className="task-options">{tasks.map(task => <section className="task-option" key={task.mark}><span className="task-number">{task.mark}</span><h2>{task.title}</h2><p>{task.description}</p><small>{task.detail}</small><button className={task.view === 'survey' ? 'primary' : 'secondary'} disabled={!ready} onClick={() => onNavigate(task.view, task.entry)}>{task.action}<span aria-hidden="true"> →</span></button></section>)}</div>
    {library.length > 0 && <section className="wizard-card" aria-label="Encuestas recientes"><h2>Encuestas conservadas recientemente</h2><ul>{library.map(record => <li key={record.id}><strong>{record.design.title || 'Sin título'}</strong><p>Siguiente paso: adaptar una copia y revisar sus requisitos.</p><button className="secondary" disabled={!ready} onClick={() => onNavigate('designer', {kind:'copy', record})}>Adaptar copia de {record.design.title || 'encuesta sin título'}</button></li>)}</ul></section>}
    {recent?.warnings?.map((warning, index) => <p role="status" className="inline-guidance" key={index}>{warning}</p>)}
    {recentError && <p role="alert">{recentError}</p>}
    <section className="resume-work" aria-label="Herramientas de revisión"><div><h2>Archivos y entregas</h2><p>Revise respuestas, prepare archivos y consulte pendientes.</p></div><button className="secondary" disabled={!ready} onClick={() => onNavigate('workflow')}>Elegir archivos</button><button className="secondary" disabled={!ready} onClick={() => onNavigate('reviews')}>Ver registros pendientes</button></section>
    {!!adaptations.length && <section className="wizard-card"><h2>Adaptaciones en curso</h2>{adaptations.map(a=><p key={a.id}><strong>{a.title}</strong> · {a.saved_at?new Date(a.saved_at).toLocaleString('es-CO'):'Original importado'} <button className="secondary" onClick={()=>onNavigate('survey',{kind:'resumeAdaptation',adaptationId:a.id})}>Retomar adaptación {a.id.slice(-8)}</button></p>)}</section>}
    </div>
    <VersionWorkspace onWorkspaceOpen={setWorkspaceOpen} session={session} request={request} goDesigner={() => onNavigate('designer')} goSurvey={key => onNavigate('survey', key ? {kind:'adaptVersion',key} : undefined)}/>
    <div hidden={workspaceOpen}>{session && <BackupWorkspace session={session} request={request}/>}
    <section className="task-footer"><div><strong>Los archivos originales se conservan</strong><p>Los cambios se guardan en copias nuevas.</p></div><button className="text-action" disabled={!ready} onClick={() => onNavigate('recovery')}>Ver entregas anteriores →</button></section></div>
  </main>
}

export function ColumnReview({ structures, setStructures, activeIndex, setActiveIndex, onSave, onBack, busy }) {
  const structure = structures[activeIndex]
  if (!structure) return null
  const assigned = name => structure.fields.find(field => field.name === name)?.selected?.length > 0
  const coordinatesReady = (assigned('longitud') && assigned('latitud')) || (assigned('coord_x') && assigned('coord_y'))
  const update = (name, selected) => setStructures(items => items.map((item, index) => index !== activeIndex ? item : {
    ...item, reviewed: false, fields: item.fields.map(field => field.name !== name ? field : { ...field, selected, manual: true, confidence: 0 }),
  }))
  const locationNames = assigned('coord_x') && assigned('coord_y') && !(assigned('longitud') && assigned('latitud')) ? ['coord_x', 'coord_y'] : ['longitud', 'latitud']
  const primaryNames = ['id_enc', 'cod_com', 'cod_bar', ...locationNames]
  const primary = structure.fields.filter(field => primaryNames.includes(field.name))
  const additional = structure.fields.filter(field => !primaryNames.includes(field.name))
  const row = field => {
    const fromGeometry = field.selected?.some(column => [structure.geometryXColumn, structure.geometryYColumn].includes(column))
    const choices = field.selected || []
    return <div className="column-row" key={field.name}>
      <div className="column-description"><label htmlFor={`column-${field.name}`}>{field.label}</label><p>{field.description}</p></div>
      <div className="column-choice">
        <select id={`column-${field.name}`} disabled={busy || fromGeometry} value={field.multiple ? '' : choices[0] || ''} onChange={event => {
          const value = event.target.value
          update(field.name, field.multiple ? [...choices, value].filter(Boolean) : value ? [value] : [])
        }}>
          <option value="">{field.multiple ? 'Elegir una columna…' : 'No tengo este dato'}</option>
          {structure.columns.filter(column => !field.multiple || !choices.includes(column)).map(column => <option key={column}>{column}</option>)}
        </select>
        {field.multiple && <div className="selected-columns">{choices.map(column => <button key={column} disabled={busy} aria-label={`Quitar la columna ${column}`} onClick={() => update(field.name, choices.filter(value => value !== column))}>{column} ×</button>)}</div>}
        <small>{fromGeometry ? 'Tomado de la ubicación de su capa' : field.manual ? 'Selección modificada por usted' : choices.length ? 'Columna sugerida: confirme que corresponde' : 'No se encontró una columna para este dato'}</small>
      </div>
      <div className="column-example"><span>Ejemplo</span><p>{field.manual ? 'Vuelva a confirmar la columna seleccionada.' : field.examples?.length ? field.examples.join(' · ') : 'Sin muestra disponible'}</p></div>
    </div>
  }
  return <div className="workflow-content column-review">
    <div className="section-heading"><p>PASO 2 DE 3</p><h2>Confirme la correspondencia de las columnas</h2><span>Compare las sugerencias con sus datos. Cambie las que no correspondan antes de continuar.</span></div>
    <div className="file-group"><div><strong>{structure.representativeName}</strong><span>{structure.rowCount.toLocaleString('es-CO')} registros · {structure.fileCount} archivo{structure.fileCount === 1 ? '' : 's'} con las mismas columnas</span></div>{structures.length > 1 && <label>Grupo de archivos<select aria-label="Grupo de archivos" disabled={busy} value={activeIndex} onChange={event => setActiveIndex(Number(event.target.value))}>{structures.map((item, index) => <option key={item.fingerprint} value={index}>{item.representativeName} · {item.reviewed ? 'Confirmado' : 'Por revisar'}</option>)}</select></label>}</div>
    <div className="column-table">{primary.map(row)}</div>
    <details className="additional-columns"><summary>Revisar otros datos y coordenadas X/Y ({additional.length})</summary><div className="column-table">{additional.map(row)}</div></details>
    {!coordinatesReady && <p className="inline-guidance" role="status">Falta la ubicación. Seleccione longitud y latitud, o abra «Otros datos» para indicar las coordenadas X/Y.</p>}
    <div className="workflow-actions"><button className="secondary" disabled={busy} onClick={onBack}>Volver a los archivos</button><span>{activeIndex + 1} de {structures.length} grupos de archivos</span><button className="primary" disabled={busy || !coordinatesReady} onClick={() => onSave(structure)}>{structures.some((item, index) => index !== activeIndex && !item.reviewed) ? 'Confirmar y revisar el siguiente' : 'Confirmar columnas y continuar'}</button></div>
  </div>
}

import HelpCenter from './HelpCenter'
import {BackupWorkspace} from './ProjectTools'
import VersionWorkspace from './VersionWorkspace'
import './experience.css'
import { useEffect, useState, useRef } from 'react'

export function StartPage({ onNavigate, fileCount, ready, session, request }) {
  const [section, setSection] = useState('forms')
  const picker = useRef(null)
  const [adaptations, setAdaptations] = useState([]), [query, setQuery] = useState('')
  const [recent, setRecent] = useState(null), [library, setLibrary] = useState([])
  const [errors, setErrors] = useState([]), [loading, setLoading] = useState(true), [refresh, setRefresh] = useState(0)
  useEffect(() => {
    let alive = true
    if (!session) return () => { alive = false }
    setLoading(true); setErrors([]); setAdaptations([]); setRecent(null); setLibrary([])
    const base = `/api/sessions/${session.id}`
    Promise.allSettled([request(base + '/adaptations'), request(base + '/designer'), request(base + '/designer/library')]).then(results => {
      if (!alive) return
      const labels = ['adaptaciones guardadas', 'borrador de encuesta', 'biblioteca de encuestas']
      setErrors(results.flatMap((r, i) => r.status === 'rejected' ? [labels[i]] : []))
      if (results[0].status === 'fulfilled') setAdaptations([...(results[0].value.items || [])].sort((a,b) => (b.saved_at || '').localeCompare(a.saved_at || '')))
      if (results[1].status === 'fulfilled') setRecent(results[1].value)
      if (results[2].status === 'fulfilled') setLibrary((results[2].value.items || []).sort((a,b) => (b.created_at || '').localeCompare(a.created_at || '')).slice(0,3))
      setLoading(false)
    })
    return () => { alive = false }
  }, [session?.id, refresh])
  const next = recent?.bundle ? 'Realizar la prueba y registrar evidencias' : !recent?.design?.purpose || !recent?.design?.author ? 'Completar el objetivo y responsable' : !recent?.design?.accuracy ? 'Definir las condiciones de captura' : !recent?.design?.questions?.length ? 'Agregar preguntas' : 'Revisar requisitos y preparar el formulario'
  const filtered = adaptations.filter(a => `${a.title} ${a.id}`.toLocaleLowerCase('es').includes(query.trim().toLocaleLowerCase('es')))
  const resume = a => onNavigate('survey', {kind:'resumeAdaptation', adaptationId:a.id})
  const openFile = event => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (file) onNavigate('survey', {kind:'importFile', file})
  }
  return <main className="page task-start form-desk">
    <header className="desk-heading"><div><span className="eyebrow">SU ESPACIO DE TRABAJO</span><h1>Formularios</h1><p>Cree, adapte y organice sus encuestas en un solo lugar.</p></div></header>
    <nav className="desk-navigation" aria-label="Secciones de formularios">{[['forms','Mis formularios'],['checks','Pruebas y revisión'],['backup','Respaldo']].map(([value,label]) => <button key={value} aria-pressed={section === value} onClick={() => setSection(value)}>{label}</button>)}</nav>
    <div hidden={section !== 'forms'}>
      <div className="home-studio"><section className="import-panel" aria-label="Abrir un formulario"><div className="import-heading"><span className="eyebrow">ADAPTAR Y COPIAR</span><h2>Adapte un formulario</h2><p>Abra su encuesta, ajuste las preguntas y guarde una nueva versión.</p></div>
        <div className="source-options">
          <article className="file-source"><span className="source-symbol" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6M8 14h8M8 17h5"/></svg></span><div><h3>En este equipo</h3><p>Abra su XLSForm o proyecto de Survey123.</p><small>Formatos admitidos: .xlsx y .zip</small></div><input ref={picker} className="desk-file-input" type="file" accept=".xlsx,.zip" aria-label="Importar formulario desde el inicio" disabled={!ready} onChange={openFile}/><button className="primary" disabled={!ready} onClick={() => picker.current?.click()}>Seleccionar archivo</button></article>
          <article className="portal-source"><span className="source-symbol" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18M5 6h14M5 18h14"/></svg></span><div><h3>En mi cuenta de ArcGIS</h3><p>Consulte los formularios de su organización.</p><small>Requiere acceso al portal y sus permisos.</small></div><button className="secondary" disabled={!ready} onClick={() => onNavigate('survey')}>Conectar ArcGIS</button></article>
        </div>
      </section><aside className="home-actions" aria-label="Otras formas de empezar"><article><span className="action-kicker">DESDE CERO</span><h2>Crear una encuesta</h2><p>Empiece con una plantilla base y agregue sus preguntas paso a paso.</p><button className="secondary" aria-label="Crear nueva encuesta" disabled={!ready} onClick={() => onNavigate('designer',{kind:'new'})}>Crear encuesta <span aria-hidden="true">→</span></button></article><article><span className="action-kicker">CON SUS RESPUESTAS</span><h2>Unificar datos</h2><p>Reúna varios archivos en una tabla y revise sus columnas antes de continuar.</p><button className="secondary" disabled={!ready} onClick={() => onNavigate('workflow')}>Elegir archivos <span aria-hidden="true">→</span></button></article></aside></div>
      <details className="home-path-disclosure"><summary>¿Es su primera encuesta? Consulte los tres pasos</summary><section className="home-path" aria-label="Cómo adaptar su encuesta"><div><span>1</span><p><strong>Abra el original</strong>Archivo local o ArcGIS</p></div><div><span>2</span><p><strong>Adapte sus preguntas</strong>Revise cada cambio</p></div><div><span>3</span><p><strong>Prepare y pruebe</strong>Valide en Survey123</p></div><HelpCenter label="Guía paso a paso"/></section></details>
      {!!errors.length && <div className="home-load-error" role="alert"><div><strong>No se pudo consultar todo su trabajo</strong><p>Información pendiente: {errors.join(', ')}. Sus archivos permanecen guardados.</p></div><button className="secondary" onClick={() => setRefresh(value => value + 1)}>Volver a consultar</button></div>}
      <section className="work-list" aria-label="Adaptaciones en curso" aria-busy={loading}>
        <div className="work-list-heading"><h2>Trabajo guardado <span>{loading ? '…' : adaptations.length}</span></h2><label className="project-search"><span className="visually-hidden">Buscar una adaptación</span><input type="search" placeholder="Buscar formulario…" value={query} onChange={e => setQuery(e.target.value)}/></label></div>
        {loading ? <p role="status" className="desk-empty">Consultando los proyectos guardados…</p> : errors.includes('adaptaciones guardadas') ? <p className="desk-empty">No se pudo cargar la lista. Utilice «Volver a consultar».</p> : adaptations.length === 0 ? <div className="desk-empty"><strong>Aún no ha importado un formulario</strong><p>Seleccione un archivo arriba. Su avance aparecerá aquí.</p></div> : filtered.length === 0 ? <div className="desk-empty" role="status"><p>No hay adaptaciones que coincidan con «{query}».</p><button className="text-action" onClick={() => setQuery('')}>Limpiar búsqueda</button></div> : <ul className="form-rows">{filtered.map(a => <li key={a.id}><span className="file-emblem" aria-hidden="true">X</span><div><h3>{a.title}</h3><p>{a.saved_at ? `Guardado el ${new Date(a.saved_at).toLocaleString('es-CO')}` : 'Original importado'}</p></div><span className="row-status">En preparación</span><button className="secondary" aria-label={`Retomar adaptación ${a.id.slice(-8)}`} disabled={!ready} onClick={() => resume(a)}>Continuar <span aria-hidden="true">→</span></button></li>)}</ul>}
        {!!recent?.revision && <div className="draft-row"><div><span>Borrador de encuesta</span><strong>{recent.design.title || 'Sin título'}</strong><p>{next}.</p></div><button className="secondary" disabled={!ready} onClick={() => onNavigate('designer')}>Continuar trabajo</button></div>}
        {library.length > 0 && <details className="saved-library"><summary>Diseños conservados ({library.length})</summary><ul className="form-rows">{library.map(record => <li key={record.id}><div><h3>{record.design.title || 'Sin título'}</h3><p>Prepare otra encuesta a partir de este diseño.</p></div><button className="secondary" disabled={!ready} onClick={() => onNavigate('designer',{kind:'copy',record})}>Adaptar copia de {record.design.title || 'encuesta sin título'}</button></li>)}</ul></details>}
      </section>
      {recent?.warnings?.map((warning,index) => <p role="status" className="inline-guidance" key={index}>{warning}</p>)}
      {fileCount > 0 && <section className="desk-utility" aria-label="Trabajo de unificación"><div><strong>Tiene archivos en preparación</strong><p>Continúe desde la última revisión.</p></div><button className="secondary" disabled={!ready} onClick={() => onNavigate('workflow')}>Retomar trabajo</button></section>}
    </div>
    <div hidden={section !== 'checks'}><p className="desk-panel-intro">Seleccione una versión para comprobar sus respuestas y registrar la revisión institucional.</p><VersionWorkspace onBack={() => setSection('forms')} session={session} request={request} goDesigner={() => onNavigate('designer')} goSurvey={key => onNavigate('survey', key ? {kind:'adaptVersion',key} : undefined)}/><button className="text-action" disabled={!ready} onClick={() => onNavigate('reviews')}>Ver registros pendientes →</button></div>
    <div hidden={section !== 'backup'}>{session && <BackupWorkspace session={session} request={request}/>}<button className="text-action" disabled={!ready} onClick={() => onNavigate('recovery')}>Ver entregas anteriores →</button></div>
    <footer className="desk-footer"><span><i aria-hidden="true"/> Almacenamiento local</span><span>Sus archivos originales se conservan.</span></footer>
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

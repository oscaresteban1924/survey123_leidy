import MetadataOnline from './MetadataOnline'
import GeodatabasePicker from './GeodatabasePicker'
import {useEffect, useState} from 'react'
import TaskProgress from './TaskProgress'
import './metadata.css'
import MetadataGeodatabase from './MetadataGeodatabase'

const statusLabel = {running:'En curso',completed:'Completada',failed:'Requiere atención',interrupted:'Interrumpida'}
const modeLabel = {export:'ArcGIS Pro a Excel',simulate:'Simulación de cambios',apply:'Aplicación de cambios',online_xml:'XML de ArcGIS Online',inspect:'Conexión a geodatabase',xml:'Exportación de XML'}
const API = import.meta.env.VITE_API_BASE || ''

export default function MetadataManager({session,request}) {
  const [catalog,setCatalog]=useState(null),[books,setBooks]=useState([]),[jobs,setJobs]=useState([])
  const [selected,setSelected]=useState(''),[step,setStep]=useState(0),[files,setFiles]=useState([])
  const [gdb,setGdb]=useState(''),[selection,setSelection]=useState(''),[mode,setMode]=useState('simulate')
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[confirmed,setConfirmed]=useState(false)
  const [filter,setFilter]=useState(''),[refresh,setRefresh]=useState(0)
  const [source,setSource]=useState('gdb')
  const base=session ? `/api/sessions/${session.id}/metadata` : ''
  const book=books.find(item=>item.id===selected)
  useEffect(()=>{
    let alive=true
    request('/api/metadata/catalog').then(value=>{if(alive)setCatalog(value)}).catch(e=>{if(alive)setError(e.message)})
    return()=>{alive=false}
  },[request])
  useEffect(()=>{
    if(!base)return
    let alive=true,timer
    const load=async()=>{
      try{
        const data=await request(base)
        if(!alive)return
        setBooks(data.books);setJobs(data.jobs)
        setSelected(value=>value||data.books.at(-1)?.id||'')
      }catch(e){if(alive)setError(e.message)}
      if(alive)timer=setTimeout(load,2500)
    }
    load()
    return()=>{alive=false;clearTimeout(timer)}
  },[base,request,refresh])
  const running=jobs.some(job=>job.status==='running')
  const simulation=[...jobs].reverse().find(job=>job.mode==='simulate'&&job.status==='completed'&&job.book_id===selected&&job.gdb.replaceAll('\\','/').toLowerCase()===gdb.trim().replaceAll('\\','/').toLowerCase()&&job.selection===selection)
  useEffect(()=>setConfirmed(false),[selected,gdb,selection,simulation?.id])
  async function upload(){
    setBusy(true);setError('')
    try{
      const body=new FormData();files.forEach(file=>body.append('files',file))
      const result=await request(base+'/books',{method:'POST',body})
      setBooks(items=>[...items,result]);setSelected(result.id);setStep(1);setRefresh(value=>value+1)
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  async function start(operation){
    setBusy(true);setError('')
    try{
      const result=await request(base+'/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:operation,book_id:selected,gdb,selection,simulation_id:simulation?.id||'',confirm:operation==='apply'&&confirmed})})
      setJobs(items=>[...items,result]);setConfirmed(false);setRefresh(value=>value+1)
    }catch(e){setError(e.message)}finally{setBusy(false)}
  }
  const link=(key,label)=><a className="secondary" href={`${API}/api/metadata/resources/${key}`}>{label}</a>
  return <main className="page metadata-page">
    <header className="metadata-heading"><span className="eyebrow">DOCUMENTACIÓN DE DATOS GEOGRÁFICOS</span><h1>Gestión de metadatos</h1><p>Describa sus capas en Excel y lleve esa información a ArcGIS Pro con una revisión previa de los cambios.</p></header>
    <nav className="metadata-actions" aria-label="Origen de los metadatos"><button className={source==='gdb'?'primary':'secondary'} aria-pressed={source==='gdb'} onClick={()=>setSource('gdb')}>Conectar geodatabase y descargar XML</button><button className={source==='online'?'primary':'secondary'} aria-pressed={source==='online'} onClick={()=>setSource('online')}>ArcGIS Online</button><button className={source==='excel'?'primary':'secondary'} aria-pressed={source==='excel'} onClick={()=>setSource('excel')}>Trabajar con Excel</button></nav>
    <div hidden={source!=='gdb'}><MetadataGeodatabase base={base} request={request} jobs={jobs} available={catalog?.pro_available} onJob={job=>{setJobs(items=>[...items,job]);setRefresh(value=>value+1)}}/></div>
    <div hidden={source!=='online'}><MetadataOnline base={base} request={request} jobs={jobs} active={source==='online'} onJob={job=>{setJobs(items=>[...items,job]);setRefresh(value=>value+1)}}/></div>
    <div hidden={source!=='excel'}>
    <TaskProgress steps={['Prepare el Excel','Revise las capas','Intercambie con ArcGIS Pro']} current={step} allowFuture onSelect={setStep} disabled={busy} label="Progreso de metadatos"/>
    {error&&<div className="metadata-error" role="alert"><strong>No se completó este paso</strong><p>{error}</p><button className="secondary" onClick={()=>{setError('');setRefresh(value=>value+1)}}>Volver a consultar</button></div>}
    {step===0&&<div className="metadata-grid">
      <section className="metadata-card"><span className="eyebrow">EMPIECE AQUÍ</span><h2>Prepare su libro de metadatos</h2><p>Descargue la plantilla V9.1 del paquete suministrado. Se conservan sus hojas, fórmulas, listas y formato.</p><div className="metadata-actions">{link('template','Descargar plantilla Excel')}{link('example','Ver ejemplo diligenciado')}</div><ol className="metadata-instructions"><li><strong>Entrada:</strong> registre el nombre físico, título, propósito y descripción de cada capa.</li><li><strong>Contactos y Perfiles:</strong> complete los responsables y los datos compartidos.</li><li><strong>Lotes y Excepciones:</strong> defina los valores generales y las particularidades de cada capa.</li><li><strong>Campos, Dominios y Extras:</strong> documente atributos, códigos, miniaturas y detalles adicionales.</li></ol><p className="metadata-note">Guarde el libro y cárguelo aquí. Las celdas vacías conservan los metadatos existentes al importar.</p></section>
      <section className="metadata-card"><h2>Revise un Excel diligenciado</h2><p>Seleccione el libro. Si proviene de una exportación, incluya su archivo <strong>.base.json</strong> y sus miniaturas en la misma selección.</p><label className="metadata-upload">Excel y archivos de apoyo<input type="file" multiple accept=".xlsx,.json,.png,.jpg,.jpeg" disabled={busy||!session} onChange={e=>setFiles(Array.from(e.target.files))}/></label>{files.length>0&&<ul>{files.map(file=><li key={file.name}>{file.name}</li>)}</ul>}<button className="primary" disabled={!files.length||busy||!session} onClick={upload}>{busy?'Revisando el libro…':'Cargar y revisar Excel'}</button><hr/><h3>¿Los metadatos ya están en ArcGIS Pro?</h3><p>Extraiga la información existente a una copia nueva de la plantilla.</p><button className="secondary" onClick={()=>{setMode('export');setStep(2)}}>Obtener Excel desde una geodatabase</button></section>
    </div>}
    {step===1&&<section className="metadata-card"><h2>Revise lo que contiene el libro</h2>{books.length===0?<><p>Aún no ha cargado un libro. Empiece descargando la plantilla o seleccione un Excel diligenciado.</p><button className="primary" onClick={()=>setStep(0)}>Preparar el Excel</button></>:<><label>Libro de trabajo<select value={selected} onChange={e=>setSelected(e.target.value)}>{books.map(item=><option key={item.id} value={item.id}>{item.filename} ({item.id.slice(0,6)})</option>)}</select></label>{book&&<><p>{book.layers.length} capas · {book.counts.Contactos} contactos · {book.counts.Campos} campos documentados · {book.counts.Dominios} valores de dominio</p><p className="metadata-note">Esta revisión comprueba la estructura y algunas omisiones. Complete también la ficha y los 44 criterios de revisión; la presencia de datos no acredita su calidad ni la aprobación distrital.</p>{book.empty?<p>La plantilla está vacía. Complete la hoja Entrada para importar, o utilícela como referencia para una exportación.</p>:book.layers.map(layer=><details className="metadata-layer" key={layer.name}><summary>{layer.title||layer.name} <span>{layer.pending.length?`${layer.pending.length} datos básicos pendientes`:'Datos básicos presentes'}</span></summary><p><strong>Nombre físico:</strong> {layer.name}</p><p><strong>Propósito:</strong> {layer.purpose||'Sin diligenciar'}</p><p>{layer.description}</p>{layer.pending.length>0&&<><h3>Complete en el Excel</h3><ul>{layer.pending.map(value=><li key={value}>{value}</li>)}</ul></>}{layer.warnings.map((value,index)=><p key={index}>{value}</p>)}</details>)}<div className="metadata-actions"><button className="secondary" onClick={()=>setStep(0)}>Cargar una versión corregida</button><button className="primary" disabled={!book.layers.length} onClick={()=>{setMode('simulate');setStep(2)}}>Continuar a la simulación</button></div></>}</>}</section>}
    {step===2&&<div className="metadata-grid"><section className="metadata-card"><h2>Intercambie los metadatos</h2><label>¿Qué desea hacer?<select value={mode} disabled={busy||running} onChange={e=>{setMode(e.target.value);setConfirmed(false)}}><option value="simulate">Llevar mi Excel a ArcGIS Pro</option><option value="export">Obtener un Excel desde ArcGIS Pro</option></select></label>{mode==='simulate'&&<label>Libro revisado<select value={selected} disabled={busy||running} onChange={e=>setSelected(e.target.value)}><option value="">Seleccione un libro</option>{books.map(item=><option value={item.id} key={item.id}>{item.filename} ({item.id.slice(0,6)})</option>)}</select></label>}<GeodatabasePicker base={base} request={request} value={gdb} onChange={setGdb} disabled={busy||running} onPicking={setBusy}/><details><summary>Trabajar con una sola capa (opcional)</summary><label>Nombre físico de la capa<input value={selection} disabled={busy||running} onChange={e=>setSelection(e.target.value)} placeholder="dataset/nombre"/></label><p>Déjelo vacío para procesar todas las capas del alcance. Use dataset/nombre si hay nombres repetidos.</p></details><p className="metadata-note">{catalog?.pro_available?'Se encontró el entorno de ArcGIS Pro. La operación comprobará su licencia y el acceso a la geodatabase.':'El intercambio directo requiere ArcGIS Pro. Puede descargar la caja de herramientas y ejecutar el proceso en un equipo con licencia.'}</p><button className="primary" disabled={busy||running||!catalog?.pro_available||!gdb.trim()||(mode==='simulate'&&!book?.layers.length)} onClick={()=>start(mode)}>{running?'Operación en curso…':mode==='export'?'Exportar a un Excel nuevo':'Simular cambios sin guardar'}</button>{mode==='simulate'&&simulation&&<div className="metadata-apply"><h3>La simulación terminó</h3><p>Revise el detalle de la operación antes de continuar. Aplicar cambia los metadatos de las capas y crea respaldos XML; no modifica sus geometrías ni sus registros.</p><label className="metadata-confirm"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>Revisé los cambios y deseo aplicarlos a esta geodatabase.</label><button className="primary" disabled={!confirmed||busy||running} onClick={()=>start('apply')}>Aplicar los cambios revisados</button></div>}</section><aside className="metadata-card"><h2>Cómo se protege su trabajo</h2><ol className="metadata-instructions"><li>La simulación presenta el valor actual y el propuesto.</li><li>Si la geodatabase o los adjuntos cambian, debe volver a simular.</li><li>Cada capa modificada conserva un respaldo XML y se relee después de guardar.</li><li>La descarga incluye resultados, incidencias y expediente de revisión.</li></ol><p>Una operación por lotes puede aplicar unas capas y fallar en otras. Revise cada estado antes de repetir.</p>{link('toolbox','Descargar caja de herramientas completa')}</aside></div>}
    </div>
    {jobs.length>0&&<section className="metadata-card"><h2>Operaciones y resultados</h2>{[...jobs].reverse().map(job=><details className="metadata-layer" key={job.id} open={job.status==='running'}><summary>{modeLabel[job.mode]} <span>{statusLabel[job.status]}</span></summary><p>{job.portal||job.gdb} {job.selection&&`— ${job.selection}`}</p>{job.error&&<p role="alert">{job.error}</p>}{job.status==='running'&&<p role="status">ArcGIS Pro está trabajando. Puede consultar otro módulo y volver aquí.</p>}{job.rows?.length>0&&<div className="metadata-table" tabIndex={0} aria-label="Detalle de cambios"><table><thead><tr>{Object.keys(job.rows[0]).map(key=><th key={key}>{key}</th>)}</tr></thead><tbody>{job.rows.map((row,index)=><tr key={index}>{Object.values(row).map((value,i)=><td key={i}>{value}</td>)}</tr>)}</tbody></table></div>}{job.package_sha256&&<a className="secondary" href={`${API}${base}/jobs/${job.id}/download`}>{['xml','online_xml'].includes(job.mode)?'Descargar XML en ZIP':'Descargar resultados y respaldos'}</a>}</details>)}</section>}
    <details className="metadata-card metadata-reference"><summary>Guía de revisión y 44 criterios del paquete</summary><p>La matriz suministrada referencia DE-GINF-033. Su aplicación requiere revisión temática e institucional.</p><div className="metadata-actions">{link('guide','Instrucciones completas')}{link('coverage','Descargar matriz de criterios')}{link('audit','Alcance y límites de la herramienta')}</div><label>Buscar un criterio<input type="search" value={filter} onChange={e=>setFilter(e.target.value)} placeholder="Por ejemplo: linaje, escala o contactos"/></label><div className="metadata-table" tabIndex={0} aria-label="Criterios de metadatos"><table><thead><tr><th>Criterio</th><th>Exigencia V9.1</th><th>Revisión necesaria</th></tr></thead><tbody>{catalog?.criteria.filter(row=>Object.values(row).join(' ').toLocaleLowerCase('es').includes(filter.toLocaleLowerCase('es'))).map(row=><tr key={row['Fila Verificar']}><td>{row.Criterio}</td><td>{row['Exigencia V9.1']}</td><td>{row['Alcance revisado']}</td></tr>)}</tbody></table></div></details>
  </main>
}

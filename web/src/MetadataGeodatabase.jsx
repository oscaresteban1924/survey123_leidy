import {useState} from 'react'
import GeodatabasePicker from './GeodatabasePicker'

export default function MetadataGeodatabase({base,request,jobs,onJob,available}) {
  const [path,setPath]=useState(''),[connectionId,setConnectionId]=useState(''),[exportId,setExportId]=useState('')
  const [selected,setSelected]=useState([]),[query,setQuery]=useState(''),[pending,setPending]=useState(false),[error,setError]=useState('')
  const [picking,setPicking]=useState(false)
  const connection=jobs.find(job=>job.id===connectionId)
  const result=jobs.find(job=>job.id===exportId)
  const running=pending||picking||jobs.some(job=>job.status==='running')
  const layers=connection?.status==='completed' ? connection.layers||[] : []
  const visible=layers.filter(layer=>`${layer.name} ${layer.title}`.toLocaleLowerCase('es').includes(query.toLocaleLowerCase('es')))
  async function start(mode){
    setPending(true);setError('')
    try{
      const job=await request(base+'/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode,gdb:path,connection_id:connectionId,layers:mode==='xml'?selected:[]})})
      if(mode==='inspect'){setConnectionId(job.id);setSelected([]);setExportId('')}
      else setExportId(job.id)
      onJob(job)
    }catch(e){setError(e.message)}finally{setPending(false)}
  }
  return <section className="metadata-card" aria-label="Conectar geodatabase y descargar XML">
    <span className="eyebrow">DESDE SU GEODATABASE</span><h2>Conecte su geodatabase y descargue los XML</h2>
    <p>Consulte las capas, seleccione las que necesita y descargue una copia de sus metadatos nativos de ArcGIS. No necesita preparar un Excel.</p>
    <GeodatabasePicker base={base} request={request} value={path} disabled={pending||jobs.some(job=>job.status==='running')} onPicking={setPicking} onChange={value=>{setPath(value);setConnectionId('');setExportId('');setSelected([])}}/>
    <button className="primary" disabled={!base||!available||!path.trim()||running} onClick={()=>start('inspect')}>{connection?.status==='running'?'Consultando las capas…':'Conectar geodatabase'}</button>
    {!available&&<p className="metadata-note">Se necesita ArcGIS Pro con licencia en este equipo para leer la geodatabase.</p>}
    {(error||connection?.error)&&<p role="alert" className="metadata-error">{error||connection.error}</p>}
    {connection?.status==='completed'&&<>
      <h3>Seleccione las capas que desea descargar</h3><p role="status">Geodatabase conectada. {layers.length} elementos encontrados.</p>
      <label>Buscar una capa<input type="search" value={query} onChange={e=>setQuery(e.target.value)}/></label>
      <div className="metadata-actions"><button className="secondary" disabled={running||!visible.some(layer=>!layer.error)} onClick={()=>setSelected(items=>[...new Set([...items,...visible.filter(layer=>!layer.error).map(layer=>layer.name)])])}>Seleccionar todas las visibles</button><button className="secondary" disabled={running||!selected.length} onClick={()=>setSelected([])}>Quitar selección</button><span>{selected.length} seleccionadas</span></div>
      {layers.length===0?<p>No se encontraron clases de entidad, tablas o rásteres accesibles en esta geodatabase.</p>:<div className="metadata-layer-picker">{visible.map(layer=><label key={layer.name} className="metadata-confirm"><input type="checkbox" disabled={running||Boolean(layer.error)} checked={selected.includes(layer.name)} onChange={e=>setSelected(items=>e.target.checked?[...items,layer.name]:items.filter(name=>name!==layer.name))}/><span><strong>{layer.title||layer.name}</strong><small>{layer.name}</small><small>{layer.error||(!layer.has_metadata?'Sin metadatos: se registrará la ausencia sin crear un XML vacío.':'Metadatos disponibles')}</small></span></label>)}{visible.length===0&&<p>No hay capas que coincidan con la búsqueda.</p>}</div>}
      <button className="primary" disabled={running||!selected.length} onClick={()=>start('xml')}>{result?.status==='running'?'Preparando los XML…':'Preparar XML seleccionados'}</button>
    </>}
    {result&&result.status!=='running'&&<div className="metadata-export-result" role="status"><h3>{result.status==='completed'?'Exportación terminada':'Revise el resultado de la exportación'}</h3>{result.error&&<p>{result.error}</p>}<p>{result.xml_files?.length||0} archivos XML generados. El ZIP incluye un índice con el nombre de cada capa y el expediente de revisión.</p>{result.package_sha256&&<a className="primary" href={`${import.meta.env.VITE_API_BASE||''}${base}/jobs/${result.id}/download`}>Descargar XML en ZIP</a>}{result.rows?.filter(row=>row.Estado!=='XML exportado').map((row,index)=><p key={index}>{row.Capa}: {row.Estado}. {row['Campo o detalle']}</p>)}</div>}
  </section>
}

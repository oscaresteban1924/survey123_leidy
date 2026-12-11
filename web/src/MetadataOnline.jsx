import {useEffect,useState} from 'react'

export default function MetadataOnline({base,request,jobs,onJob,active}) {
  const [account,setAccount]=useState(null),[auth,setAuth]=useState({portal:'https://www.arcgis.com',username:'',password:'',profile:''})
  const [method,setMethod]=useState('credentials'),[busy,setBusy]=useState(false),[error,setError]=useState('')
  const [text,setText]=useState(''),[scope,setScope]=useState('mine'),[items,setItems]=useState([]),[selected,setSelected]=useState({})
  const [page,setPage]=useState({total:0,next_start:-1}),[searched,setSearched]=useState(false),[exportId,setExportId]=useState('')
  const running=jobs.some(job=>job.status==='running')
  const result=jobs.find(job=>job.id===exportId)
  const count=Object.keys(selected).length
  const url=base+'/online'
  const reset=()=>{setItems([]);setSelected({});setPage({total:0,next_start:-1});setSearched(false);setExportId('')}
  useEffect(()=>{
    if(!active||!base)return
    let alive=true
    request(url).then(data=>{if(alive){setAccount(old=>{if(old?.connection_id&&old.connection_id!==data.connection_id)reset();return data})}}).catch(e=>{if(alive)setError(e.message)})
    return()=>{alive=false}
  },[base,active])
  async function perform(action){setBusy(true);setError('');try{await action()}catch(e){setError(e.message)}finally{setBusy(false)}}
  async function search(start=1,connection){
    const data=await request(url+'/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,scope,start})})
    if(connection&&data.connection_id!==connection)throw new Error('La cuenta cambió. Vuelva a consultar el contenido.')
    setItems(previous=>start===1?data.items:[...new Map([...previous,...data.items].map(item=>[item.id,item])).values()])
    setPage(data);setSearched(true)
  }
  function connect(reuse=false){
    const body=reuse?{reuse:true}:method==='profile'?{portal:auth.portal,profile:auth.profile}:{portal:auth.portal,username:auth.username,password:auth.password}
    setAuth(value=>({...value,password:''}));reset();setAccount(null)
    perform(async()=>{
      const data=await request(url+'/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
      setAccount(data)
      await search(1,data.connection_id)
    })
  }
  function exportSelected(){perform(async()=>{
    const job=await request(url+'/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({connection_id:account.connection_id,item_ids:Object.keys(selected)})})
    setExportId(job.id);onJob(job)
  })}
  return <section className="metadata-card" aria-label="Metadatos de ArcGIS Online">
    <span className="eyebrow">DESDE SU ORGANIZACIÓN</span><h2>Conecte ArcGIS Online y descargue los metadatos</h2>
    <p>Seleccione capas, servicios u otros elementos del portal. Se descargan sus XML disponibles sin modificar los datos ni requerir ArcGIS Pro.</p>
    {!account?.connected?<>
      {account?.can_reuse&&<div className="metadata-note"><p>Ya hay una cuenta de ArcGIS conectada en la aplicación.</p><button className="primary" disabled={busy||running} onClick={()=>connect(true)}>Usar la conexión actual de ArcGIS</button></div>}
      <label>Forma de conexión a ArcGIS Online<select value={method} disabled={busy||running} onChange={e=>{setMethod(e.target.value);setAuth(value=>({...value,password:''}))}}><option value="credentials">Usuario y contraseña</option><option value="profile">Perfil guardado en este equipo</option></select></label>
      <div className="metadata-grid"><label>Portal de ArcGIS Online<input type="url" value={auth.portal} disabled={busy||running} onChange={e=>setAuth({...auth,portal:e.target.value})}/></label>{method==='credentials'?<><label>Usuario para metadatos Online<input autoComplete="username" value={auth.username} disabled={busy||running} onChange={e=>setAuth({...auth,username:e.target.value})}/></label><label>Contraseña para metadatos Online<input type="password" autoComplete="current-password" value={auth.password} disabled={busy||running} onChange={e=>setAuth({...auth,password:e.target.value})}/></label></>:<label>Nombre del perfil guardado<input value={auth.profile} disabled={busy||running} onChange={e=>setAuth({...auth,profile:e.target.value})}/></label>}</div>
      <p>Use el portal de su organización o www.arcgis.com. Si su cuenta requiere autenticación corporativa o multifactor, utilice un perfil configurado previamente. La contraseña se retira de la pantalla al conectar.</p>
      <button className="primary" disabled={!base||busy||running||(method==='profile'?!auth.profile.trim():!auth.username.trim()||!auth.password)} onClick={()=>connect()}>{busy?'Conectando…':'Conectar ArcGIS Online'}</button>
    </>:<>
      <div className="metadata-actions"><p>Conectado como <strong>{account.user}</strong><br/>{account.portal}</p><button className="secondary" disabled={busy||running} onClick={()=>perform(async()=>{setAccount(await request(url+'/disconnect',{method:'POST'}));reset()})}>Cambiar cuenta</button></div>
      <h3>Busque y seleccione los elementos</h3>
      <div className="metadata-grid"><label>Contenido del portal<select value={scope} disabled={busy||running} onChange={e=>{setScope(e.target.value);setItems([]);setSearched(false);setPage({total:0,next_start:-1})}}><option value="mine">Mis elementos</option><option value="organization">Elementos accesibles de mi organización</option></select></label><label>Buscar por título o ID<input type="search" value={text} disabled={busy||running} onChange={e=>{setText(e.target.value);setItems([]);setSearched(false);setPage({total:0,next_start:-1})}} onKeyDown={e=>{if(e.key==='Enter'&&!busy&&!running)perform(()=>search())}}/></label></div>
      <button className="secondary" disabled={busy||running} onClick={()=>perform(()=>search())}>{busy?'Consultando…':'Buscar en ArcGIS Online'}</button>
      {searched&&<p role="status">{items.length} elementos cargados de {page.total} resultados.</p>}
      <div className="metadata-actions"><button className="secondary" disabled={busy||running||!items.length} onClick={()=>setSelected(previous=>Object.fromEntries(Object.entries({...previous,...Object.fromEntries(items.map(item=>[item.id,item]))}).slice(0,100)))}>Seleccionar resultados cargados</button><button className="secondary" disabled={busy||running||!count} onClick={()=>setSelected({})}>Limpiar selección Online</button><span>{count} seleccionados de un máximo de 100 por descarga</span></div>
      <p className="metadata-note">La selección se conserva al buscar otros elementos. Se comprobará la disponibilidad del XML al descargar. El metadato corresponde al elemento completo; no se duplica como metadato independiente de sus subcapas.</p>
      <div className="metadata-layer-picker">{items.map(item=><label className="metadata-confirm" key={item.id}><input type="checkbox" checked={Boolean(selected[item.id])} disabled={busy||running||(!selected[item.id]&&count>=100)} onChange={e=>setSelected(previous=>{const next={...previous};if(e.target.checked)next[item.id]=item;else delete next[item.id];return next})}/><span><strong>{item.title}</strong><small>{item.type} — {item.owner}</small><small>{item.id}</small></span></label>)}</div>
      {searched&&!items.length&&<p>No se encontraron elementos. Pruebe otra búsqueda o revise el alcance y los permisos.</p>}
      {page.next_start>0&&<button className="secondary" disabled={busy||running} onClick={()=>perform(()=>search(page.next_start))}>Cargar más resultados</button>}
      {count>0&&<details><summary>Ver los {count} elementos seleccionados</summary><ul>{Object.values(selected).map(item=><li key={item.id}>{item.title}</li>)}</ul></details>}
      <div className="metadata-actions"><button className="primary" disabled={busy||running||!count} onClick={exportSelected}>Preparar XML de ArcGIS Online</button></div>
    </>}
    {error&&<p role="alert" className="metadata-error">{error}</p>}
    {result&&<div className="metadata-export-result" role="status"><h3>{result.status==='running'?'Consultando los metadatos':result.status==='completed'?'Consulta terminada':'Revise los resultados'}</h3><p>{result.processed||0} de {result.total} elementos revisados. {result.xml_files?.length||0} XML obtenidos.</p>{result.error&&<p>{result.error}</p>}{result.package_sha256&&<a className="primary" href={`${import.meta.env.VITE_API_BASE||''}${base}/jobs/${result.id}/download`}>Descargar XML de ArcGIS Online</a>}{result.rows?.filter(row=>row.Estado!=='XML exportado').map(row=><p key={row.ID}>{row.Elemento}: {row.Estado}. {row.Detalle}</p>)}</div>}
  </section>
}

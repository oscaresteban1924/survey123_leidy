import {useEffect, useState} from 'react'
import './survey-import.css'

export default function SurveyImport({session, busy, setBusy, request, onImported}) {
  const [open,setOpen]=useState(false), [user,setUser]=useState(''), [surveys,setSurveys]=useState([])
  const [selected,setSelected]=useState([]), [search,setSearch]=useState(''), [error,setError]=useState(''), [result,setResult]=useState(null)
  const [progress,setProgress]=useState('')
  const [mode,setMode]=useState('credentials'), [auth,setAuth]=useState({portal:'https://www.arcgis.com',username:'',password:'',profile:''})
  const base=`/api/sessions/${session?.id}/arcgis`
  useEffect(()=>{setUser('');setSurveys([]);setSelected([]);setResult(null);setError('');setAuth(a=>({...a,password:''}))},[session?.id])
  useEffect(()=>{const added=new Set((session?.files||[]).map(f=>f.survey_source?.survey_id));setSelected(ids=>ids.filter(id=>!added.has(id)))},[session?.files])
  useEffect(()=>{if(!open||!session)return;let active=true;request(base).then(data=>{if(active){setUser(data.user||'');setSurveys(data.surveys||[])}}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[open,session?.id])
  const perform=async action=>{setBusy(true);setError('');try{await action()}catch(e){setError(e.message)}finally{setBusy(false);setProgress('')}}
  const connect=()=>{const body=mode==='profile'?{portal:auth.portal,profile:auth.profile}:{portal:auth.portal,username:auth.username,password:auth.password};setAuth(a=>({...a,password:''}));setUser('');setSurveys([]);setSelected([]);perform(async()=>{const data=await request(base+'/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});setUser(data.user);setSurveys(data.surveys)})}
  const importSelected=()=>perform(async()=>{
    setResult(null)
    const ids=selected.filter(id=>!imported.has(id))
    let completed={sources:[],records:0}
    for(let offset=0;offset<ids.length;offset+=10){
      const batch=ids.slice(offset,offset+10)
      setProgress(`Importando lote ${Math.floor(offset/10)+1} de ${Math.ceil(ids.length/10)}. ${offset} de ${ids.length} formularios importados.`)
      let data
      try{data=await request(base+'/import-responses',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({survey_ids:batch})})}
      catch(issue){try{await onImported()}catch{}throw issue}
      completed={sources:[...completed.sources,...data.sources],records:completed.records+data.records}
      setResult(completed)
      setSelected(current=>current.filter(id=>!batch.includes(id)))
      await onImported()
    }
  })
  const imported=new Set((session?.files||[]).map(f=>f.survey_source?.survey_id))
  const visible=surveys.filter(s=>`${s.title} ${s.owner}`.toLocaleLowerCase().includes(search.toLocaleLowerCase()))
  const eligible=visible.filter(s=>!imported.has(s.id)).map(s=>s.id)
  const allVisibleSelected=eligible.length>0&&eligible.every(id=>selected.includes(id))
  return <section className="survey-import" aria-label="Importar respuestas de Survey123">
    <div className="survey-import-heading"><div><h3>Traer respuestas de Survey123</h3><p>Seleccione sus formularios y agréguelos a esta unificación, junto con los archivos de su equipo.</p></div><button className="secondary" disabled={busy||!session} aria-expanded={open} onClick={()=>{setOpen(!open);setAuth(a=>({...a,password:''}))}}>{open?'Cerrar selección':'Seleccionar formularios de Survey123'}</button></div>
    {open&&<div className="survey-import-body">
      <p>Se crea una copia local de las respuestas. Los formularios y sus datos en ArcGIS permanecen intactos. Cada tabla de repeticiones se agrega como archivo separado. Sus vínculos y ubicación deben revisarse antes de unificar. Los adjuntos no se descargan.</p>
      {!user?<><h4>1. Conecte la cuenta que administra sus formularios</h4><label className="wizard-field"><span>Forma de conexión</span><select disabled={busy} value={mode} onChange={e=>{setMode(e.target.value);setAuth(a=>({...a,password:''}))}}><option value="credentials">Usuario y contraseña</option><option value="profile">Perfil guardado en este equipo</option></select></label><div className="survey-import-fields"><label className="wizard-field"><span>Portal de ArcGIS</span><input type="url" disabled={busy} value={auth.portal} onChange={e=>setAuth({...auth,portal:e.target.value})}/></label>{mode==='credentials'?<><label className="wizard-field"><span>Usuario de ArcGIS para importar</span><input autoComplete="username" disabled={busy} value={auth.username} onChange={e=>setAuth({...auth,username:e.target.value})}/></label><label className="wizard-field"><span>Contraseña de ArcGIS para importar</span><input type="password" autoComplete="current-password" disabled={busy} value={auth.password} onChange={e=>setAuth({...auth,password:e.target.value})}/></label></>:<label className="wizard-field"><span>Perfil de ArcGIS para importar</span><input disabled={busy} value={auth.profile} onChange={e=>setAuth({...auth,profile:e.target.value})}/></label>}</div><button className="primary" disabled={busy||(mode==='profile'?!auth.profile.trim():!auth.username.trim()||!auth.password)} onClick={connect}>Conectar y buscar formularios</button></>:<><div className="survey-import-account"><p>Conectado como <strong>{user}</strong></p><button className="secondary" disabled={busy} onClick={()=>{setUser('');setSelected([])}}>Cambiar cuenta o actualizar lista</button></div><h4>2. Seleccione las encuestas que desea unificar</h4><label className="wizard-field"><span>Buscar formulario para unificar</span><input type="search" value={search} onChange={e=>setSearch(e.target.value)}/></label><p>Seleccione varios formularios o todos los resultados. Se importan automáticamente en lotes de hasta 10; cada formulario puede generar varios archivos.</p><div className="survey-import-selection"><div className="survey-import-selection-actions"><button className="secondary" disabled={busy||!eligible.length||allVisibleSelected} onClick={()=>setSelected(current=>[...new Set([...current,...eligible])])}>{search.trim()?'Seleccionar resultados':'Seleccionar todos'}</button><button className="secondary" disabled={busy||!eligible.some(id=>selected.includes(id))} onClick={()=>setSelected(current=>current.filter(id=>!eligible.includes(id)))}>Deseleccionar resultados</button><button className="secondary" disabled={busy||!selected.length} onClick={()=>setSelected([])}>Limpiar selección</button></div><p role="status">{selected.length} seleccionados · {visible.length} visibles · {eligible.length} disponibles en esta búsqueda</p><small>La selección se conserva al buscar otros formularios. Los ya agregados no se seleccionan de nuevo.</small></div><div className="survey-import-list">{visible.map(s=><label key={s.id} className="survey-import-option"><input type="checkbox" checked={selected.includes(s.id)} disabled={busy||imported.has(s.id)} onChange={e=>setSelected(prev=>e.target.checked?[...prev,s.id]:prev.filter(id=>id!==s.id))}/><span><strong>{s.title}</strong><small>{s.owner}{imported.has(s.id)?' · Ya agregado':''}</small></span></label>)}</div>{!visible.length&&<p role="status">{surveys.length?'No hay formularios que coincidan con la búsqueda.':'No se encontraron formularios de esta cuenta. Compruebe el portal y los permisos.'}</p>}<button className="primary" disabled={busy||!selected.length} onClick={importSelected}>{busy?'Consultando ArcGIS…':`Agregar respuestas de ${selected.length} formulario${selected.length===1?'':'s'}`}</button></>}
      {progress&&<p role="status">{progress}</p>}
      {error&&<div role="alert" className="upload-issue"><p>{error}</p>{result&&<p>Los formularios importados se conservaron. La selección mantiene los pendientes; puede volver a intentar o ajustar la selección.</p>}</div>}
      {result&&<div role="status" className="survey-import-result"><strong>{result.sources.length} formulario{result.sources.length===1?'':'s'} agregado{result.sources.length===1?'':'s'} · {result.records} registro{result.records===1?'':'s'}</strong><p>Continúe con «Revisar columnas». Verifique los identificadores y los vínculos de las repeticiones antes de generar la entrega.</p></div>}
    </div>}
  </section>
}

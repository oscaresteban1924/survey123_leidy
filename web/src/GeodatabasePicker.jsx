import {useState} from 'react'

export default function GeodatabasePicker({base,request,value,onChange,disabled=false,onPicking}) {
  const [kind,setKind]=useState('gdb'),[picking,setPicking]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('')
  async function browse(){
    setPicking(true);onPicking?.(true);setError('');setNotice('')
    try{
      const result=await request(base+'/pick-geodatabase',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind,current:value})})
      if(result.cancelled)setNotice(value?'Selección cancelada. Se conserva la geodatabase anterior.':'Selección cancelada. No se eligió una geodatabase.')
      else {onChange(result.path);setNotice('Geodatabase seleccionada. Puede continuar con la conexión.')}
    }catch(e){setError(e.message)}finally{setPicking(false);onPicking?.(false)}
  }
  return <div className="geodatabase-picker">
    <div className="geodatabase-picker-controls"><label>Tipo de geodatabase<select value={kind} disabled={disabled||picking} onChange={e=>setKind(e.target.value)}><option value="gdb">Carpeta de geodatabase (.gdb)</option><option value="sde">Conexión corporativa (.sde)</option></select></label><button type="button" className="primary" disabled={!base||disabled||picking} onClick={browse}>{picking?'Explorador abierto…':value?'Cambiar geodatabase':'Buscar geodatabase'}</button></div>
    <p>Elija la {kind==='gdb'?'carpeta .gdb':'conexión .sde'} desde el Explorador del equipo donde está abierta la aplicación.</p>
    {picking&&<p role="status" className="metadata-note">Seleccione la geodatabase en la ventana de Windows. Puede cancelar para regresar sin cambios.</p>}
    {error&&<p role="alert" className="metadata-error">{error}</p>}
    {!picking&&notice&&<p role="status">{notice}</p>}
    {value&&<p className="geodatabase-selected"><strong>Geodatabase seleccionada</strong><span>{value}</span></p>}
    <details><summary>Introducir una ruta manualmente (opcional)</summary><label>Ruta de la geodatabase<input value={value} disabled={disabled||picking} onChange={e=>onChange(e.target.value)} placeholder="C:\SIG\Proyecto.gdb"/></label></details>
  </div>
}

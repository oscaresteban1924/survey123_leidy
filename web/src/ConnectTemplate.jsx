import {useState} from 'react'

export default function ConnectTemplate({base,request,draft,busy,perform}) {
 const [expanded,setExpanded]=useState(false),[result,setResult]=useState(null),[opened,setOpened]=useState(null)
 const [project,setProject]=useState({title:'',purpose:'',author:'',accuracy:'',accuracy_reason:'',manzana:true,manzana_reason:''})
 const change=(key,value)=>{setProject(p=>({...p,[key]:value}));setResult(null);setOpened(null)}
 const create=()=>perform(async()=>{
  const response=await request(`${base.replace('/designer','')}/connect-template`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...project,accuracy:project.accuracy===''?null:Number(project.accuracy),capture_target:'FIELD'})})
  setResult(response);setOpened(null)
 })
 return <section className="standard-start" aria-label="Preforma para Survey123 Connect">
 <h2>Crear una plantilla para editar en Survey123</h2><p>Genere un XLSForm real con ubicación, códigos territoriales, controles y un bloque para sus preguntas. Continúe el diseño en Survey123 Connect.</p>
 {!expanded?<button type="button" className="primary" onClick={()=>{setProject(p=>({...p,title:draft.title,purpose:draft.purpose,author:draft.author,accuracy:draft.accuracy??'',accuracy_reason:draft.accuracy_reason,manzana:draft.manzana,manzana_reason:draft.manzana_reason}));setExpanded(true)}}>Crear encuesta en Survey123</button>:<>
 <p>Antes de preparar la plantilla, indique los datos del proyecto. Estos parámetros se aplican al XLSForm; no son preguntas para el encuestado.</p>
 <div className="wizard-form">{[['title','Nombre de la nueva encuesta'],['purpose','Propósito del formulario'],['author','Responsable de la plantilla'],['accuracy','Precisión GPS requerida (metros)'],['accuracy_reason','Justificación de la precisión']].map(([key,label])=><label key={key}>{label}<input type={key==='accuracy'?'number':'text'} min={key==='accuracy'?0.1:undefined} max={key==='accuracy'?1000:undefined} step={key==='accuracy'?'any':undefined} maxLength={key==='purpose'?1500:key==='accuracy_reason'?1000:120} value={project[key]} onChange={e=>change(key,e.target.value)}/></label>)}</div>
 <label className="wizard-check"><input type="checkbox" checked={project.manzana} onChange={e=>change('manzana',e.target.checked)}/>Incluir manzana catastral</label>
 {!project.manzana&&<label>Motivo para no incluir manzana<input maxLength={500} value={project.manzana_reason} onChange={e=>change('manzana_reason',e.target.value)}/></label>}
 <p>Incluye los catálogos y controles implementados. Requiere revisión del responsable y pruebas en Survey123 antes de utilizarse en producción.</p>
 <button type="button" className="primary" disabled={busy||!project.title.trim()||!project.purpose.trim()||!project.author.trim()||!project.accuracy||!project.accuracy_reason.trim()||(!project.manzana&&!project.manzana_reason.trim())} onClick={create}>Generar preforma con estándares</button>
 {result&&<div role="status"><h3>Preforma lista para editar en Connect</h3><button type="button" className="primary" disabled={busy} onClick={()=>perform(async()=>setOpened(await request(`${base.replace('/designer','')}/connect-template/${result.id}/open`,{method:'POST'})))}>Abrir Connect y carpeta de la preforma</button><p><a href={`${import.meta.env.VITE_API_BASE||''}${base}/${result.id}/download`} download>Descargar preforma completa</a></p><ol><li>En Connect, elija Nueva encuesta → Archivo y seleccione encuesta.xlsx en la carpeta que se abrió.</li><li>Copie media y scripts a la carpeta de la encuesta creada.</li><li>Edite el bloque «Preguntas del proyecto» desde XLSForm. Conserve la base territorial y revise la vista previa.</li></ol><p>La plantilla no se publica automáticamente.</p></div>}
 {opened&&<p role="status">{opened.connect_opened?'Connect iniciado. Seleccione el archivo para crear la encuesta.':'No se encontró Connect en las ubicaciones habituales. Abra Connect manualmente.'} Archivo: <code>{opened.workbook}</code></p>}
 </>}
 </section>
}

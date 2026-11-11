import { useEffect, useState } from 'react'
import './source-review.css'

export default function SourceReview({session, request, busy, setBusy, onRemove}) {
  const [report,setReport]=useState(null), [pending,setPending]=useState(false), [error,setError]=useState('')
  const signature=JSON.stringify((session?.files || []).map(file=>[file.id,file.size]))
  useEffect(()=>{setReport(null);setError('')},[signature,session?.id])
  const [filter,setFilter]=useState('all')
  const inspect=async()=>{setBusy(true);setPending(true);setError('');try{setReport(await request(`/api/sessions/${session.id}/source-review`))}catch(e){setError(e.message)}finally{setPending(false);setBusy(false)}}
  if(!session?.files?.length) return null
  const names=Object.fromEntries((report?.files || []).map(file=>[file.id,file.name]))
  return <section className="source-review" aria-label="Revisión del conjunto de fuentes">
    <div className="source-review-heading"><div><span className="eyebrow">ANTES DE UNIFICAR</span><h3>Conozca sus fuentes y posibles conflictos</h3><p>Revise duplicados, hojas y diferencias de columnas antes de confirmar las correspondencias.</p></div><button className="secondary" disabled={busy||pending} onClick={inspect}>{pending?'Revisando fuentes…':report?'Actualizar revisión de fuentes':'Revisar calidad de las fuentes'}</button></div>
    {error&&<p role="alert">{error}</p>}
    {report&&<><div className="source-review-metrics"><div><strong>{report.total_rows.toLocaleString('es-CO')}</strong><span>registros leídos</span></div><div><strong>{report.schema_count}</strong><span>estructuras de columnas</span></div><div><strong>{report.duplicate_files.length}</strong><span>grupos de archivos idénticos</span></div><div><strong>{report.unreadable}</strong><span>fuentes que no se pudieron leer</span></div></div>
      <p>Los avisos no eliminan registros. Las filas se revisan dentro de cada fuente; compartir un identificador entre encuestas no demuestra que sean duplicadas.</p>
      {report.duplicate_files.map((ids,index)=><div className="source-review-warning" key={index}><strong>Copias idénticas detectadas</strong><p>{ids.map(id=>names[id]).join(' · ')}</p><p>Estos archivos tienen el mismo contenido binario. Manténgalos solo si necesita procesarlos por separado.</p></div>)}
      <details><summary>Comparar las columnas de las fuentes</summary><p>{report.common_columns.length} columnas comparten el mismo nombre en todas las fuentes legibles. La coincidencia del nombre no garantiza que signifiquen lo mismo.</p><div className="source-review-scroll"><table><thead><tr><th>Columna</th><th>Archivos que la contienen</th></tr></thead><tbody>{report.column_coverage.map(item=><tr key={item.column}><td>{item.column}</td><td>{item.file_ids.map(id=>names[id]).join(' · ')}</td></tr>)}</tbody></table></div></details>
      <label className="wizard-field">Mostrar fuentes<select value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">Todas</option><option value="attention">Con avisos o errores</option></select></label>
      {report.files.filter(file=>filter==='all'||!file.ok||file.warnings.length).map(file=><details className="source-review-file" key={file.id}><summary>{file.name} · {file.ok?`${file.rows} registros · ${file.columns.length} columnas`:'No se pudo leer'}{file.warnings.length?' · Revisar avisos':''}</summary>
        {!file.ok?<p role="alert">{file.error}</p>:<><p><strong>Hoja o capa utilizada:</strong> {file.sheet||'Tabla principal'}</p><p><strong>Alcance:</strong> {file.sampled?`Muestra de las primeras ${file.checked_rows} filas. Los conteos de duplicados y vacíos no representan todo el archivo.`:`Todas las ${file.checked_rows} filas.`}</p><ul>{file.warnings.map(warning=><li key={warning}>{warning}</li>)}</ul><p>Identificador sugerido: {file.id_column||'Pendiente'} · Filas sin identificador: {file.missing_ids??'No evaluado'} · Filas con identificador repetido: {file.repeated_ids??'No evaluado'}</p>{file.empty_columns.length>0&&<p>Columnas vacías en las filas revisadas: {file.empty_columns.join(', ')}</p>}<h4>Vista previa del original</h4><p>Hasta 5 filas y 12 columnas. Los textos extensos se abrevian solo en esta vista.</p><div className="source-review-scroll"><table><thead><tr>{file.columns.slice(0,12).map(column=><th key={column}>{column}</th>)}</tr></thead><tbody>{file.preview.map((row,index)=><tr key={index}>{file.columns.slice(0,12).map(column=><td key={column}>{row[column]||'—'}</td>)}</tr>)}</tbody></table></div></>}
        <button className="secondary" disabled={busy||pending} onClick={()=>onRemove(file.id)}>Retirar esta fuente del lote</button>
      </details>)}
      <p className="source-review-footnote">Esta revisión describe las fuentes. La comprobación de correspondencias, coordenadas y estándares se realiza en los pasos siguientes. Use «Unificar en una sola tabla» para sumar registros. «Revisar columnas» mantiene las fuentes separadas. Ninguna opción cruza automáticamente tablas principales y repeticiones.</p>
    </>}
  </section>
}

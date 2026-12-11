const content={
  metadata:['Gestionar metadatos',['Elija una geodatabase, ArcGIS Online o Trabajar con Excel.','Cargue el libro con su base JSON y miniaturas, si existen.','Simule los cambios, revise el detalle y confirme antes de aplicarlos.'],'Un Excel editable, respaldos XML y evidencia del intercambio para revisión.'],
  survey:['Adaptar una encuesta',['Elija el archivo original o conecte su cuenta de ArcGIS.','Modifique preguntas, opciones o condiciones.','Revise los cambios y prepare una copia para probar.'],'Una copia editable y un registro de los cambios.'],
  designer:['Crear una encuesta',['Describa el propósito y la persona responsable.','Organice bloques y preguntas; pruebe la vista previa.','Defina la captura y revise los requisitos antes de preparar.'],'Un formulario para validar en Survey123 y sus archivos de apoyo.'],
  workflow:['Reunir respuestas',['Agregue archivos o respuestas de Survey123.','Elija «Unificar en una sola tabla» para relacionar las columnas.','Revise los datos y genere la entrega.'],'Una tabla con la procedencia de sus filas y el expediente de revisión.'],
  reviews:['Revisar resultados',['Examine cada hallazgo y el dato de origen.','Registre su decisión y justificación.','Guarde las decisiones y siga la aprobación del paquete.'],'Correcciones trazables aplicadas sobre copias nuevas.'],
  recovery:['Retomar una entrega',['Seleccione la entrega o publicación que quiere consultar.','Compruebe su estado antes de continuar.','Descargue los resultados o retome el paso pendiente.'],'Acceso a resultados y operaciones anteriores.'],
  settings:['Configurar el trabajo',['Revise los valores actuales.','Modifique solo los ajustes que necesita su proyecto.','Guarde los cambios; consulte la evidencia si requiere comprobarlos.'],'Configuración de ejecución, reglas y herramientas de auditoría.'],
}
export default function WorkspaceGuide({view}) {
  const item=content[view]
  if(!item)return null
  return <details className="workspace-guide"><summary>Cómo trabajar en este módulo</summary><div><section><h2>{item[0]}</h2><ol>{item[1].map(text=><li key={text}>{text}</li>)}</ol></section><section><h3>Qué obtendrá</h3><p>{item[2]}</p><p>La preparación técnica conserva los controles distritales; la aprobación institucional se documenta por separado.</p></section></div></details>
}

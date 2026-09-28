const entries=[
 ['text','Respuesta escrita','Nombre, comentario o descripción','Aa',{}],
 ['select_one','Sí o no','Dos respuestas listas para usar','✓',{choices:['Sí','No']}],
 ['select_one','Una opción','Elegir una respuesta de una lista','○',{choices:['','']}],
 ['select_multiple','Varias opciones','Marcar todas las que correspondan','☑',{choices:['','']}],
 ['integer','Cantidad','Número de personas o elementos','123',{}],
 ['date','Fecha','Día, mes y año','▦',{}],
 ['image','Fotografía','Tomar o adjuntar una imagen','▧',{}],
 ['text','Descripción larga','Respuesta de varias líneas','¶',{appearance:'multiline'}],
]
export default function QuestionPalette({onAdd,onMore,disabled}){
 return <section className="question-palette" aria-label="Agregar una pregunta"><div><strong>¿Cómo quiere que respondan?</strong><span>Elija una opción y escriba la pregunta directamente en la encuesta.</span></div><div className="question-palette-grid">{entries.map(([kind,label,hint,icon,patch])=><button type="button" key={label} disabled={disabled} onClick={()=>onAdd(kind,patch)}><span aria-hidden="true">{icon}</span><span><strong>{label}</strong><small>{hint}</small></span></button>)}</div><button type="button" className="palette-more" onClick={onMore}>Ver todos los tipos de pregunta</button></section>
}

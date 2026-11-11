/** One accessible progress pattern for creation, adaptation and data delivery. */
export default function TaskProgress({steps, current, label, onSelect, disabled=false, allowFuture=false, className='wizard-stages', actionLabel}) {
  return <nav className="task-progress" aria-label={label}>
    <div className="task-progress-caption"><span>Paso {current + 1} de {steps.length}</span><strong>{steps[current]?.label ?? steps[current]}</strong></div>
    <ol className={`${className} task-progress-list`} aria-label={label}>
      {steps.map((item,index)=>{
        const title=item.label ?? item
        const content=<><span aria-hidden="true">{index+1}</span><b>{title}</b></>
        return <li key={item.id ?? title} className={index<=current?'reached':''} aria-current={current===index?'step':undefined} data-complete={index<current}>
          {onSelect ? <button type="button" disabled={disabled || (!allowFuture && index>current)} aria-label={actionLabel?.(title,index) ?? `Ir a: ${title}`} onClick={()=>onSelect(item.id ?? index)}>{content}</button> : <div>{content}</div>}
        </li>
      })}
    </ol>
  </nav>
}

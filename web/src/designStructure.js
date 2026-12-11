export function modulePath(id,modules) {
 const path=[]
 while(id) {
  const module=modules.find(m=>m.id===id)
  if(!module||path.includes(id)||path.length>=6) throw Error('Revise el contenedor: no se permiten ciclos ni más de seis niveles.')
  path.unshift(id);id=module.parent||''
 }
 return path
}
export function orderedModules(modules) {
 if(new Set(modules.map(m=>m.id)).size!==modules.length)throw Error('Los identificadores de módulo deben ser únicos.')
 modules.forEach(m=>modulePath(m.id,modules))
 const walk=parent=>modules.filter(m=>(m.parent||'')===parent).flatMap(m=>[m,...walk(m.id)])
 return walk('')
}
export function organizeQuestions(questions,modules) {
 return ['',...orderedModules(modules).map(m=>m.id)].flatMap(id=>questions.filter(q=>(q.module||'')===id))
}
export function repeatScope(id,modules) {
 return modulePath(id,modules).reverse().find(id=>modules.find(m=>m.id===id)?.kind==='repeat')||''
}
export function optionEntries(q,answers) {
 return (q.choices||[]).map((label,index)=>[index,label]).filter(([index])=>!q.filter_by||String(q.choice_parents?.[index])===answers[q.filter_by])
}
export function localizeDraft(draft,language) {
 const translate=item=>{
  const translated=item.translations?.[language]||{}
  const result={...item}
  for(const field of ['label','hint','guidance_hint','required_message','constraint_message'])if(translated[field])result[field]=translated[field]
  if(item.choices)result.choices=item.choices.map((label,i)=>translated.choices?.[i]||label)
  return result
 }
 return {...draft,questions:draft.questions.map(translate),modules:(draft.modules||[]).map(translate)}
}
export function sanitizeAnswers(draft,values) {
 const modules=draft.modules||[]
 const sanitize=(scope,record,ancestors)=>{
  const next={...record}
  const questions=draft.questions.filter(q=>repeatScope(q.module||'',modules)===scope)
  for(const q of questions) {
   const context={...ancestors,...next}
   if(q.show_if&&context[q.show_if]!==String(q.show_value)){delete next[q.id];continue}
   if(q.filter_by&&next[q.id]!==undefined){
    const allowed=new Set(optionEntries(q,context).map(([index])=>String(index+1)))
    if(Array.isArray(next[q.id]))next[q.id]=next[q.id].filter(value=>allowed.has(value))
    else if(!allowed.has(next[q.id]))delete next[q.id]
   }
  }
  for(const module of modules.filter(m=>m.kind==='repeat'&&repeatScope(m.parent||'',modules)===scope))
   if(Array.isArray(next[module.id])) next[module.id]=next[module.id].map(child=>sanitize(module.id,child,{...ancestors,...next}))
  return next
 }
 try{return sanitize('',values,{})}catch{return {}}
}

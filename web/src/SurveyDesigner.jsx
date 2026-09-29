import {DesignSettings, ExtendedQuestion, NestedModule} from './DesignExtensions'
import {organizeQuestions, orderedModules, sanitizeAnswers} from './designStructure'
import {kinds, hiddenKinds, choiceKinds, ElementCatalog, ConnectProperties, RepeatProperties, QuestionCaptureOptions} from './ConnectControls'
import SurveyPreview from './SurveyPreview'
import { dependencyIssue, visibleQuestionIds } from './designValidation'
import HelpCenter from './HelpCenter'
import VersionWorkspace from './VersionWorkspace'
import { cloneElement, useId, useEffect, useRef, useState } from 'react'
import './designer.css'
import './designer-workspace.css'
import DesignEvidence from './DesignEvidence'
import ChoiceEditor from './ChoiceEditor'
import QuestionPalette from './QuestionPalette'
import './question-canvas.css'
import QuestionAssistant from './QuestionAssistant'

const steps = [{id:0,label:'Describir la encuesta'},{id:2,label:'Crear preguntas'},{id:1,label:'Definir dónde responder'},{id:3,label:'Revisar y preparar'}]
const stepOrder = steps.map(s=>s.id)
const question = (patch = {}) => ({ id: `q_${crypto.randomUUID().replaceAll('-', '').slice(0, 12)}`, label: '', kind: 'text', hint: '', required: true, choices: [], minimum: null, maximum: null, min_length:null,max_length:null,min_selections:null,max_selections:null,constraint_message:'', show_if: '', show_value: null, ...patch })
const templates = {
  visita: { name: 'Visita de campo', questions: [{ label: '¿Qué observó durante la visita?', kind: 'text' }, { label: '¿Requiere seguimiento?', kind: 'select_one', choices: ['Sí', 'No'] }, { label: 'Fotografía de la visita', kind: 'image', required: false }] },
  inventario: { name: 'Inventario de elementos', questions: [{ label: 'Nombre del elemento' }, { label: 'Estado del elemento', kind: 'select_one', choices: ['Bueno', 'Regular', 'Malo'] }, { label: 'Cantidad', kind: 'integer', minimum: 1 }] },
}
function Field({ label, hint, children }) { const id = useId(); return <div className="wizard-field"><label htmlFor={id}>{label}</label>{cloneElement(children, { id, "aria-describedby": hint ? `${id}-hint` : undefined })}{hint && <small id={`${id}-hint`}>{hint}</small>}</div> }

export default function SurveyDesigner({ entry, session, request, busy, setBusy, notify, goWorkflow }) {
  const [draft, setDraft] = useState(null), [revision, setRevision] = useState(0)
  const [step, setStep] = useState(0), [dirty, setDirty] = useState(false), [error, setError] = useState('')
  const [assessment, setAssessment] = useState(null), [bundle, setBundle] = useState(null), [answers, setAnswers] = useState({})
  const [recoveryWarnings, setRecoveryWarnings] = useState([])
  const [deleted, setDeleted] = useState(null), [preview, setPreview] = useState(false)
  const [previewChecked,setPreviewChecked] = useState(false)
  const [targetModule,setTargetModule] = useState('')
  const [activeQuestion, setActiveQuestion] = useState('')
  const [showPassed, setShowPassed] = useState(false)
  const [advanced, setAdvanced] = useState(false)
  const [assistantOpen,setAssistantOpen] = useState(false)
  const [attempted,setAttempted] = useState(false)
  const [paletteOpen,setPaletteOpen] = useState(false)
  const [composerDismissed,setComposerDismissed] = useState(false)
  const catalog = useRef(null)
  const heading = useRef(null)
  const draftRef = useRef(null), revisionRef = useRef(0), savingRef = useRef(null)
  const [saving, setSaving] = useState(false), [saveError, setSaveError] = useState(''), [versions, setVersions] = useState(null), [library, setLibrary] = useState(null)
  draftRef.current = draft
  revisionRef.current = revision
  const base = `/api/sessions/${session?.id}/designer`
  const load = async () => {
    try { const saved = await request(base); setRecoveryWarnings(saved.warnings || []); setDeleted(null); setPreviewChecked(false); setDraft(saved.design); setRevision(saved.revision); revisionRef.current = saved.revision; setDirty(false); setSaveError(''); setError(''); setAssessment(saved.bundle?.assessment || null); setBundle(saved.bundle || null); if (saved.bundle) setStep(3) }
    catch (e) { setError(e.message) }
  }
  useEffect(() => { if (session) load() }, [session?.id])
  useEffect(() => { setAttempted(false); heading.current?.focus(); window.scrollTo(0, 0) }, [step])
  useEffect(() => {
    const warn = e => { if (dirty) { e.preventDefault(); e.returnValue = '' } }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  const edit = patch => { setDraft(d => ({ ...d, ...patch })); setDirty(true); setPreviewChecked(false); setAssessment(null); setBundle(null); setError(''); setAnswers({}) }
  const organize = organizeQuestions
  const applyStructure = (questions, modules) => {
    let ordered; try {ordered=organize(questions, modules);modules=orderedModules(modules)} catch(e){setError(e.message);return false}
    const invalid=dependencyIssue(ordered)
    if(invalid){setError(`No se puede reorganizar: «${invalid.label || 'Pregunta sin título'}» debe estar después de la pregunta de su condición.`);return false}
    edit({questions:ordered,modules}); return true
  }
  const addElement = (kind, appearance='', content={}) => {
    const module=(draft.modules || []).some(m=>m.id===targetModule) ? targetModule : ''
    const item=question({kind,appearance,module,required:kind!=='note'&&!hiddenKinds.includes(kind), ...(kind==='range'?{minimum:0,maximum:10,range_step:1}:{}),...content})
    if(applyStructure([...draft.questions,item],draft.modules || [])) { setActiveQuestion(item.id); requestAnimationFrame(()=>{const card=document.getElementById(item.id);card?.focus({preventScroll:true});card?.scrollIntoView({block:'center',behavior:'smooth'})}) }
  }
  const insertQuestion = (kind,patch={}) => {
    addElement(kind,patch.appearance||'',patch);setPaletteOpen(false)
    requestAnimationFrame(()=>{const input=document.querySelector('.question-card.is-selected .question-title input');input?.focus();input?.scrollIntoView({block:'center'})})
  }
  const editQuestion = (id,patch) => edit({questions:draft.questions.map(q=>{
    if(q.id===id)return {...q,...patch}
    if('choices' in patch || 'kind' in patch)return {...q,...(q.show_if===id?{show_value:null}:{}),...(q.filter_by===id?{choice_parents:q.choices.map(()=>0)}:{})}
    return q
  })})
  const json = body => ({ headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const perform = async action => {
    setBusy(true); setError('')
    try { await action() } catch (e) { setError(typeof e.message === 'string' ? e.message : 'Revise los datos e intente nuevamente.') }
    finally { setBusy(false) }
  }
  const save = async () => {
    if (savingRef.current) await savingRef.current
    const snapshot = draftRef.current
    setSaving(true)
    const operation = request(`${base}?revision=${revisionRef.current}`, { method: 'PUT', ...json(snapshot) })
    savingRef.current = operation
    try {
      const saved = await operation
      revisionRef.current = saved.revision; setRevision(saved.revision)
      if (JSON.stringify(draftRef.current) === JSON.stringify(snapshot)) setDirty(false)
      setSaveError('')
    } catch (e) { setSaveError(e.message); throw e }
    finally { if (savingRef.current === operation) savingRef.current = null; setSaving(false) }
  }
  useEffect(() => {
    if (!dirty || busy || saving || saveError) return
    const timer = setTimeout(() => { save().catch(() => {}) }, 1200)
    return () => clearTimeout(timer)
  }, [draft, dirty, busy, saving, saveError])
  const restore = record => perform(async () => {
    await save()
    const saved = await request(`${base}?revision=${revisionRef.current}`, { method: 'PUT', ...json(record.design) })
    setDraft(saved.design); draftRef.current = saved.design; setRevision(saved.revision); revisionRef.current = saved.revision
    setDirty(false); setVersions(null); setDeleted(null); setBundle(null); setAssessment(null); setAnswers({}); setStep(0)
    notify('Versión recuperada. La versión anterior permanece en el historial.', 'success')
  })
  const handledEntry = useRef(null)
  useEffect(() => {
    if (!entry || !draft || handledEntry.current === entry.token) return
    handledEntry.current = entry.token
    restore(entry.kind === 'copy' ? entry.record : {design:{}})
  }, [entry, draft])
  const exportDesign = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(draft, null, 2)], { type: 'application/json' }))
    const link = document.createElement('a'); link.href = url; link.download = 'diseno.json'; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  const importDesign = event => {
    const file = event.target.files?.[0]; event.target.value = ''
    if (!file) return
    perform(async () => {
      if (file.size > 5 * 1024 * 1024) throw new Error('El diseño debe ocupar menos de 5 MB.')
      let design
      if (file.name.toLowerCase().endsWith('.xlsx')) {
        const data = new FormData(); data.append('file', file)
        const imported = await request(`${base}/import-xlsform`, { method: 'POST', body: data }); design = imported.design
      } else design = JSON.parse(await file.text())
      await request(`${base}/check`, { method: 'POST', ...json(design) })
      await save()
      const saved = await request(`${base}?revision=${revisionRef.current}`, { method: 'PUT', ...json(design) })
      setDraft(saved.design); draftRef.current = saved.design; setRevision(saved.revision); revisionRef.current = saved.revision
      setDirty(false); setDeleted(null); setBundle(null); setAssessment(null); setStep(0); setAnswers({})
      notify('Diseño importado. El borrador anterior permanece en el historial.', 'success')
    })
  }
  const check = async () => { const result = await request(`${base}/check`, { method: 'POST', ...json(draft) }); setAssessment(result); return result }
  useEffect(() => {
    if (!draft || bundle) return
    let alive = true
    const timer = setTimeout(() => { request(`${base}/check`, { method: 'POST', ...json(draft) }).then(result => { if (alive) setAssessment(result) }).catch(() => {}) }, 350)
    return () => { alive = false; clearTimeout(timer) }
  }, [draft, bundle, base])
  const next = () => perform(async () => {
    setAttempted(true)
    await save()
    const result = await check()
    const first = result.checks.find(c => c.step === step && c.status === 'BLOCK')
    if (first) { if (draft.questions.some(q=>q.id===first.code)) setActiveQuestion(first.code); setTimeout(() => {const target=document.getElementById(first.code) || document.querySelector('.survey-designer .wizard-error');target?.focus({preventScroll:true});target?.scrollIntoView({block:'center',behavior:'smooth'})}, 0); return }
    setStep(stepOrder[Math.min(3,stepOrder.indexOf(step)+1)]);setPreview(false)
  })
  const build = () => perform(async () => {
    await save(); const result = await check()
    if (!result.can_export) return
    const output = await request(`${base}/build`, { method: 'POST', ...json(draft) })
    setBundle(output); setAssessment(output.assessment); notify('Formulario preparado para validación. Siga las instrucciones para realizar la prueba.', 'success')
  })
  const move = (index, offset) => {
    const items = [...draft.questions]; [items[index], items[index + offset]] = [items[index + offset], items[index]]
    if ((items[index].module || '') !== (items[index+offset].module || '')) {setError('Para cambiar de módulo utilice «Módulo del elemento».');return}
    const invalid = dependencyIssue(items)
    if (invalid) { setError(`No se puede cambiar ese orden: «${invalid.label || 'Pregunta sin título'}» debe permanecer después de la pregunta que controla su aparición.`); return }
    edit({ questions: items })
  }
  const visibleIds = values => visibleQuestionIds(draft.questions, values)
  const answer = (id,value) => setAnswers(previous=>sanitizeAnswers(draft,{...previous,[id]:value}))
  const selectPanel = showPreview => {
    setPreview(showPreview)
    requestAnimationFrame(()=>{
      const element=document.querySelector(showPreview ? '#survey-live-preview h2' : '#survey-design-editor h2')
      element?.focus(); element?.scrollIntoView({block:'nearest'})
    })
  }
  const focusQuestion = id => { setActiveQuestion(id); setPreview(false); requestAnimationFrame(()=>{const card=document.getElementById(id);card?.focus({preventScroll:true});card?.scrollIntoView({block:'center',behavior:'smooth'})}) }
  const addModule = () => {
    const id=`m_${crypto.randomUUID().replaceAll('-','').slice(0,12)}`
    edit({modules:[...(draft.modules||[]),{id,label:`Sección ${(draft.modules||[]).length+1}`,hint:''}]});setTargetModule(id)
    setPaletteOpen(false);setComposerDismissed(true)
    requestAnimationFrame(()=>{const input=document.querySelector('.block-workspace .module-editor:last-child input');input?.focus();input?.select();input?.scrollIntoView({block:'center'})})
  }
  const openPalette = () => {setPaletteOpen(true);requestAnimationFrame(()=>{const button=document.querySelector('.question-palette input');button?.focus({preventScroll:true});button?.scrollIntoView({block:'center'})})}
  const openCatalog = () => { catalog.current.open=true; catalog.current.scrollIntoView({block:'start',behavior:'smooth'}); catalog.current.querySelector('input')?.focus({preventScroll:true}) }
  useEffect(() => { if (draft?.questions.length && !draft.questions.some(q=>q.id===activeQuestion)) setActiveQuestion(draft.questions[0].id) }, [draft?.questions, activeQuestion])
  if (!draft) return <main className="page"><h1>Crear nueva encuesta</h1><p role="status">{error || 'Cargando su espacio de diseño…'}</p>{error && <button onClick={load}>Reintentar</button>}</main>
  const blockers = assessment?.checks.filter(c => c.status === 'BLOCK') || []
  const quickAdd = <div className="builder-quick-add" aria-label="Agregar preguntas habituales"><span>Añadir pregunta</span>{[['text','Texto'],['select_one','Opción única'],['select_multiple','Varias opciones'],['integer','Número'],['image','Fotografía']].map(([kind,label])=><button type="button" key={kind} disabled={draft.questions.length>=100} onClick={()=>addElement(kind)}>+ {label}</button>)}<button type="button" onClick={openCatalog}>Todos los tipos de pregunta →</button><button type="button" disabled={(draft.modules||[]).length>=20} onClick={addModule}>+ Sección</button></div>
  return <main className={`page survey-designer designer-workspace stage-${step} ${advanced?'expert-canvas':'simple-canvas'}`}>
    {assistantOpen && <QuestionAssistant sectionName={draft.modules?.find(m=>m.id===targetModule)?.label} onClose={()=>setAssistantOpen(false)} onAdd={item=>{addElement(item.kind,'',item);requestAnimationFrame(()=>{const action=document.querySelector('.wizard-actions .primary');action?.focus({preventScroll:true});action?.scrollIntoView({block:'center'})})}}/>}
    <header className="task-heading"><p className="eyebrow">CREAR ENCUESTA · MEDELLÍN</p><h1>Crear una encuesta</h1><p>Construya su formulario paso a paso. Sus cambios se guardan automáticamente.</p></header>
    <div role="status">{recoveryWarnings.map((message, index) => <p className="inline-guidance" key={index}>{message}</p>)}</div><div className="designer-save"><span role="status">{saving ? 'Guardando…' : dirty ? 'Guardado automático pendiente' : revision ? 'Borrador guardado en este equipo' : 'Borrador sin guardar'} · Paso {stepOrder.indexOf(step) + 1} de 4</span><button className="secondary" disabled={busy || !dirty} onClick={() => perform(async () => { await save(); notify('Borrador guardado', 'success') })}>Guardar borrador</button></div>
    {saveError && <div role="alert"><p>{saveError}</p><button disabled={busy || saving} onClick={load}>Recargar versión guardada</button><button onClick={exportDesign}>Descargar mis cambios antes de recargar</button></div>}
    <ol className="wizard-stages" aria-label="Pasos para crear la encuesta">{steps.map(({id,label},i)=><li key={id} className={stepOrder.indexOf(step)>=i?'reached':''} aria-current={id===step?'step':undefined}><button type="button" disabled={busy} onClick={()=>{setStep(id);setPreview(false)}} aria-label={`Ir a: ${label}`}><span>{i+1}</span><b>{label}</b></button></li>)}</ol>
    <section className="route-guidance" aria-label="Qué hacer ahora"><strong>{['Primero, cuéntenos para qué necesita la encuesta.','Ahora, defina dónde y quién la responderá.','Ahora, agregue las preguntas que necesita hacer.','Por último, revise lo pendiente y prepare el formulario.'][step]}</strong><p>{['Complete los tres campos. Después pulse «Continuar: crear preguntas».','Complete estos datos con el responsable del proyecto. Después podrá revisar y preparar la encuesta.',draft.questions.length?'Puede añadir otra pregunta. Si ya están todas, pulse «Continuar: definir dónde responder».':'Elija cómo deben responder y escriba su pregunta. Puede añadir otras con «Nueva pregunta».','Si aparece una corrección, pulse «Ir a corregir». Cuando termine, vuelva aquí para preparar el formulario.'][step]}</p></section>

    {step >= 2 && <nav className="designer-view-switch" aria-label="Vistas del constructor"><button aria-pressed={!preview} aria-controls="survey-design-editor" onClick={()=>selectPanel(false)}>Editar formulario</button><button aria-pressed={preview} aria-controls="survey-live-preview" onClick={()=>selectPanel(true)}>Vista previa del formulario</button><span>Edite y pruebe antes de generar la encuesta.</span></nav>}
    <div className={`designer-layout ${step===2 && draft.questions.length ? 'has-outline' : ''} ${step>=2 ? 'with-preview' : 'setup-layout'} ${preview ? 'preview-focused' : 'editor-focused'}`}>
    {step===2 && draft.questions.length>0 && <nav className="question-outline" aria-label="Índice de preguntas"><div><strong>Contenido de la encuesta</strong><small>{draft.questions.length} preguntas · {(draft.modules||[]).length} módulos</small></div><ol>{draft.questions.map((q,n)=><li key={q.id}><button type="button" aria-current={activeQuestion===q.id?'true':undefined} onClick={()=>focusQuestion(q.id)}><span>{n+1}</span><span>{q.label || 'Pregunta sin título'}<small>{kinds[q.kind]}{q.module && ` · ${draft.modules.find(m=>m.id===q.module)?.label || 'Módulo'}`}</small></span>{blockers.some(c=>c.code===q.id)&&<em>Revisar</em>}</button></li>)}</ol></nav>}
    <section id="survey-design-editor" className="wizard-card" aria-busy={busy}>
      <fieldset disabled={busy} className="designer-fields">
      {step === 0 && <>
        {!draft.questions.length&&!(draft.modules||[]).length&&<section className="standard-start"><h2>Comience con la base estándar</h2><p>Cree un formulario sin preguntas propias, con la base territorial incluida y un primer bloque listo para editar. Podrá completar el nombre, responsable y parámetros del proyecto después.</p><button type="button" className="primary" onClick={()=>{const id=`m_${crypto.randomUUID().replaceAll('-','').slice(0,12)}`;edit({title:draft.title||'Nueva encuesta',modules:[{id,label:'Primer bloque',hint:''}]});setTargetModule(id);setComposerDismissed(true);setStep(2)}}>Crear encuesta</button><small>Es un borrador: la revisión de estándares y los requisitos de exportación siguen siendo obligatorios.</small></section>}
        <h2 tabIndex={-1} ref={heading}>Objetivo de la encuesta</h2><details className="wizard-advanced"><summary>Identificar las respuestas en Survey123</summary><Field label="Nombre de cada respuesta" hint="Opcional. Expresión de Connect, por ejemplo concat('Visita: ', ${q_nombre}). Se comprueba al abrir la plantilla en Connect."><input maxLength={2000} value={draft.instance_name||''} onChange={e=>edit({instance_name:e.target.value})}/></Field></details><p>Defina el propósito de la encuesta. Puede guardar y retomar este borrador después.</p>
        <Field label="Nombre de la encuesta" hint="Un nombre que su equipo reconozca fácilmente."><input maxLength={120} placeholder="Ej. Visitas a espacios comunitarios" value={draft.title} onChange={e => edit({ title: e.target.value })}/></Field>
        <Field label="Información que se requiere obtener" hint="Describa qué decisiones tomará con las respuestas."><textarea maxLength={1500} placeholder="Queremos conocer el estado de… para priorizar…" value={draft.purpose} onChange={e => edit({ purpose: e.target.value })}/></Field>
        <Field label="Persona responsable del diseño"><input maxLength={120} value={draft.author} onChange={e => edit({ author: e.target.value })}/></Field>

        <div className="protected-fields"><strong>La base territorial viene incluida</strong><p>No necesita crear los campos de identificación, ubicación, códigos territoriales, tiempos, dispositivo ni observaciones. Se incorporan en el formulario y se revisan junto con su diseño.</p></div>
      </>}
      {step === 1 && <>
        <h2 tabIndex={-1} ref={heading}>¿Cómo se recogerán las respuestas?</h2><p>Estas decisiones determinan los controles de ubicación. Si tiene dudas sobre la precisión, consulte al responsable técnico del proyecto.</p>
        <Field label="¿Dónde responderá su equipo?"><select value={draft.capture_target} onChange={e => edit({ capture_target: e.target.value })}><option value="MOBILE">Survey123 Mobile (nueva generación)</option><option value="FIELD">Aplicación de campo clásica (Connect)</option><option value="WEB">Navegador web</option><option value="HYBRID">Ambos: aplicación y navegador</option></select></Field>
        <Field label="¿Quién responderá?"><select value={draft.audience} onChange={e => edit({ audience: e.target.value })}><option value="organization">Personas con cuenta de la organización</option><option value="public">Público sin iniciar sesión</option></select></Field>
        {draft.audience === 'public' && <p className="inline-guidance" role="status">Puede guardar este diseño, pero este perfil no permite generar un piloto público: el cálculo automático X/Y utiliza una función que requiere acceso organizacional.</p>}
        <div className="wizard-form"><Field label="Precisión máxima permitida (metros)" hint="La define el proyecto. Un número menor exige mejor precisión."><input type="number" min="0.1" max="1000" step="any" value={draft.accuracy ?? ''} onChange={e => edit({ accuracy: e.target.value === '' ? null : Number(e.target.value) })}/></Field><Field label="¿Por qué esa precisión es adecuada?"><textarea maxLength={1000} value={draft.accuracy_reason} onChange={e => edit({ accuracy_reason: e.target.value })}/></Field></div>
        <p>El formulario impedirá el envío cuando el GPS no alcance la precisión definida. Debe comprobar este comportamiento en los dispositivos reales.</p>
        <label className="wizard-check"><input type="checkbox" checked={draft.manzana} onChange={e => edit({ manzana: e.target.checked })}/>Incluir manzana catastral</label>
        {!draft.manzana && <Field label="¿Por qué no aplica la manzana catastral?"><input maxLength={500} value={draft.manzana_reason} onChange={e => edit({ manzana_reason: e.target.value })}/></Field>}
      </>}
      {step === 2 && <>
        <header className="canvas-heading"><div><span>DISEÑO DE LA ENCUESTA</span><h2 tabIndex={-1} ref={heading}>{draft.title || 'Su encuesta'}</h2><p>Seleccione una pregunta para editarla. Los cambios se guardan automáticamente.</p></div><button type="button" className="secondary" disabled={draft.questions.length>=100} onClick={openPalette} aria-expanded={paletteOpen||(!draft.questions.length&&!composerDismissed)}>+ Nueva pregunta</button></header>
        <section className="block-workspace" aria-label="Bloques de preguntas"><header><div><h3>Bloques de preguntas</h3><p>Agrupe por tema. Abra un bloque para cambiar su nombre, editar sus preguntas o agregar otras.</p></div><button type="button" className="secondary" disabled={(draft.modules||[]).length>=20} onClick={addModule}>+ Crear bloque</button></header>
        <div className="protected-fields"><strong>Base estándar incluida</strong><p>Identificación, ubicación y campos territoriales se incorporan al generar el formulario. Complete los datos del proyecto antes de exportar.</p></div>
        {(draft.modules || []).map((module,n)=><details className="module-editor" key={module.id} open={targetModule===module.id}><summary onClick={e=>{e.preventDefault();setTargetModule(targetModule===module.id?'':module.id)}}>{module.label || `Módulo ${n+1}`} · {draft.questions.filter(q=>q.module===module.id).length} elementos</summary><Field label={`Nombre del bloque ${n+1}`}><input maxLength={120} value={module.label} onChange={e=>edit({modules:draft.modules.map(m=>m.id===module.id ? {...m,label:e.target.value} : m)})}/></Field><Field label={`Instrucciones del bloque ${n+1}`}><input maxLength={500} value={module.hint} onChange={e=>edit({modules:draft.modules.map(m=>m.id===module.id ? {...m,hint:e.target.value} : m)})}/></Field><details className="block-advanced"><summary>Opciones avanzadas del bloque</summary><NestedModule module={module} index={n} modules={draft.modules} languages={draft.languages} Field={Field} onChange={patch=>applyStructure(draft.questions,draft.modules.map(m=>m.id===module.id?{...m,...patch}:m))}/><RepeatProperties module={module} index={n} Field={Field} onChange={patch=>edit({modules:draft.modules.map(m=>m.id===module.id?{...m,...patch}:m)})}/></details><div className="block-question-links">{draft.questions.filter(q=>q.module===module.id).map(q=><button type="button" key={q.id} onClick={()=>focusQuestion(q.id)}>Editar: {q.label||'Pregunta sin título'}</button>)}</div><button type="button" className="primary" disabled={draft.questions.length>=100} onClick={()=>{setTargetModule(module.id);openPalette()}}>Agregar pregunta a este bloque</button><div className="module-actions">{[-1,1].map(offset=><button className="secondary" key={offset} aria-label={`${offset<0 ? 'Subir' : 'Bajar'} módulo ${n+1}`} disabled={n+offset<0 || n+offset>=draft.modules.length} onClick={()=>{const modules=[...draft.modules];[modules[n],modules[n+offset]]=[modules[n+offset],modules[n]];applyStructure(draft.questions,modules)}}>{offset<0 ? '↑' : '↓'}</button>)}<button className="secondary" disabled={draft.questions.some(q=>q.module===module.id)||draft.modules.some(m=>m.parent===module.id)} onClick={()=>{edit({modules:draft.modules.filter(m=>m.id!==module.id)});setDeleted(null);if(targetModule===module.id)setTargetModule('')}}>Quitar bloque {n+1}</button></div><small>Para quitar este bloque, mueva primero sus preguntas a otro bloque desde el editor de cada pregunta.</small></details>)}<p className="block-destination" role="status">Las nuevas preguntas se agregarán a: <strong>{draft.modules?.find(m=>m.id===targetModule)?.label||'Preguntas sin bloque'}</strong>.</p><button type="button" className="secondary" onClick={()=>setTargetModule('')}>Agregar fuera de los bloques</button></section>
        {((!draft.questions.length&&!composerDismissed)||paletteOpen)&&<QuestionPalette disabled={draft.questions.length>=100} onAdd={insertQuestion} onMore={openCatalog} onCancel={()=>{setPaletteOpen(false);setComposerDismissed(true);requestAnimationFrame(()=>document.querySelector('.canvas-heading button')?.focus())}}/>}
        <div className="canvas-options"><button type="button" aria-pressed={advanced} onClick={()=>setAdvanced(!advanced)}>{advanced?'Volver a edición guiada':'Mostrar herramientas avanzadas'}</button><details className="assistant-help"><summary>Necesito ayuda para escribir una pregunta</summary><button type="button" onClick={()=>setAssistantOpen(true)}>Crear una pregunta paso a paso</button></details></div>
        {!draft.questions.length && <div className="designer-templates"><h3>Seleccione una plantilla de ejemplo</h3><p>Son ejemplos editables, no plantillas certificadas por el Distrito.</p>{Object.entries(templates).map(([key, t]) => <button key={key} className="secondary" onClick={() => edit({ questions: t.questions.map(q => question({...q,module:(draft.modules || []).some(m=>m.id===targetModule) ? targetModule : ''})) })}>{t.name}</button>)}</div>}
        {draft.questions.map((q, index) => <div className="canvas-item" key={q.id}>{activeQuestion!==q.id&&<button type="button" className="question-summary" onClick={()=>focusQuestion(q.id)} aria-label={`Editar contenido de la pregunta ${index+1}`}><span className="summary-number">{index+1}</span><span><strong>{q.label||'Pregunta sin título'}</strong><small>{kinds[q.kind]}{q.required?' · Obligatoria':''}</small>{q.choices?.length>0&&<span className="summary-choices">{q.choices.slice(0,4).join('  ·  ')}{q.choices.length>4?'…':''}</span>}</span><span className="summary-edit">Editar</span></button>}<article className={`question-card ${activeQuestion===q.id?'is-selected':''}`} id={q.id} tabIndex={-1} key={q.id} aria-label={`Editar pregunta ${index + 1}`}>
          <header className="question-heading"><span className="question-number">{index+1}</span><span><strong>{q.label || 'Escriba el título de esta pregunta'}</strong><small>{kinds[q.kind]} · {q.required?'Obligatoria':'Opcional'}</small></span><span className="question-edit-label">{activeQuestion===q.id?'Editando':'Editar'}</span></header><div className="question-editor-body">
          {assessment?.checks.filter(c => c.code === q.id && c.status === 'BLOCK').map(c => <div key={c.code} className="inline-guidance question-issue" role="status"><strong>Revise esta pregunta</strong><p>{c.action}.</p>{choiceKinds.includes(q.kind) && (q.choices.some(c => !c.trim()) || new Set(q.choices.map(c => c.trim().toLocaleLowerCase())).size !== q.choices.length) && <button onClick={() => editQuestion(q.id, { choices: q.choices.map(c => c.trim()).filter((c, i, all) => c && all.findIndex(other => other.toLocaleLowerCase() === c.toLocaleLowerCase()) === i) })}>Eliminar opciones vacías y duplicadas; revisar condiciones</button>}</div>)}

          {(draft.modules || []).length>0 && <Field label={`Módulo del elemento ${index+1}`}><select value={q.module || ''} onChange={e=>applyStructure(draft.questions.map(item=>item.id===q.id ? {...item,module:e.target.value} : item),draft.modules)}><option value="">Sin módulo</option>{draft.modules.map(m=><option key={m.id} value={m.id}>{m.label || 'Módulo sin título'}</option>)}</select></Field>}
          <div className="question-title"><Field label={`Texto de la pregunta ${index + 1}`}><input maxLength={250} placeholder="Ej. ¿En qué estado se encuentra el lugar?" value={q.label} onChange={e => editQuestion(q.id, { label: e.target.value })}/></Field></div>
          <div className="wizard-form"><Field label={`Tipo de respuesta ${index + 1}`}><select value={q.kind} onChange={e => editQuestion(q.id, { kind: e.target.value, required:e.target.value==='note'||hiddenKinds.includes(e.target.value) ? false : q.required, appearance:'',attachment_max_mb:null,audio_max_seconds:null,input_mask:'',accepted_files:'',required_expression:'',readonly_expression:'',visible_expression:'',warning_expression:'',warning_message:'',calculation:'',relevant:'',constraint:'',default:'',readonly:false,required_message:'',guidance_hint:'',range_step:1,field_type:'',filter_by:'',choice_parents:[],choice_codes:[],choice_list:'',dynamic_choices:null,translations:{}, choices: [], minimum: null, maximum: null, min_length:null,max_length:null,min_selections:null,max_selections:null,constraint_message:'' })}>{Object.entries(kinds).filter(([value])=>advanced || ['text','select_one','select_multiple','integer','decimal','date','image','note',q.kind].includes(value)).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></Field><label className="wizard-check"><input type="checkbox" checked={q.required} disabled={q.kind==='note'||hiddenKinds.includes(q.kind)} onChange={e => editQuestion(q.id, { required: e.target.checked })}/>Respuesta obligatoria</label></div>
          {!choiceKinds.includes(q.kind)&&!hiddenKinds.includes(q.kind)&&q.kind!=='note'&&<div className="canvas-answer-example" aria-hidden="true">{q.kind==='image'?(q.appearance==='signature'?'Espacio para la firma':'Espacio para una fotografía'):['date','dateTime','time'].includes(q.kind)?'Seleccione una fecha u hora':['integer','decimal','range'].includes(q.kind)?'Escriba un número…':q.kind==='text'?'Aquí se escribirá la respuesta…':kinds[q.kind]}</div>}
          {choiceKinds.includes(q.kind) && !q.dynamic_choices && <ChoiceEditor q={q} index={index} advanced={advanced} Field={Field} onChange={patch=>editQuestion(q.id,patch)}/>}
          {['integer', 'decimal', 'range'].includes(q.kind) && <div className="wizard-form">{[['minimum', 'Valor mínimo'], ['maximum', 'Valor máximo']].map(([key, label]) => <Field key={key} label={`${label} de la pregunta ${index + 1}`} hint="Opcional"><input type="number" step={q.kind === 'integer' ? 1 : 'any'} value={q[key] ?? ''} onChange={e => editQuestion(q.id, { [key]: e.target.value === '' ? null : Number(e.target.value) })}/></Field>)}</div>}
          <div className="question-toolbar"><strong>Organizar pregunta</strong><div><button aria-label={`Subir pregunta ${index + 1}`} disabled={index === 0} onClick={() => move(index, -1)}>↑</button><button aria-label={`Bajar pregunta ${index + 1}`} disabled={index === draft.questions.length - 1} onClick={() => move(index, 1)}>↓</button><button disabled={draft.questions.length >= 100} onClick={() => {const copy=question({...q,id:question().id});if(applyStructure([...draft.questions,copy],draft.modules || []))setActiveQuestion(copy.id)}}>Duplicar</button><button onClick={() => { const dependents=draft.questions.filter(item=>item.show_if===q.id || item.filter_by===q.id || item.dynamic_choices?.filter_question===q.id || ['calculation','relevant','constraint','default'].some(key=>(item[key]||'').includes('${'+q.id+'}'))).concat((draft.modules||[]).filter(m=>(m.repeat_expression||'').includes('${'+q.id+'}'))); if(dependents.length) {setError(`No se puede quitar «${q.label || 'Pregunta sin título'}»: ${dependents.length} preguntas dependen de ella. Cambie primero sus condiciones.`);return} setDeleted({ q, index }); edit({ questions: draft.questions.filter(item => item.id !== q.id) }) }}>Quitar</button></div></div>
          <QuestionCaptureOptions q={q} index={index} onChange={patch=>editQuestion(q.id,patch)} Field={Field}/><div hidden={!advanced && q.kind!=='calculate'} className="question-expert-settings"><ExtendedQuestion q={q} index={index} draft={draft} Field={Field} onChange={patch=>editQuestion(q.id,patch)}/><ConnectProperties q={q} index={index} questions={draft.questions} onChange={patch=>editQuestion(q.id,patch)} Field={Field}/>
          {['text','integer','decimal','range','select_multiple','select_multiple_from_file'].includes(q.kind) && <details className="wizard-advanced"><summary>Límites y mensaje de validación</summary>
          {['text','select_multiple','select_multiple_from_file'].includes(q.kind) && <div className="wizard-form">{(q.kind === 'text' ? [['min_length','Mínimo de caracteres'],['max_length','Máximo de caracteres']] : [['min_selections','Mínimo de opciones'],['max_selections','Máximo de opciones']]).map(([key,label])=><Field key={key} label={`${label} de la pregunta ${index+1}`} hint={q.kind==='text' && key==='max_length' ? 'Si no lo define, el almacenamiento admite 255 caracteres.' : 'Opcional; se comprueba al generar el formulario.'}><input type="number" min={key.startsWith('min_') ? 0 : 1} max={q.kind==='text' ? 4000 : 100} step="1" value={q[key] ?? ''} onChange={e=>editQuestion(q.id,{[key]:e.target.value === '' ? null : Number(e.target.value)})}/></Field>)}</div>}
          {['text','integer','decimal','range','select_multiple','select_multiple_from_file'].includes(q.kind) && <Field label={`Mensaje de validación de la pregunta ${index+1}`} hint="Explique cómo corregir una respuesta que no cumpla los límites."><input maxLength={500} value={q.constraint_message || ''} placeholder="Ej. Seleccione máximo dos opciones." onChange={e=>editQuestion(q.id,{constraint_message:e.target.value})}/></Field>}
          </details>}
          <details className="wizard-advanced"><summary>Ayuda y cuándo mostrar esta pregunta</summary>
            <Field label={`Ayuda para la pregunta ${index + 1}`}><input maxLength={500} value={q.hint} onChange={e => editQuestion(q.id, { hint: e.target.value })}/></Field>
            <Field label={`Mostrar pregunta ${index + 1} cuando`}><select value={q.show_if} onChange={e => editQuestion(q.id, { show_if: e.target.value, show_value: null })}><option value="">Mostrar siempre</option>{draft.questions.slice(0, index).filter(p => ['select_one','select_one_from_file'].includes(p.kind)).map(p => <option key={p.id} value={p.id}>{p.label || 'Pregunta sin título'}</option>)}{q.show_if && !draft.questions.slice(0, index).some(p => p.id === q.show_if && ['select_one','select_one_from_file'].includes(p.kind)) && <option value={q.show_if}>Condición inválida: seleccione nuevamente</option>}</select></Field>
            {q.show_if && <Field label={`Respuesta que activa la pregunta ${index + 1}`}><select value={q.show_value ?? ''} onChange={e => editQuestion(q.id, { show_value: e.target.value ? Number(e.target.value) : null })}><option value="">Seleccione una respuesta</option>{(draft.questions.find(p => p.id === q.show_if)?.choices || []).map((c, n) => <option key={n} value={n + 1}>{c}</option>)}</select></Field>}
          </details></div>
          {!advanced && (q.appearance || q.readonly || q.default || q.required_message || q.guidance_hint || q.min_length || q.max_length || q.min_selections || q.max_selections || q.constraint_message || q.field_type || q.show_if || q.calculation || q.relevant || q.constraint || q.dynamic_choices || q.filter_by || q.media_image || q.media_audio || Object.keys(q.translations||{}).length>0) && <p className="configured-notice">Esta pregunta tiene ajustes avanzados guardados. <button type="button" onClick={()=>setAdvanced(true)}>Consultar ajustes</button></p>}
          <div className="question-next"><p>{!q.label.trim() ? 'Primero, escriba el texto que leerá la persona.' : choiceKinds.includes(q.kind)&&!q.dynamic_choices&&q.choices.length<2 ? 'Agregue las respuestas entre las que podrá elegir.' : 'Revise la vista previa o continúe con la siguiente pregunta.'}</p><div><button type="button" className="primary" onClick={()=>selectPanel(true)}>Probar encuesta</button>{index<draft.questions.length-1 ? <button type="button" onClick={()=>focusQuestion(draft.questions[index+1].id)}>Siguiente pregunta →</button> : <button type="button" onClick={()=>{setPaletteOpen(true);window.requestAnimationFrame(()=>document.querySelector('.question-palette')?.scrollIntoView({block:'center'}))}}>Añadir otra pregunta</button>}</div></div>
        </div></article></div>)}
        <details className="direct-question-tools" open={advanced}><summary>Elegir directamente un tipo de pregunta</summary>{quickAdd}</details>
        <details className="builder-configuration"><summary>Configuración general e instrucciones de diseño</summary><DesignSettings draft={draft} onChange={edit} Field={Field}/><HelpCenter initial="crear" label="Guía para diseñar la encuesta"/></details>
        <details className="element-library" ref={catalog}><summary>Otros tipos de pregunta</summary><p>Elija un tipo y el bloque donde quiere agregarlo.</p>
        <Field label="Agregar nuevos elementos en"><select value={(draft.modules || []).some(m=>m.id===targetModule) ? targetModule : ''} onChange={e=>setTargetModule(e.target.value)}><option value="">Sin módulo</option>{(draft.modules || []).map(m=><option key={m.id} value={m.id}>{m.label || 'Módulo sin título'}</option>)}</select></Field>
        <HelpCenter initial="modulos" label="Guía de módulos y exportación"/><h3>Elija el elemento que necesita</h3><ElementCatalog onAdd={addElement} disabled={draft.questions.length>=100}/>

        </details>
        {deleted && <div className="inline-guidance">Pregunta retirada. <button disabled={draft.questions.length >= 100 || draft.questions.some(q=>q.id===deleted.q.id)} onClick={() => { const items = [...draft.questions]; items.splice(deleted.index, 0, deleted.q); if(applyStructure(items,draft.modules || [])) setDeleted(null) }}>Deshacer</button></div>}
        <button className="secondary" disabled={draft.questions.length >= 100} onClick={openPalette}>+ Agregar pregunta</button>
      </>}
      {step === 3 && <>
        <h2 tabIndex={-1} ref={heading}>Revisión de requisitos y preparación para validación</h2><p>La descarga contiene el formulario, los archivos de apoyo, un diccionario de campos y el informe de requisitos. La autorización institucional y la prueba en campo siguen pendientes.</p>
        <dl className="wizard-summary"><div><dt>Encuesta</dt><dd>{draft.title}</dd></div><div><dt>Responsable</dt><dd>{draft.author}</dd></div><div><dt>Preguntas propias</dt><dd>{draft.questions.length}</dd></div><div><dt>Precisión exigida</dt><dd>{draft.accuracy} m</dd></div></dl>
        <button className="secondary" onClick={() => perform(check)}>Volver a comprobar requisitos</button>
        <div className="review-overview"><strong>{blockers.length ? `${blockers.length} correcciones necesarias` : 'Puede preparar el formulario para validación'}</strong><p>La revisión institucional permanece pendiente. Primero atienda las correcciones; después consulte los documentos y las pruebas que requiere el proyecto.</p><button type="button" className="secondary" aria-pressed={showPassed} onClick={()=>setShowPassed(!showPassed)}>{showPassed?'Ocultar controles superados':`Ver controles superados (${assessment?.checks.filter(c=>c.status==='PASS').length || 0})`}</button></div><div className="requirement-list">{assessment?.checks.filter(c=>showPassed || c.status!=='PASS').sort((a,b)=>(a.status==='BLOCK'?0:a.status==='PENDING'?1:2)-(b.status==='BLOCK'?0:b.status==='PENDING'?1:2)).map(c => <article className={`requirement ${c.status.toLowerCase()}`} key={c.code}><span>{c.status === 'PASS' ? 'Comprobado en el diseño' : c.status === 'BLOCK' ? 'Requiere corrección' : 'Revisión externa pendiente'}</span><h3>{c.title}</h3>{c.status === 'BLOCK' && <p>{c.action}</p>}{c.status === 'PENDING' && <details><summary>Qué necesita revisar</summary><p>{c.action}</p></details>}{c.traceability && <details><summary>Origen, evidencia y responsable</summary><p>{c.traceability.basis} · {c.traceability.document} · {c.traceability.section}</p><p>{c.traceability.method}</p><p>Responsable: {c.traceability.responsible}</p><p>{c.traceability.applicability}{c.traceability.justification && `: ${c.traceability.justification}`}</p><p>Evidencia o acción: {c.traceability.evidence}</p>{c.traceability.source && <a href={c.traceability.source} target="_blank" rel="noreferrer">Consultar sección del documento</a>}</details>}{c.status === 'BLOCK' && <button className="text-action" onClick={() => {setStep(c.step);setPreview(false);if(draft.questions.some(q=>q.id===c.code))setActiveQuestion(c.code)}}>Ir a corregir →</button>}</article>)}</div>
        {assessment && <a href={assessment.source} target="_blank" rel="noreferrer">Consultar DE-GINF-018 V4 en el sitio del Distrito</a>}
        {bundle && !bundle.assessment?.fidelity && <p className="inline-guidance" role="status">Este paquete se generó antes del control de correspondencia. Use «Regenerar y comprobar XLSForm» para preparar una versión con los controles actuales.</p>}
        {bundle?.assessment?.fidelity && <div className="fidelity-summary" role="status"><strong>Correspondencia con el XLSForm comprobada</strong><p>{bundle.assessment.fidelity.questions_checked} elementos y {bundle.assessment.fidelity.modules_checked} módulos comparados con el archivo generado. El paquete incluye correspondencia.json con el resultado y la huella del XLSForm.</p><p>Esta comprobación verifica estructura y propiedades; la apariencia y la ejecución deben probarse en Survey123.</p></div>}
        {bundle && <section className="designer-package" role="status"><h3>Formulario preparado para validación</h3><a className="primary wizard-download" href={`${import.meta.env.VITE_API_BASE || ''}${base}/${bundle.id}/download`} download>Descargar formulario y archivos de validación</a><ol><li>Descomprima el paquete y abra LEEME.md.</li><li>Cree la encuesta desde el archivo en Survey123 Connect y copie las carpetas de apoyo.</li><li>Pruebe la captura y el envío con acceso restringido.</li><li>Conserve las evidencias y solicite la autorización del responsable.</li></ol><p>Este paquete no se publica automáticamente ni acredita cumplimiento total.</p><button className="secondary" onClick={goWorkflow}>Revisar respuestas de prueba</button><p>Exporte las respuestas de Survey123 y cárguelas en el módulo de archivos para revisar su calidad.</p></section>}
      </>}
      </fieldset>
      <div className="wizard-actions"><button className="secondary" disabled={busy || step === 0} onClick={() => {setStep(stepOrder[Math.max(0,stepOrder.indexOf(step)-1)]);setPreview(false)}}>Atrás</button>{step < 3 ? <button className="primary" disabled={busy} onClick={next}>{busy ? 'Comprobando…' : ['Continuar: crear preguntas','Continuar: revisar encuesta','Continuar: definir dónde responder'][step]}</button> : <button className="primary" disabled={busy || !assessment?.can_export || Boolean(bundle?.assessment?.fidelity?.ok)} onClick={build}>{busy ? 'Preparando…' : bundle?.assessment?.fidelity?.ok ? 'Preparado para validación' : bundle ? 'Regenerar y comprobar XLSForm' : 'Preparar formulario para validación'}</button>}</div>
      {step === 3 && bundle && <VersionWorkspace key={`work-${bundle.id}`} session={session} request={request} versionKey={`pilot_${bundle.id}`}/>}
      {step === 3 && bundle && <DesignEvidence key={bundle.id} base={base} bundle={bundle} request={request}/> }
      {attempted && step < 3 && blockers.some(c => c.step === step) && <div className="wizard-error" role="alert" tabIndex={-1}><strong>Complete los campos indicados para continuar</strong><ul>{blockers.filter(c => c.step === step).map(c => <li key={c.code}>{c.title}: {c.action}</li>)}</ul></div>}
      {error && <div className="wizard-error" role="alert"><p>{error}</p>{error.includes('otra ventana') && <button onClick={() => perform(load)}>Descartar cambios locales y cargar el borrador guardado</button>}</div>}

    </section>{step >= 2 && <SurveyPreview draft={draft} answers={answers} onAnswer={answer} checked={previewChecked} onCheck={()=>setPreviewChecked(true)} onReset={()=>{setAnswers({});setPreviewChecked(false)}}/>}</div>
    <details className="wizard-card designer-library"><summary>Biblioteca de encuestas y versiones</summary><p>Las versiones se conservan en este equipo. Descargue el diseño para trasladarlo o conservar una copia independiente.</p>
      <button disabled={busy || saving} onClick={() => restore({design:{}})}>Crear otra encuesta y conservar la actual en el historial</button>
      <button disabled={busy || saving} onClick={() => perform(async () => { await save(); setVersions(await request(`${base}/history`)) })}>Consultar versiones guardadas</button>
      <button disabled={busy || saving} onClick={() => perform(async () => { await save(); await request(`${base}/library`, { method: 'POST', ...json(draft) }); setLibrary(await request(`${base}/library`)); notify('Copia conservada en la biblioteca de esta sesión.', 'success') })}>Conservar una copia en la biblioteca</button>
      <button disabled={busy || saving} onClick={() => perform(async () => setLibrary(await request(`${base}/library`)))}>Ver encuestas guardadas</button>
      {library && <><p>Abra una copia para adaptarla. La versión conservada en la biblioteca permanece disponible.</p>{library.warnings.map((warning, i) => <p key={i} role="alert">{warning}</p>)}<ul>{library.items.map(record => <li key={record.id}>{record.design.title || 'Sin título'} <button disabled={busy || saving} onClick={() => restore(record)}>Adaptar una copia de {record.design.title || 'encuesta sin título'}</button></li>)}</ul>{!library.items.length && <p>Aún no hay encuestas en esta biblioteca.</p>}</>}
      <button onClick={exportDesign}>Descargar diseño JSON</button>
      <label className="wizard-field">Importar diseño JSON o XLSForm <input type="file" accept=".json,.xlsx" disabled={busy || saving} onChange={importDesign}/></label>
      <p>La importación XLSForm admite preguntas básicas y condiciones simples. Si existen cálculos, grupos, repeticiones u otras propiedades no compatibles, se detiene sin simplificarlas. La adaptación crea identificadores nuevos; revise los requisitos antes de generar el paquete.</p>
      {versions && <ul>{versions.map(record => <li key={record.revision}>Versión {record.revision}: {record.design.title || 'Sin título'} <button disabled={busy || saving} onClick={() => restore(record)}>Recuperar versión {record.revision}</button></li>)}</ul>}
    </details>
  </main>
}

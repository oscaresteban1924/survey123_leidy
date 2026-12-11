import {hiddenKinds} from './ConnectControls'
// Local feedback complements server validation; it never authorizes export.
export function dependencyIssue(questions) {
  const preceding = new Map()
  for (const q of questions) {
    if (q.filter_by && (!preceding.has(q.filter_by) || !['select_one','select_one_from_file'].includes(preceding.get(q.filter_by).kind))) return q
    if (q.dynamic_choices?.filter_question && !preceding.has(q.dynamic_choices.filter_question)) return q
    if (q.show_if && (!preceding.has(q.show_if) || !['select_one','select_one_from_file'].includes(preceding.get(q.show_if).kind))) return q
    preceding.set(q.id, q)
  }
  return null
}
export function visibleQuestionIds(questions, values) {
  const ids = new Set()
  for (const q of questions) if (!q.show_if || (ids.has(q.show_if) && values[q.show_if] === String(q.show_value))) ids.add(q.id)
  return ids
}
export function answerIssues(questions, values, allQuestions = questions) {
  const visible = visibleQuestionIds(allQuestions, values)
  return questions.filter(q => visible.has(q.id)).flatMap(q => {
    if (['image','note','audio','file','geopoint','geotrace','geoshape',...hiddenKinds].includes(q.kind) || q.input_mask || q.required_expression || q.readonly_expression || q.visible_expression || q.warning_expression || q.dynamic_choices || q.calculation || q.relevant || q.default || q.readonly) return [] // Real attachments require Survey123.
    const value = values[q.id], empty = value === undefined || value === '' || (Array.isArray(value) && !value.length)
    let message = ''
    if (empty) { if (q.required) message = q.required_message || 'Esta respuesta es obligatoria.' }
    else if (q.kind === 'text') {
      const length = [...String(value)].length
      if (length < (q.min_length ?? 0) || length > (q.max_length ?? 255)) message = q.constraint_message || `Use entre ${q.min_length ?? 0} y ${q.max_length ?? 255} caracteres.`
    } else if (['integer','decimal','range'].includes(q.kind)) {
      const number = Number(value)
      if (!Number.isFinite(number) || (q.kind === 'integer' && !Number.isInteger(number)) || (q.minimum != null && number < q.minimum) || (q.maximum != null && number > q.maximum)) message = q.constraint_message || 'Revise el número y los límites permitidos.'
    } else if (q.kind === 'rank') {
      if (!Array.isArray(value) || value.length !== q.choices.length || new Set(value).size !== q.choices.length) message = 'Ordene todas las opciones y confirme su orden.'
    } else if (q.kind === 'select_multiple' || q.kind === 'select_multiple_from_file') {
      if (value.length < (q.min_selections ?? 0) || value.length > (q.max_selections ?? q.choices.length)) message = q.constraint_message || `Seleccione entre ${q.min_selections ?? 0} y ${q.max_selections ?? q.choices.length} opciones.`
    }
    return message ? [{id:q.id,label:q.label,message}] : []
  })
}

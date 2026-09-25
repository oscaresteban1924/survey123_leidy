// Local feedback complements server validation; it never authorizes export.
export function dependencyIssue(questions) {
  const preceding = new Map()
  for (const q of questions) {
    if (q.show_if && (!preceding.has(q.show_if) || preceding.get(q.show_if).kind !== 'select_one')) return q
    preceding.set(q.id, q)
  }
  return null
}
export function visibleQuestionIds(questions, values) {
  const ids = new Set()
  for (const q of questions) if (!q.show_if || (ids.has(q.show_if) && values[q.show_if] === String(q.show_value))) ids.add(q.id)
  return ids
}
export function answerIssues(questions, values) {
  const visible = visibleQuestionIds(questions, values)
  return questions.filter(q => visible.has(q.id)).flatMap(q => {
    if (['image','note'].includes(q.kind)) return [] // Real attachments require Survey123.
    const value = values[q.id], empty = value === undefined || value === '' || (Array.isArray(value) && !value.length)
    let message = ''
    if (empty) { if (q.required) message = 'Esta respuesta es obligatoria.' }
    else if (q.kind === 'text') {
      const length = [...String(value)].length
      if (length < (q.min_length ?? 0) || length > (q.max_length ?? 255)) message = q.constraint_message || `Use entre ${q.min_length ?? 0} y ${q.max_length ?? 255} caracteres.`
    } else if (['integer','decimal'].includes(q.kind)) {
      const number = Number(value)
      if (!Number.isFinite(number) || (q.kind === 'integer' && !Number.isInteger(number)) || (q.minimum != null && number < q.minimum) || (q.maximum != null && number > q.maximum)) message = q.constraint_message || 'Revise el número y los límites permitidos.'
    } else if (q.kind === 'select_multiple') {
      if (value.length < (q.min_selections ?? 0) || value.length > (q.max_selections ?? q.choices.length)) message = q.constraint_message || `Seleccione entre ${q.min_selections ?? 0} y ${q.max_selections ?? q.choices.length} opciones.`
    }
    return message ? [{id:q.id,label:q.label,message}] : []
  })
}

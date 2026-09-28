"""Static contracts for Connect controls. Expressions are data, never Python code."""
import re
from .choice_contract import choice_code, list_name

CHOICE_KINDS = {'select_one', 'select_multiple', 'rank', 'select_one_from_file', 'select_multiple_from_file'}
HIDDEN_KINDS = {'calculate', 'hidden', 'username', 'email', 'start', 'end', 'deviceid'}
GEOMETRY_KINDS = {'geopoint', 'geotrace', 'geoshape'}
APPEARANCES = {
    'text': {'', 'multiline', 'predictivetext', 'nopredictivetext', 'geocode'},
    'integer': {'', 'spinner', 'numbers', 'calculator', 'distress'}, 'decimal': {'', 'numbers', 'spinner', 'calculator', 'thousands-sep'},
    'select_one': {'', 'minimal', 'autocomplete', 'horizontal', 'horizontal-compact', 'likert'},
    'select_multiple': {'', 'minimal', 'horizontal', 'horizontal-compact'},
    'select_one_from_file': {'', 'minimal', 'autocomplete'},
    'select_multiple_from_file': {'', 'minimal'},
    'image': {'', 'signature', 'draw', 'annotate', 'multiline', 'new-front', 'new-rear'},
    'audio': {'', 'multiline'}, 'file': {'', 'multiline'},
    'date': {'', 'year', 'month-year', 'week-number'}, 'range': {'', 'no-ticks'},
    'geopoint': {'', 'press-to-locate'},
    'barcode': {'', 'minimal'},
    'geotrace': {'', 'press-to-locate'}, 'geoshape': {'', 'press-to-locate'},
}


def appearance_issues(q, target):
    tokens = q.appearance.split()
    allowed = APPEARANCES.get(q.kind, {''})
    if q.kind in CHOICE_KINDS - {'rank'}:
        allowed = allowed | {'compact', *(f'compact-{n}' for n in range(1, 7))}
    if any(token not in allowed for token in tokens) or len(tokens) != len(set(tokens)):
        return ['seleccione una presentación compatible con este tipo de pregunta']
    if q.kind != 'image' and len(tokens) > 1:
        return ['seleccione una sola presentación para esta pregunta']
    if q.kind == 'image' and (len(set(tokens) & {'signature', 'draw', 'annotate'}) > 1 or {'new-front', 'new-rear'} <= set(tokens) or ('signature' in tokens and len(tokens) > 1)):
        return ['la combinación de controles de imagen es incompatible']
    field_only = {'calculator', 'distress', 'thousands-sep', 'new-front', 'new-rear'}
    if set(tokens) & field_only and target != 'FIELD':
        return ['esta presentación requiere la aplicación de campo clásica (Connect)']
    if 'geocode' in tokens and target not in {'FIELD', 'WEB', 'HYBRID'}:
        return ['la búsqueda de direcciones requiere aplicación clásica o navegador']
    if q.kind in {'geotrace', 'geoshape'} and tokens and target != 'WEB':
        return ['pulsar para localizar líneas o áreas solo se admite en navegador']
    if ('week-number' in tokens or (q.kind == 'decimal' and 'spinner' in tokens)) and target in {'WEB', 'HYBRID'}:
        return ['esta presentación no está disponible en navegador']
    return []


def type_name(q):
    if q.kind.endswith('_from_file'):
        return f'{q.kind} opciones_{q.id}.csv'
    return f'{q.kind} {list_name(q)}' if q.kind in CHOICE_KINDS else q.kind


def appearance(q):
    if q.dynamic_choices:
        from .design_extensions import dynamic_appearance
        return dynamic_appearance(q)
    return q.appearance or ('minimal' if q.kind == 'select_one' else '')


def expression_issues(expression, names, resources=()):
    """Check references and delimiters; Connect remains the expression compiler."""
    if not expression:
        return []
    issues = []
    if expression.startswith('='):
        issues.append('las expresiones XLSForm no comienzan con =')
    references = re.findall(r'\$\{([^}]+)\}', expression)
    if any(ref not in names for ref in references):
        issues.append('la expresión hace referencia a un campo inexistente')
    remainder = re.sub(r'\$\{[^}]+\}', 'FIELD', expression)
    if '${' in remainder:
        issues.append('cierre las referencias con ${identificador}')
    quote, stack = '', []
    for char in remainder:
        if quote:
            if char == quote: quote = ''
        elif char in "\"'": quote = char
        elif char in '([': stack.append(char)
        elif char in ')]':
            if not stack or stack.pop() != {')': '(', ']': '['}[char]:
                issues.append('paréntesis o corchetes sin pareja'); break
    if quote or stack:
        issues.append('cierre las comillas, paréntesis y corchetes de la expresión')
    if re.search(r"\bpulldata\s*\(\s*(?![\s'\"])", expression, re.I):
        issues.append('indique el origen de pulldata como texto literal para comprobar sus archivos')
    for call in re.finditer(r"\bpulldata\s*\(\s*(['\"])([^'\"]+)\1", expression, re.I):
        source=call.group(2)
        if source=='@javascript':
            script=re.match(r"\s*,\s*(['\"])([^'\"]+)\1",expression[call.end():])
            if not script or script.group(2) not in resources or not script.group(2).endswith('.js'):
                issues.append('cargue el archivo JavaScript referenciado antes de exportar')
        elif source in {'@property','@geopoint'}: pass
        elif source+'.csv' not in resources:
            issues.append('cargue el CSV referenciado o configure la consulta con el asistente de listas dinámicas')
    if re.search(r'\bsearch\s*\(',expression,re.I): issues.append('configure search mediante el asistente de listas dinámicas')
    return issues


def storage_length(q):
    if q.kind == 'text': return max(255, (q.max_length or 254) + 1)
    if q.kind in {'select_multiple', 'select_multiple_from_file', 'rank'}:
        return max(255, len(' '.join(choice_code(q,i) for i in range(1, len(q.choices) + 1))) + 1)
    return ''


def reference_cycles(questions):
    ids = {q.id for q in questions}
    graph = {q.id: set(re.findall(r'\$\{([^}]+)\}', ' '.join([q.calculation, q.relevant, q.constraint, q.default]))) & ids for q in questions}
    # A constraint or relevant expression may refer to the question's own answer.
    for q in questions:
        if q.id not in re.findall(r'\$\{([^}]+)\}', q.calculation + ' ' + q.default):
            graph[q.id].discard(q.id)
        if q.show_if: graph[q.id].add(q.show_if)
        if q.filter_by: graph[q.id].add(q.filter_by)
        if q.dynamic_choices and q.dynamic_choices.filter_question: graph[q.id].add(q.dynamic_choices.filter_question)
    visiting, done, cycles = set(), set(), set()
    def visit(node):
        if node in visiting: cycles.update(visiting); return
        if node in done: return
        visiting.add(node)
        for dependency in graph.get(node, ()):
            visit(dependency)
        visiting.remove(node); done.add(node)
    for node in graph: visit(node)
    return cycles

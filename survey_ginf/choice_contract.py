"""Stable codes and reusable choice lists for authored forms."""
import re


def choice_code(q, index):
    return q.choice_codes[index - 1] if q.choice_codes else f'o{index}'


def list_name(q):
    return f'shared_{q.choice_list}' if q.choice_list else f'opciones_{q.id}'


def choice_issues(q, questions):
    issues = []
    if not q.choice_codes and not q.choice_list:
        return issues
    if q.kind not in {'select_one', 'select_multiple', 'rank', 'select_one_from_file', 'select_multiple_from_file'} or q.dynamic_choices:
        return ['los códigos propios y listas compartidas requieren opciones locales']
    if q.choice_codes and (len(q.choice_codes) != len(q.choices) or len(set(q.choice_codes)) != len(q.choice_codes) or any(not re.fullmatch(r'[A-Za-z0-9_\-]{1,64}', code) for code in q.choice_codes)):
        issues.append('cada opción necesita un código único, de 1 a 64 letras, números, guiones o guiones bajos')
    if q.choice_list:
        if q.kind.endswith('_from_file') or q.filter_by:
            issues.append('las listas compartidas se usan en opciones internas sin filtro')
        signature = lambda item: (item.choices, item.choice_codes or [f'o{i}' for i in range(1, len(item.choices)+1)], {code:t.choices for code,t in item.translations.items() if t.choices})
        if any(signature(other) != signature(q) for other in questions if other.id != q.id and other.choice_list == q.choice_list):
            issues.append('las preguntas de una lista compartida deben tener las mismas opciones, códigos y traducciones')
    return issues

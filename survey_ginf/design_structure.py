"""Bounded module tree used for ordering and scope checks."""


def module_path(module_id, modules):
    by_id = {m.id: m for m in modules}
    path = []
    while module_id:
        if module_id not in by_id:
            raise ValueError('Seleccione un módulo contenedor existente.')
        if module_id in path:
            raise ValueError('Un módulo no puede contenerse a sí mismo ni formar ciclos.')
        path.append(module_id)
        if len(path) > 6:
            raise ValueError('La estructura admite hasta seis niveles de módulos.')
        module_id = by_id[module_id].parent
    return list(reversed(path))


def repeat_scope(module_id, modules):
    repeated = {m.id for m in modules if m.kind == 'repeat'}
    return next((key for key in reversed(module_path(module_id, modules)) if key in repeated), '')


def structure_events(design):
    """Parent questions precede its child modules; siblings retain design order."""
    if len({m.id for m in design.modules}) != len(design.modules):
        raise ValueError('Los identificadores de módulo deben ser únicos.')
    for m in design.modules: module_path(m.id, design.modules)
    for q in design.questions: module_path(q.module, design.modules)
    def walk(parent):
        for question in design.questions:
            if question.module == parent: yield 'question', question
        for module in design.modules:
            if module.parent == parent:
                yield 'begin', module
                yield from walk(module.id)
                yield 'end', module
    return list(walk(''))

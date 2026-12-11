"""Synchronous, browser-free operations shared by ArcGIS Pro tools.

Every operation writes into a new folder. Reviewed plans are checked against current
source hashes before materialization; no credentials are persisted in requests.
"""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import shutil
import uuid
import zipfile

from .metadata_management import save_json, read_json, digest


def folder(workspace, operation):
    result = Path(workspace).resolve() / (operation + '_' + uuid.uuid4().hex)
    result.mkdir(parents=True)
    return result


def package(root):
    from .district_policy import require_archive
    target = root / 'entrega.zip'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(root.rglob('*')):
            if path.is_file() and path != target:
                z.write(path, path.relative_to(root).as_posix())
    with zipfile.ZipFile(target) as z:
        require_archive(z)
    return {'directory': str(root), 'archive': str(target)}


def document(root, title):
    from .district_policy import prepare_report_dossier
    prepare_report_dossier(root, title, root.name)
    return package(root)


def table_preview(root, rows, name='VISTA_PREVIA.csv'):
    import pandas as pd
    from .io_utils import write_safe_csv
    path = root / name
    write_safe_csv(pd.DataFrame(rows or [{'estado':'Sin registros para mostrar'}]), path, index=False, encoding='utf-8-sig')
    return str(path)


def connect(request):
    from .arcgis_service import Survey123Service
    service = Survey123Service()
    try:
        if request.get('_token'):
            from arcgis.gis import GIS
            from arcgis.apps.survey123 import SurveyManager
            from .metadata_online import portal_url
            portal_url(SimpleNamespace(url=request['portal']))
            service.gis = GIS(request['portal'], token=request['_token'], referer=request.get('_referer',''))
            service.manager = SurveyManager(service.gis)
        else:
            service.connect(portal_url=request.get('portal', 'https://www.arcgis.com'), profile=request['profile'])
        from .metadata_online import portal_url
        portal_url(service.gis)
        if not service.gis.users.me:
            raise ValueError()
    except Exception:
        raise ValueError('No se pudo conectar. Inicie sesión en ArcGIS Pro o seleccione un perfil guardado válido.') from None
    return service


def design(request, root):
    from .survey_builder import SurveyDesign, Question, SurveyModule, assess, build_pilot
    from .connect_template import build_template
    data = read_json(Path(request['design'])) if request.get('design') else {}
    for key in ('title', 'purpose', 'author', 'accuracy', 'accuracy_reason', 'capture_target'):
        if request.get(key) not in (None, ''):
            data[key] = request[key]
    if not data:
        raise ValueError('Indique los datos del proyecto.')
    data.setdefault('manzana', True)
    if request.get('modules'):
        existing = {m['id']:m for m in data.get('modules',[])}
        data['modules'] = [{**existing.get(row[0],{}), **dict(id=row[0], label=row[1], kind=row[2] or 'group', parent=row[3] or '')} for row in request['modules']]
    if request.get('questions'):
        existing = {q['id']:q for q in data.get('questions',[])}
        data['questions'] = [{**existing.get(row[0],{}), **dict(id=row[0], label=row[1] or '', kind=row[2] or 'text', module=row[3] or '',
                                 required=bool(row[4]), choices=[v.strip() for v in (row[5] or '').split('|') if v.strip()])}
                             for row in request['questions']]
    for target, prop, value in request.get('properties', []):
        objects = [data] if target == 'proyecto' else [v for v in data.get('questions', []) + data.get('modules', []) if v['id'] == target]
        if len(objects) != 1 or prop in {'id', 'questions', 'modules'}:
            raise ValueError('Propiedad sin destino único o reservada: ' + str(target))
        try: objects[0][prop] = json.loads(value)
        except (ValueError, TypeError): objects[0][prop] = value
    if request.get('resources'):
        import base64
        resources={r['name']:r for r in data.get('resources',[])}
        for name in request['resources']:
            path=Path(name)
            if not 0<path.stat().st_size<=1_000_000:
                raise ValueError('Cada recurso debe ocupar entre 1 byte y 1 MB.')
            resources[path.name]=dict(name=path.name,content=base64.b64encode(path.read_bytes()).decode('ascii'))
        data['resources']=list(resources.values())
    model = SurveyDesign.model_validate(data)
    save_json(root / 'diseno.json', model.model_dump())
    report = assess(model)
    save_json(root / 'REVISION.json', report)
    preview = table_preview(root, [dict(bloque=q.module, identificador=q.id, pregunta=q.label, tipo=q.kind,
                         obligatoria=q.required, opciones=' | '.join(q.choices), condicion=q.relevant, calculo=q.calculation) for q in model.questions])
    if request['operation'] == 'review_design':
        return {**document(root, 'Revisión del diseño de encuesta'), 'preview_table':preview}
    if request['operation'] == 'template':
        result = build_template(model, root)
    else:
        if not report['can_export']:
            raise ValueError('El diseño tiene bloqueadores. Revise ' + str(root / 'REVISION.json'))
        result = build_pilot(model, root)
    output = root / result['id']
    return {'directory': str(output), 'archive': str(output / 'piloto.zip'), 'design': str(root / 'diseno.json'), 'preview_table':preview}


def adapt(request, root):
    from .survey_project import unpack_project, dependencies
    from .local_adaptation import inspect, adapt as adapt_book
    source = Path(request['source'])
    uploaded = source.read_bytes()
    if source.suffix.lower() == '.zip':
        data, assets, _ = unpack_project(uploaded)
    else:
        data, assets = uploaded, {}
    review = inspect(data)
    if request['operation'] == 'inspect_form':
        save_json(root / 'CAMPOS_EDITABLES.json', review)
        preview = table_preview(root, review['cells'], 'CAMPOS_EDITABLES.csv')
        return {**document(root, 'Inspección de XLSForm'), 'preview_table':preview}
    output, report = adapt_book(data, [dict(sheet=row[0], cell=row[1], value=row[2] or '') for row in request.get('changes', [])], request.get('rules', []))
    if request.get('complete_district'):
        from .district_template import complete_missing
        output, additions = complete_missing(output)
        report['district_additions'] = additions
    report['dependencies'] = dependencies(output, assets)
    report['prepared_by'] = request['author']
    (root / 'original.bin').write_bytes(uploaded)
    (root / 'form.xlsx').write_bytes(output)
    for name, content in assets.items():
        path = (root / name).resolve()
        if root.resolve() not in path.parents or name.casefold() in {'form.xlsx','original.bin','cambios.json','entrega.zip'}:
            raise ValueError('Archivo de apoyo fuera del proyecto.')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    save_json(root / 'CAMBIOS.json', report)
    from .district_policy import prepare_form_dossier
    prepare_form_dossier(root, root / 'form.xlsx', source.stem, root.name)
    return package(root)


def union_state(files):
    mapping = {hashlib.md5(str(Path(p).resolve()).encode()).hexdigest(): Path(p).resolve() for p in files}
    if len(mapping) != len(files):
        raise ValueError('No repita archivos de entrada.')
    return SimpleNamespace(id='arcgis_pro', files=mapping, file_info={}, file_names={k: p.name for k,p in mapping.items()})


def union(request, root):
    from .table_union import UnionPlan, catalog, assemble, materialize
    if request['operation'] == 'union_preview':
        state = union_state(request['files'])
        available = catalog(state)
        if available['errors']:
            raise ValueError(str(available['errors']))
        tables = [dict(file_id=t['file_id'], sheet=t['sheet'], columns={c:c for c in t['columns']}, x=t['x'], y=t['y'], crs=t['crs']) for t in available['tables']]
        for file_name, sheet, source, target in request.get('mapping', []):
            matches = [t for t in tables if str(state.files[t['file_id']]) == str(Path(file_name).resolve()) and t['sheet'] == sheet]
            if len(matches) != 1 or source not in matches[0]['columns']:
                raise ValueError('Correspondencia sin una tabla y columna únicas.')
            matches[0]['columns'][source] = target
        for file_name, sheet, x, y, crs in request.get('coordinates', []):
            matches = [t for t in tables if str(state.files[t['file_id']]) == str(Path(file_name).resolve()) and t['sheet'] == sheet]
            if len(matches) != 1:
                raise ValueError('Configuración espacial sin tabla única.')
            matches[0].update(x=x or '', y=y or '', crs=crs or '')
        plan = UnionPlan(tables=tables, same_entity=request.get('same_entity', False),
                         duplicates=request.get('duplicates', 'keep_all'), exclusion_reason=request.get('exclusion_reason', ''))
        _,_,summary = assemble(state, plan)
        save_json(root / 'PLAN_UNIFICACION.json', {'files': request['files'], 'plan': plan.model_dump(), 'token': summary['token']})
        save_json(root / 'VISTA_PREVIA.json', summary)
        preview = table_preview(root, summary['preview'])
        return {**document(root, 'Revisión de correspondencias y conciliación'), 'preview_table':preview}
    if not request.get('confirm'):
        raise ValueError('Revise el plan y confirme su aplicación.')
    reviewed = read_json(Path(request['plan']))
    state = union_state(reviewed['files'])
    plan = UnionPlan.model_validate(reviewed['plan'])
    target = SimpleNamespace(root=root, upload_dir=root / 'tablas', files={}, file_names={}, file_info={})
    target.upload_dir.mkdir()
    summary = materialize(state, target, plan, reviewed['token'])
    workbook = next(iter(target.files.values()))
    shutil.copy2(workbook, root / 'tabla_unificada.xlsx')
    from .district_policy import prepare_report_dossier, seal_product
    from .official_dictionary import write_dictionary
    prepare_report_dossier(root, 'Tabla unificada', root.name)
    write_dictionary(root / 'EXPEDIENTE_DISTRITAL', [{'name':'datos_unificados', 'count':summary['output_rows'],
        'fields':[{'name':c, 'storage':'Celda Excel; tipo por revisar'} for c in summary['columns']]}], scope='TABLA_UNIFICADA_SIN_NORMALIZACION')
    quality=root/'EXPEDIENTE_DISTRITAL/INFORME_CALIDAD.json'
    report=read_json(quality)
    report.update(alcance='Unificación con verificación por celdas; sin normalización geográfica automática.',
                  registros_entrada=summary['input_rows'],registros_salida=summary['output_rows'],conciliacion=summary['balanced'],
                  verificacion_celdas=summary['cell_verification'])
    save_json(quality,report)
    seal_product(root, 'TABLA_UNIFICADA')
    return package(root)


def metadata(request, root):
    from .metadata_management import asset, inspect_book, check_images, launch_job
    mode = request['mode']
    gdb = str(Path(request['gdb']).resolve())
    if Path(gdb).suffix.lower() not in {'.gdb', '.sde'} or not Path(gdb).exists():
        raise ValueError('Seleccione una geodatabase o conexión .sde existente.')
    book = Path(request['book']).resolve() if request.get('book') else root / 'plantilla.xlsx'
    if mode == 'export':
        book.write_bytes(asset('template'))
    else:
        inspect_book(book)
        check_images(book)
    inputs = {p.name:digest(p) for p in book.parent.iterdir() if p.is_file() and (p == book or p.suffix.lower() in {'.json','.png','.jpg','.jpeg'})}
    if mode == 'apply':
        if not request.get('confirm'):
            raise ValueError('Confirme la aplicación de la simulación revisada.')
        previous = Path(request['simulation']).resolve()
        receipt = read_json(previous / 'job.json')
        if (receipt.get('status'), receipt.get('mode'), receipt.get('gdb'), receipt.get('inputs'), receipt.get('selection')) != ('completed','simulate',gdb,inputs,request.get('selection','')):
            raise ValueError('El libro, los adjuntos o la selección cambiaron. Repita la simulación.')
        snapshot = previous / 'snapshot.json'
    else:
        snapshot = root / 'snapshot.json'
    output = root / 'resultados'; output.mkdir()
    job = dict(id=root.name, mode=mode, status='running', inputs=inputs, gdb=gdb, selection=request.get('selection',''))
    config = dict(mode=mode, book=str(book), gdb=gdb, selection=job['selection'], output=str(output), response=str(root/'response.json'), snapshot=str(snapshot))
    launch_job(root, job, config)
    if job['status'] != 'completed':
        raise ValueError('No se confirmó el intercambio. Revise ' + str(root/'job.json'))
    return {'directory':str(root), 'archive':str(root/'resultado.zip')}


def online(request, root):
    service = connect(request)
    operation = request['operation']
    if operation == 'online_catalog':
        from .metadata_online import search_items
        data = search_items(service.gis, service.gis.users.me.username, request.get('text',''), request.get('scope','mine'), int(request.get('start',1)))
        save_json(root/'ELEMENTOS.json',data)
        preview = table_preview(root,data['items'],'ELEMENTOS.csv')
        return {**document(root, 'Elementos accesibles de ArcGIS Online'), 'preview_table':preview}
    ids = request['item_ids']
    if not ids or len(ids)>100 or len(set(ids)) != len(ids):
        raise ValueError('Seleccione entre 1 y 100 identificadores distintos.')
    import re
    if any(not re.fullmatch('[a-fA-F0-9]{32}', ident) for ident in ids):
        raise ValueError('Identificador ArcGIS inválido.')
    if operation == 'online_xml':
        from .metadata_online import export_online
        items = []
        for ident in ids:
            item = service.gis.content.get(ident)
            if not item:
                raise ValueError('Elemento inexistente o no accesible: ' + ident)
            items.append(dict(id=ident,title=item.title,owner=item.owner,type=item.type))
        job = dict(id=root.name,mode='online_xml',status='running',total=len(items))
        export_online(root,job,service.gis,items)
        if not job.get('package_sha256'):
            raise ValueError('No se pudo preparar el paquete. Revise '+str(root/'job.json'))
        return dict(directory=str(root),archive=str(root/'resultado.zip'),status=job['status'])
    for ident in ids:
        output = root / ident; output.mkdir()
        if operation == 'survey_responses':
            from .survey_responses import download_responses
            _,report=download_responses(service,ident,output)
            save_json(output/'ORIGEN_RESPUESTAS.json',report)
        elif operation == 'survey_project':
            (output/'proyecto.zip').write_bytes(service.download_editable_project(ident))
        else:
            raise ValueError('Operación Online no admitida.')
    return document(root, 'Descarga de formularios o respuestas Survey123')


def edit_metadata(request, root):
    from .metadata_management import asset, inspect_book
    from .metadata_engine.libro import Book, COLUMNS, N, REL
    from lxml import etree as X
    import posixpath
    import re
    source = Path(request['book']) if request.get('book') else root / 'plantilla.xlsx'
    if not request.get('book'):
        source.write_bytes(asset('template'))
    book = Book(source)
    edits = {}; seen = set()
    for sheet, address, value in request.get('edits', []):
        match = re.fullmatch(r'([A-Z]+)([0-9]+)', address or '')
        if (sheet not in COLUMNS or not match or match[1] not in COLUMNS[sheet]
            or not 5 <= int(match[2]) <= book.capacity[sheet]+4 or (sheet,address) in seen):
            raise ValueError('Edite únicamente celdas de entrada desde la fila 5, sin duplicarlas.')
        seen.add((sheet,address)); edits.setdefault(sheet,[]).append((address,value or ''))
    with zipfile.ZipFile(source) as archive:
        wb=X.fromstring(archive.read('xl/workbook.xml'))
        rels={r.get('Id'):r.get('Target') for r in X.fromstring(archive.read('xl/_rels/workbook.xml.rels'))}
        replacements={}
        for sheet in wb.find(N+'sheets'):
            if sheet.get('name') not in edits:continue
            target=rels[sheet.get(REL+'id')]
            path=target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/'+target)
            tree=X.fromstring(archive.read(path));cells={c.get('r'):c for c in tree.iter(N+'c')}
            for address,value in edits[sheet.get('name')]:
                if address not in cells or cells[address].find(N+'f') is not None:
                    raise ValueError('La celda no existe o contiene una fórmula protegida.')
                if len(value)>32767:raise ValueError('Texto demasiado largo para Excel.')
                cell=cells[address]
                for child in list(cell):cell.remove(child)
                cell.set('t','inlineStr')
                X.SubElement(X.SubElement(cell,N+'is'),N+'t').text=value
            replacements[path]=X.tostring(tree)
        output=root/'libro.xlsx'
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as target:
            for member in archive.infolist():target.writestr(member,replacements.get(member.filename,archive.read(member.filename)))
    baseline=source.with_suffix('.base.json')
    if baseline.is_file():shutil.copy2(baseline,output.with_suffix('.base.json'))
    for image in source.parent.iterdir():
        if image.is_file() and image.suffix.lower() in {'.png','.jpg','.jpeg'}:shutil.copy2(image,root/image.name)
    save_json(root/'REVISION_LIBRO.json',inspect_book(output))
    from openpyxl import load_workbook
    workbook=load_workbook(output,read_only=True,data_only=False)
    cells=[]
    try:
        for name,columns in COLUMNS.items():
            for row in workbook[name].iter_rows(min_row=5):
                for cell in row:
                    if cell.value is not None and cell.column_letter in columns:
                        cells.append(dict(hoja=name,celda=cell.coordinate,valor=str(cell.value)))
    finally:workbook.close()
    preview=table_preview(root,cells,'CELDAS_METADATOS.csv')
    return {**document(root,'Libro de metadatos editado desde ArcGIS Pro'),'preview_table':preview}


def execute(request):
    operation = request['operation']
    root = folder(request['workspace'], operation)
    if operation in {'create_design','review_design','template'}:
        return design(request,root)
    if operation in {'inspect_form','adapt_form'}:
        return adapt(request,root)
    if operation in {'union_preview','union_apply'}:
        return union(request,root)
    if operation == 'metadata':
        return metadata(request,root)
    if operation in {'online_catalog','online_xml','survey_responses','survey_project'}:
        return online(request,root)
    if operation == 'edit_metadata':
        return edit_metadata(request,root)
    if operation == 'import_design':
        from .design_import import import_xlsform
        model=import_xlsform(Path(request['source']).read_bytes())
        save_json(root/'diseno.json',model.model_dump())
        return document(root,'Diseño importado para edición')
    if operation == 'dictionary':
        from .district_policy import prepare_report_dossier, seal_product
        from .official_dictionary import write_dictionary
        prepare_report_dossier(root,'Diccionario de datos',root.name)
        write_dictionary(root/'EXPEDIENTE_DISTRITAL',request['datasets'],request.get('domains',[]),scope='ESQUEMA_LEIDO_EN_ARCGIS_PRO')
        quality=root/'EXPEDIENTE_DISTRITAL/INFORME_CALIDAD.json'
        report=read_json(quality);report['alcance']='Esquema físico leído en ArcGIS Pro; definiciones y autorización institucional pendientes.'
        save_json(quality,report)
        seal_product(root,'DICCIONARIO_DE_DATOS')
        return package(root)
    raise ValueError('Operación no admitida.')

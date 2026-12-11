"""Loaded into the Python toolbox namespace: all interaction is geoprocessing UI."""

def field(key, label, datatype='GPString', required=False, default=None, choices=None, multi=False, columns=None):
    return dict(key=key,label=label,type=datatype,required=required,default=default,choices=choices,multi=multi,columns=columns)

PROJECT = [field('design','Diseño guardado para editar (opcional)','DEFile'),
           field('title','Título de la encuesta'),field('purpose','Propósito'),field('author','Responsable'),
           field('accuracy','Precisión máxima GPS aprobada (metros)','GPDouble',default=5),
           field('accuracy_reason','Justificación de la precisión del proyecto'),
           field('capture_target','Destino',default='FIELD',choices=['FIELD','MOBILE','WEB','HYBRID']),
           field('modules','Bloques y repeticiones','GPValueTable',columns=[['GPString','ID m_nombre'],['GPString','Título'],['GPString','group o repeat'],['GPString','ID del bloque padre']]),
           field('questions','Preguntas','GPValueTable',columns=[['GPString','ID q_nombre'],['GPString','Texto'],['GPString','Tipo'],['GPString','ID del bloque'],['GPBoolean','Obligatoria'],['GPString','Opciones separadas por |']]),
           field('properties','Opciones avanzadas: destino proyecto, q_nombre o m_nombre','GPValueTable',columns=[['GPString','Destino'],['GPString','Propiedad'],['GPString','Valor (texto o JSON)']]),
           field('resources','Archivos de apoyo (nombres user_..., máximo 1 MB cada uno)','DEFile',multi=True)]
AUTH = [field('profile','Perfil ArcGIS guardado (vacío: sesión activa de ArcGIS Pro)'),
        field('portal','Portal del perfil',default='https://www.arcgis.com')]
ITEMS = [field('catalog','ELEMENTOS.json de la búsqueda (para elegir por nombre)','DEFile'),
         field('item_ids','Seleccione elementos (o indique sus ID si no usa catálogo)','GPString',True,multi=True)]
BOOK = [field('gdb','Geodatabase o conexión .sde','DEWorkspace',True),
        field('book','Libro de metadatos y archivos de apoyo en la misma carpeta','DEFile',True),
        field('selection','Nombre de capa o tabla (vacío: todas)')]
SPECS_NATIVE = [
 ('ImportarDiseno','Importar XLSForm al diseño editable','Encuestas','import_design',[field('source','XLSForm para importar','DEFile',True)]),
 ('CrearEncuesta','Crear o editar encuesta con preguntas y bloques','Encuestas','create_design',PROJECT),
 ('CrearPlantilla','Crear plantilla oficial con base distrital','Encuestas','template',PROJECT[:7]),
 ('RevisarDiseno','Revisar diseño y requisitos antes de generar','Encuestas','review_design',PROJECT),
 ('InspeccionarFormulario','Consultar campos y textos editables del XLSForm','Adaptación','inspect_form',[field('source','XLSForm o proyecto ZIP','DEFile',True)]),
 ('AdaptarFormulario','Adaptar formulario conservando preguntas y recursos','Adaptación','adapt_form',[
     field('source','XLSForm o proyecto ZIP','DEFile',True),field('author','Responsable',required=True),
     field('complete_district','Agregar únicamente campos distritales faltantes','GPBoolean',default=True),
     field('changes','Cambios de textos (consulte primero los campos editables)','GPValueTable',columns=[['GPString','Hoja'],['GPString','Celda, por ejemplo C2'],['GPString','Texto nuevo']]),
     field('rules','Reglas avanzadas en JSON (opcional)')]),
 ('RevisarUnificacion','Revisar unificación y correspondencias de columnas','Unificación','union_preview',[
     field('files','Archivos para unificar (Excel, CSV o ZIP Shapefile)','DEFile',True,multi=True),
     field('same_entity','Confirmo que las tablas representan la misma clase de registro','GPBoolean',default=False),
     field('mapping','Cambiar correspondencias (las demás columnas se conservan)','GPValueTable',columns=[['DEFile','Archivo'],['GPString','Hoja (AUTO para CSV)'],['GPString','Columna original'],['GPString','Columna final']]),
     field('coordinates','Coordenadas y sistema de referencia por tabla','GPValueTable',columns=[['DEFile','Archivo'],['GPString','Hoja'],['GPString','Campo X'],['GPString','Campo Y'],['GPString','CRS, por ejemplo EPSG:9377']]),
     field('duplicates','Tratamiento de duplicados',default='keep_all',choices=['keep_all','remove_exact']),
     field('exclusion_reason','Justificación si retira duplicados')]),
 ('UnificarTablas','Generar una sola tabla desde el plan revisado','Unificación','union_apply',[
     field('plan','PLAN_UNIFICACION.json de la revisión','DEFile',True),field('confirm','Revisé la vista previa y las correspondencias','GPBoolean',default=False)]),
 ('ExportarMetadatosExcel','Exportar metadatos de geodatabase a Excel','Metadatos','metadata',BOOK[:1]+BOOK[2:]),
 ('SimularMetadatos','Simular cambios de Excel sin modificar la geodatabase','Metadatos','metadata',BOOK),
 ('AplicarMetadatos','Aplicar únicamente la simulación revisada','Metadatos','metadata',BOOK+[
     field('simulation','Carpeta de la simulación completada','DEFolder',True),field('confirm','Revisé los cambios y autorizo aplicarlos','GPBoolean',default=False)]),
 ('ConsultarPortal','Buscar elementos accesibles de ArcGIS Online','ArcGIS Online','online_catalog',AUTH+[
     field('text','Título o ID para buscar'),field('scope','Contenido',default='mine',choices=['mine','organization']),field('start','Primer resultado (paginación de 50)','GPLong',default=1)]),
 ('DescargarXMLOnline','Descargar XML de elementos de ArcGIS Online','ArcGIS Online','online_xml',AUTH+ITEMS),
 ('DescargarSurvey','Descargar proyectos editables de Survey123','ArcGIS Online','survey_project',AUTH+ITEMS),
 ('DescargarRespuestas','Descargar respuestas Survey123 para unificación','ArcGIS Online','survey_responses',AUTH+ITEMS),
 ('EditarLibroMetadatos','Crear o editar libro de metadatos desde parámetros','Metadatos','edit_metadata',[
     field('book','Libro existente (vacío: plantilla oficial suministrada)','DEFile'),
     field('edits','Celdas de entrada; no modifica fórmulas','GPValueTable',columns=[['GPString','Hoja'],['GPString','Celda, por ejemplo B5'],['GPString','Valor']])]),
 ('GenerarDiccionario','Generar diccionario FO-GINF-041 de capas y tablas','Diccionarios','dictionary',[
     field('tables','Capas o tablas de ArcGIS','GPTableView',True,multi=True)]),
]

class NativeTool:
    spec = None
    def __init__(self):
        self.label = self.spec[1]
        self.category = self.spec[2]
        self.description = ('Se ejecuta directamente desde ArcGIS Pro sin abrir navegador. Seleccione entradas, '
                            'revise los parámetros y consulte la carpeta de salida. Conserva el expediente distrital '
                            'y no sustituye la aprobación institucional. La ayuda de la caja incluye el flujo completo.')
    def getParameterInfo(self):
        params = runtime_parameters()
        for spec in self.spec[4]:
            p = parameter(spec['label'],spec['key'],spec['type'],spec['required'],spec['multi'])
            if spec['columns']:
                p.columns = spec['columns']
                if spec['key']=='modules':
                    p.filters[2].type='ValueList';p.filters[2].list=['group','repeat']
                if spec['key']=='questions':
                    p.filters[2].type='ValueList'
                    p.filters[2].list=['text','integer','decimal','select_one','select_multiple','date','time','dateTime','image','note','audio','file','barcode','range','rank','geopoint','geotrace','geoshape','calculate','hidden','username','email','start','end','deviceid','select_one_from_file','select_multiple_from_file']
                if spec['key']=='edits':
                    p.filters[0].type='ValueList';p.filters[0].list=['Entrada','Contactos','Perfiles','Lotes','Excepciones','Extras','Campos','Dominios']
                if spec['key']=='properties' and (ROOT/'DISENO_SCHEMA.json').is_file():
                    schema=json.loads((ROOT/'DISENO_SCHEMA.json').read_text(encoding='utf-8'))
                    properties=set(schema['properties'])-{'questions','modules'}
                    for key in ['Question','SurveyModule']:properties.update(schema['$defs'][key]['properties'])
                    p.filters[1].type='ValueList';p.filters[1].list=sorted(properties-{'id'})
            if spec['choices']:
                p.filter.type='ValueList';p.filter.list=spec['choices']
            if spec['default'] is not None:
                p.value=spec['default']
            params.append(p)
        output = arcpy.Parameter(displayName='Carpeta de resultados',name='result_folder',datatype='DEFolder',parameterType='Derived',direction='Output')
        params.append(output)
        params.append(arcpy.Parameter(displayName='Tabla de revisión',name='preview_table',datatype='DETable',parameterType='Derived',direction='Output'))
        return params
    def updateParameters(self, parameters):
        if self.spec[3] in {'online_xml','survey_project','survey_responses'}:
            params={spec['key']:p for p,spec in zip(parameters[2:],self.spec[4])}
            catalog=params['catalog']
            if catalog.altered and not catalog.hasBeenValidated:
                try:
                    items=json.loads(Path(catalog.valueAsText).read_text(encoding='utf-8'))['items'] if catalog.valueAsText else []
                    params['item_ids'].filter.type='ValueList'
                    params['item_ids'].filter.list=[row['title']+' ['+row['id']+']' for row in items
                        if self.spec[3]=='online_xml' or row['type']=='Form']
                    params['item_ids'].value=None
                except (ValueError,OSError,KeyError):
                    catalog.setErrorMessage('Seleccione el ELEMENTOS.json de una búsqueda completada.')
            return
        if self.spec[3] not in {'create_design','review_design','template'}:
            return
        selected=parameters[2]
        if selected.altered and not selected.hasBeenValidated and selected.valueAsText:
            try:
                data=json.loads(Path(selected.valueAsText).read_text(encoding='utf-8'))
                for p,spec in zip(parameters[2:],self.spec[4]):
                    key=spec['key']
                    if key=='modules':
                        p.values=[[m['id'],m['label'],m.get('kind','group'),m.get('parent','')] for m in data.get(key,[])]
                    elif key=='questions':
                        p.values=[[q['id'],q['label'],q['kind'],q.get('module',''),q.get('required',True),' | '.join(q.get('choices',[]))] for q in data.get(key,[])]
                    elif key in data and key not in {'design','properties','resources'}:
                        p.value=data[key]
            except (ValueError,OSError,KeyError):
                selected.setErrorMessage('El archivo no es un diseño válido de Survey GINF.')
    def execute(self, parameters, messages):
        request = {'operation':self.spec[3], 'workspace':parameters[1].valueAsText}
        for p,spec in zip(parameters[2:],self.spec[4]):
            if spec['type']=='GPValueTable':
                request[spec['key']]=[[str(value).lower()=='true' if column[0]=='GPBoolean'
                                       else ('' if value is None else str(value))
                                       for value,column in zip(row,spec['columns'])] for row in (p.values or [])]
            elif spec['multi']:
                request[spec['key']]=[str(v) for v in (p.values or [])]
            elif spec['type']=='GPBoolean':
                request[spec['key']]=(p.valueAsText or '').lower()=='true'
            elif spec['type'] in {'GPLong','GPDouble'} and p.valueAsText:
                request[spec['key']]=(int if spec['type']=='GPLong' else float)(p.valueAsText)
            elif p.valueAsText:
                request[spec['key']]=p.valueAsText
        if request.get('rules'):
            request['rules']=json.loads(request['rules'])
        if request.get('item_ids'):
            import re
            request['item_ids']=[re.search(r'\[([a-fA-F0-9]{32})\]$',value).group(1)
                                 if re.search(r'\[([a-fA-F0-9]{32})\]$',value) else value for value in request['item_ids']]
        if self.spec[2]=='ArcGIS Online' and not request.get('profile'):
            token=arcpy.GetSigninToken()
            if not token:
                raise ValueError('Inicie sesión en ArcGIS Pro o indique un perfil guardado.')
            request['_token']=token['token']
            request['_referer']=token.get('referer','')
            request['portal']=arcpy.GetActivePortalURL()
        if self.spec[3]=='metadata':
            request['mode']={'ExportarMetadatosExcel':'export','SimularMetadatos':'simulate','AplicarMetadatos':'apply'}[self.spec[0]]
        if self.spec[3]=='dictionary':
            request['datasets']=[];request['domains']=[]
            types={'String':'Texto/String','SmallInteger':'Entero corto/Short integer','Integer':'Entero largo/Long integer','Single':'Flotante/Float','Double':'Doble/Double','Date':'Fecha/Date'}
            for table in request.pop('tables'):
                desc=arcpy.Describe(table)
                fields=[dict(name=f.name,alias=f.aliasName,type=types.get(f.type,'Seleccione'),length=f.length,
                             nullable=f.isNullable,storage=f.type,domain=f.domain) for f in arcpy.ListFields(table)]
                workspace=Path(desc.catalogPath)
                while workspace.parent!=workspace and workspace.suffix.lower() not in {'.gdb','.sde'}:workspace=workspace.parent
                if workspace.suffix.lower() in {'.gdb','.sde'}:
                    domains={d.name:d for d in arcpy.da.ListDomains(str(workspace))}
                    for f in fields:
                        domain=domains.get(f['domain'])
                        if domain is not None and domain.domainType=='CodedValue':
                            f['domain']=workspace.stem+':'+domain.name
                            for code,label in domain.codedValues.items():
                                entry=dict(name=f['domain'],code=str(code),label=str(label),type=types.get(domain.type,'Seleccione'))
                                if entry not in request['domains']:request['domains'].append(entry)
                        elif domain is not None:
                            f['notes']='Dominio de rango: '+str(domain.range)
                request['datasets'].append(dict(name=desc.name,container=desc.catalogPath,fields=fields,
                    count=int(arcpy.management.GetCount(table)[0]),notes='Verificar finalidad, responsable, CRS y autorización institucional.'))
        result=json.loads(command(parameters,['native'],payload=request).strip().splitlines()[-1])
        parameters[-2].value=result['directory']
        if result.get('preview_table'):
            parameters[-1].value=result['preview_table']
        arcpy.AddMessage('Resultado: '+result['directory'])
        if request.get('mode')=='apply':
            arcpy.AddMessage('Cambios guardados. Actualice la vista de metadatos del Catálogo para descartar su copia en caché.')
        if result.get('status')=='failed':
            arcpy.AddWarning('Hay elementos pendientes. Revise job.json antes de utilizar las descargas parciales.')

NATIVE_TOOLS=[]
for spec in SPECS_NATIVE:
    native=type(spec[0],(NativeTool,),{'spec':spec,'__module__':__name__})
    globals()[spec[0]]=native
    NATIVE_TOOLS.append(native)
del native  # ArcGIS uses global bindings as tool names; do not keep a second alias.

"""Correspondencia de hojas V9.1 y metadatos nativos. Las rutas identifican valores individuales."""
from datetime import date, datetime
import re
from lxml import etree as XML

TOPICS = """Actividad agropecuaria|Ecosistema|Límites políticos|Climatología / Meteorología / Atmósfera|Economía|Altitud|Medio ambiente|Información geocientífica|Salud|Sensores remotos / Mapas base / Cobertura terrestre|Infraestructura militar|Aguas continentales|Geoposicionamiento|Océanos|Planeación / Catastro|Sociedad|Construcciones / Estructuras|Transporte|Servicios""".split('|')
STATUS = 'Completo|Archivo histórico|Obsoleto|En proceso|Planeado|Requerido|En desarrollo'.split('|')
FREQ = 'Continuo|Diario|Semanal|Quincenal|Mensual|Trimestral|Semestral|Anual|Según necesidad|Irregular|No planeado|Desconocido'.split('|')
ROLES = 'Proveedor del recurso|Custodio|Propietario|Usuario|Distribuidor|Creador|Punto de contacto|Investigador principal|Procesador|Publicador|Autor'.split('|')
DATA='dataIdInfo/'
DQ='dqInfo/'
ADDR='rpCntInfo/cntAddress/'
CONTACT=['rpIndName','rpOrgName','rpPosName',ADDR+'eMailAdd',ADDR+'@addressType',ADDR+'delPoint',ADDR+'city',ADDR+'adminArea',ADDR+'country','rpCntInfo/cntPhone/voiceNum']
PROFILE={'D':DATA+'dataExt/exDesc','E':DATA+'idCredit','F':DATA+'resConst/Consts/useLimit','G':DATA+'idStatus/ProgCd/@value','H':DATA+'resMaint/maintFreq/MaintFreqCd/@value'}
SCALE=DATA+'dataScale/equScale/rfDenom'
DATE=DATA+'idCitation/date/createDate'
LINEAGE=DQ+'dataLineage/statement'
TITLE=DATA+'idCitation/resTitle'
PURPOSE=DATA+'idPurp'
ABSTRACT=DATA+'idAbs'
QUALITY='measResult/ConResult/'
FORMAT='distInfo/distFormat'
ENTITY='eainfo/detailed'
ROLE='role/RoleCd/@value'
CONTENT='Esri/DataProperties/itemProps/imsContentType'

def text(value):
    if value is None: return ''
    if isinstance(value,(datetime,date)): return value.isoformat()[:10]
    return str(value).strip()

def code(values,value):
    if not value: return ''
    if value not in values: raise ValueError('Valor fuera de catálogo: '+str(value))
    return str(values.index(value)+1).zfill(3)

def label(values,value):
    return values[int(value)-1] if value.isdigit() and 0<int(value)<=len(values) else ''

def parse(xml):
    root=XML.fromstring((xml or '<metadata/>').encode('utf-8'),XML.XMLParser(resolve_entities=False,no_network=True))
    if root.tag!='metadata': raise ValueError('Se esperaba XML nativo de ArcGIS.')
    return root

def get(root,path):
    parts=path.split('/@')
    if len(parts)==2:
        el=root.find(parts[0])
        return el.get(parts[1],'') if el is not None else ''
    return root.findtext(path) or ''

def change(root,path,value):
    """Rutas internas con índices XPath desde uno. Conserva elementos hermanos y atributos."""
    node=root
    for token in path.split('/'):
        if token.startswith('@'):
            node.set(token[1:],value)
            return
        match=re.fullmatch(r'([A-Za-z0-9_]+)(?:\[(\d+)\])?',token)
        tag,order=match.groups()
        number=int(order or 1)
        existing=node.findall(tag)
        while len(existing)<number: existing.append(XML.SubElement(node,tag))
        node=existing[number-1]
    node.text=value

def repeated(root,path):
    # XPath aplica el índice al hijo dentro de su padre, no al conjunto global.
    parent,sep,tag=path.rpartition('/')
    if not sep or all('[' in part or len(root.findall('/'.join(parent.split('/')[:i+1])))<=1
                      for i,part in enumerate(parent.split('/'))):
        return [f'{path}[{i}]' for i in range(1,len(root.findall(path))+1)]
    parents=['']
    for part in parent.split('/'):
        next_parents=[]
        for prefix in parents:
            current=prefix+part
            if '[' in part:
                if root.find(current) is not None:next_parents.append(current+'/')
            else:
                matches=root.findall(current)
                next_parents.extend((current if len(matches)==1 else f'{current}[{i}]')+'/' for i in range(1,len(matches)+1))
        parents=next_parents
    return [f'{prefix}{tag}[{i}]' for prefix in parents for i in range(1,len(root.findall(prefix+tag))+1)]

class Plan:
    def __init__(self,root):
        self.root=root
        self.values={}
        self.warnings=[]
        self.thumbnail=''
    def set(self,path,value):
        value=text(value)
        if value:
            if path in self.values and self.values[path]!=value: raise ValueError('Dos valores para '+path)
            self.values[path]=value
    def group(self,path,identifier,value,alternate=''):
        for p in repeated(self.root,path):
            if get(self.root,p+'/'+identifier)==value or (alternate and get(self.root,p+'/'+alternate)==value): return p
        for p,v in self.values.items():
            if p.startswith(path+'[') and p.endswith('/'+identifier) and v==value: return p[:-(1+len(identifier))]
        index=len(self.root.findall(path))+1
        while any(k.startswith(f'{path}[{index}]/') for k in self.values): index+=1
        key=f'{path}[{index}]'
        self.set(key+'/'+identifier,value)
        return key
    def terms(self,group,values,thesaurus=''):
        path=DATA+group
        if thesaurus:
            path=self.group(path,'thesaName/resTitle',thesaurus)
        else:
            available=[p for p in repeated(self.root,path) if not get(self.root,p+'/thesaName/resTitle')]
            path=available[0] if available else f'{path}[{len(self.root.findall(path))+1}]'
        for word in terms(values):
            if not any(get(self.root,p)==word for p in repeated(self.root,path+'/keyword')):
                index=len(self.root.findall(path+'/keyword'))+1
                while f'{path}/keyword[{index}]' in self.values:
                    if self.values[f'{path}/keyword[{index}]']==word: break
                    index+=1
                self.set(f'{path}/keyword[{index}]',word)

def terms(value):
    return [s.strip() for s in text(value).split(',') if s.strip()]

def rowvals(row,cols):
    return [row.get(c,'') for c in cols]

def prep(root,entry,profile,override,extras,fields,domains,contacts,types):
    plan=Plan(root)
    v=lambda c:text(override.get(c))
    setv=plan.set
    setv(TITLE,entry.get('B'))
    summary=text(entry.get('C')); abstract=text(entry.get('D'))
    if v('I') and (not v('I').isascii() or not v('I').isdigit() or int(v('I'))<1):
        raise ValueError('La escala debe ser un denominador entero positivo.')
    for key in ('H','R'):
        if v(key):date.fromisoformat(v(key))
    generation=v('R') or v('H')
    if generation:
        try: generation=date.fromisoformat(generation[:10]).strftime('%d/%m/%Y')
        except ValueError: raise ValueError('Fecha inválida: '+generation)
    def added(base,pairs):
        if not base:return ''
        return base+''.join('\n'+key+' '+value+'.' for key,value in pairs if value and key.casefold() not in base.casefold())
    setv(PURPOSE,added(summary,[('Geometría:',v('G')),('Proyecto:',text(profile.get('C'))),('Fecha de generación:',generation),('Escala:',('1:'+v('I')) if v('I') else ''),('Tamaño de píxel:',v('O'))]))
    setv(ABSTRACT,added(abstract,[('Cobertura:',text(profile.get('D'))),('Escala:',('1:'+v('I')) if v('I') else ''),('Cambios:',v('P'))]))
    for c,path in PROFILE.items():
        val=text(profile.get(c))
        setv(path,code(STATUS if c=='G' else FREQ,val) if c in 'GH' else val)
    setv(DATE,v('H'));setv(SCALE,v('I'));setv(LINEAGE,v('L'))
    if v('K'):plan.terms('themeKeys',v('K'))
    if profile.get('I'):plan.terms('discKeys',profile['I'],'Temáticas MinTIC')
    if profile.get('J') and profile['J']!='No aplica':plan.terms('otherKeys',profile['J'],'Esquema Geodatabase Corporativa')
    def topic(val):
        if not val:return
        category=code(TOPICS,val)
        containers=repeated(root,DATA+'tpCat')
        for container in containers:
            if any(get(root,q+'/@value')==category for q in repeated(root,container+'/TopicCatCd')):return
        preferred=containers[-1] if containers else DATA+'tpCat'
        plan.group(preferred+'/TopicCatCd','@value',category)
    used=set()
    def occurrence(path,match_key,match_value,detail_key,detail_value):
        candidates=[q for q in repeated(root,path) if q not in used and get(root,q+'/'+match_key)==match_value]
        same=[q for q in candidates if get(root,q+'/'+detail_key)==text(detail_value)]
        if same:target=same[0]
        elif candidates:target=candidates[0]
        else:
            index=len(root.findall(path))+1
            while f'{path}[{index}]' in used:index+=1
            target=f'{path}[{index}]'
        used.add(target)
        setv(target+'/'+match_key,match_value)
        return target
    def fmt(name,version,content):
        if name:
            p=occurrence(FORMAT,'formatName',name,'formatVer',version)
            setv(p+'/formatVer',version);setv(p+'/formatInfo',content)
    def party(path,ident,role):
        if not ident:return
        if ident not in contacts:raise ValueError('Contacto inexistente: '+ident)
        rec=contacts[ident]
        role_value=code(ROLES,role)
        if not role_value:raise ValueError('Falta el rol de contacto: '+str(ident))
        full_name=text(rec.get('C'))
        organization=text(rec.get('D'))
        email=text(rec.get('F')).casefold()
        if not full_name and not organization:raise ValueError('Falta nombre o institución del contacto '+str(ident))
        candidates=[q for q in repeated(root,path) if q not in used and get(root,q+'/'+ROLE)==role_value
                    and get(root,q+'/rpIndName')==full_name]
        exact=[q for q in candidates if get(root,q+'/'+CONTACT[3]).casefold()==email and get(root,q+'/rpOrgName')==organization]
        if exact:p=exact[0]
        elif len(candidates)==1 and (get(root,candidates[0]+'/rpOrgName')==organization or
                                     (email and get(root,candidates[0]+'/'+CONTACT[3]).casefold()==email)):p=candidates[0]
        else:
            index=len(root.findall(path))+1
            while f'{path}[{index}]' in used:index+=1
            p=f'{path}[{index}]'
        used.add(p)
        setv(p+'/'+ROLE,code(ROLES,role))
        for c,key in zip('CDEFGHIJKL',CONTACT):setv(p+'/'+key,rec.get(c))
    def quality(kind,explanation,passed=''):
        if not explanation and not passed:return
        if kind not in types: raise ValueError('Tipo de calidad sin traducción: '+kind)
        setv(DQ+'dqScope/scpLvl/ScopeCd/@value','005')
        p=occurrence(DQ+'report','@type',types[kind],QUALITY+'conExpl',explanation)+'/'+QUALITY
        setv(p+'conExpl',explanation)
        if passed:setv(p+'conPass',{'Sí':'true','No':'false'}[passed])
    quality('Consistencia topológica',v('M'),v('Q'));topic(v('J'))
    fmt(*rowvals(profile,'PQR'))
    for col,role,path in [('K','Propietario',DATA+'idCitation/citRespParty'),('L','Autor',DATA+'idCitation/citRespParty'),('M','Autor','mdContact'),('N',profile.get('O'),DATA+'idPoC')]:
        party(path,profile.get(col),role)
    for rec in extras:
        kind,val,detail,content=rowvals(rec,'BCDE')
        if kind=='Entidad':
            setv(ENTITY+'/enttyp/enttypd',val);setv(ENTITY+'/enttyp/enttypds',detail)
        elif kind=='Formato':fmt(val,detail,content)
        elif kind=='Etiquetas':plan.terms('searchKeys',val)
        elif kind=='Categoría ISO':topic(val)
        elif kind=='Calidad adicional':quality(val,detail)
        elif kind=='Tipo de contenido':
            val=text(val)
            native=val if re.fullmatch(r'[0-9]{3}',val) else types.get('contenido:'+val.casefold())
            if native:setv(CONTENT,native)
            else:plan.warnings.append('Tipo de contenido para verificar en ArcGIS: '+val)
        elif kind=='Miniatura externa':plan.thumbnail=val
        elif kind in ('Contacto de citación','Contacto del recurso'):party(DATA+('idPoC' if kind.endswith('recurso') else 'idCitation/citRespParty'),val,detail)
        elif kind=='Otra palabra clave':
            groups={'lugar':'placeKeys','place':'placeKeys','temporal':'tempKeys','tema':'themeKeys','temática':'themeKeys','disciplina':'discKeys','estrato':'stratKeys','otra':'otherKeys','otras':'otherKeys','':'otherKeys'}
            if text(detail).casefold() in groups:plan.terms(groups[text(detail).casefold()],val,content)
            else:plan.warnings.append('Tipo de palabra clave para revisión: '+text(detail)+' — '+text(val))
        elif kind:plan.warnings.append('Revisión manual en Extras: '+str(kind)+' — '+str(val))
    if (fields or domains or any(row.get('B')=='Entidad' for row in extras)) and len(root.findall(ENTITY))>1:
        raise ValueError('XML con varias entidades. Revise el diccionario en ArcGIS para identificar la entidad de destino.')
    for rec,is_field in [(r,True) for r in fields]+[(r,False) for r in domains]:
        name=text(rec.get('B'))
        if not name: raise ValueError('Nombre de atributo vacío')
        p=plan.group(ENTITY+'/attr','attrlabl',name)
        if is_field:
            for c,k in [('C','attrdef'),('D','attrdefs'),('E','attrdomv/udom')]:setv(p+'/'+k,rec.get(c))
        else:
            code_value=text(rec.get('D'))
            if not code_value:raise ValueError('Código de dominio o subtipo vacío en '+name)
            options=[q for dom in repeated(root,p+'/attrdomv') for q in repeated(root,dom+'/edom')]
            existing=next((q for q in options if get(root,q+'/edomv')==code_value),None)
            if existing:p=existing
            else:
                group=next((d for d in repeated(root,p+'/attrdomv') if root.find(d+'/edom') is not None),None)
                if group is None:
                    index=len(root.findall(p+'/attrdomv'))+1
                    if index==1 and (p+'/attrdomv/udom') in plan.values:index=2
                    group=f'{p}/attrdomv[{index}]'
                p=plan.group(group+'/edom','edomv',code_value)
            setv(p+'/edomvd',rec.get('E'));setv(p+'/edomvds',rec.get('F'))
    if v('N')=='Pendiente':plan.warnings.append('Miniatura pendiente.')
    if v('N')=='Archivo externo' and not plan.thumbnail:raise ValueError('Falta la ruta de miniatura en Extras.')
    return plan

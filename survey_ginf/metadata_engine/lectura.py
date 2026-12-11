from datetime import datetime
from .modelo import *
from .libro import COLUMNS

def export_layer(root,name,geom,thumbnail,types,records,notes,subtype_field=''):
    entry={'A':name,'B':get(root,TITLE),'C':get(root,PURPOSE),'D':get(root,ABSTRACT)}
    records['Entrada'].append(entry)
    prof={c:get(root,p) for c,p in PROFILE.items()}
    prof['G']=label(STATUS,prof['G']);prof['H']=label(FREQ,prof['H'])
    ov={'A':name,'G':geom,'I':get(root,SCALE),'L':get(root,LINEAGE),'N':'Creada en ArcGIS Pro' if thumbnail else 'Pendiente'}
    # Nuestros resúmenes compuestos guardan los componentes en líneas etiquetadas.
    for column, options in [('C',{'Geometría':(ov,'G'),'Proyecto':(prof,'C'),'Fecha de generación':(ov,'R'),'Escala':(ov,'I'),'Tamaño de píxel':(ov,'O')}),('D',{'Cobertura':(prof,'D'),'Escala':(ov,'I'),'Cambios':(ov,'P')})]:
        lines=entry[column].splitlines()
        while len(lines)>1:
            key,sep,value=lines[-1].partition(': ')
            if not sep or key not in options:break
            dest,c=options[key]
            value=value.removesuffix('.')
            if key=='Escala':
                if not re.fullmatch(r'1:[0-9]+',value):break
                value=value[2:]
            if key=='Fecha de generación':
                try:value=datetime.strptime(value,'%d/%m/%Y')
                except ValueError:break
            dest[c]=value
            if key=='Cambios':ov['S']='Actualización'
            lines.pop()
        entry[column]='\n'.join(lines)
    native_date=get(root,DATE)
    if native_date:
        try:ov['H']=datetime.fromisoformat(native_date[:10])
        except ValueError:notes.append('Fecha de creación conservada en XML: '+native_date)
    if ov['I']:
        if str(ov['I']).isascii() and str(ov['I']).isdigit() and int(ov['I'])>0:ov['I']=int(ov['I'])
        else:notes.append('Escala no entera conservada en XML: '+str(ov['I']));ov.pop('I')
    def extra(kind,v,d='',e=''):
        if v:records['Extras'].append(dict(zip('ABCDE',(name,kind,v,d,e))))
    if get(root,CONTENT):extra('Tipo de contenido',get(root,CONTENT))
    def keywords(group):
        for p in repeated(root,DATA+group):
            yield get(root,p+'/thesaName/resTitle'),[x.text for x in root.findall(p+'/keyword') if x.text]
    for group in ['themeKeys','discKeys','otherKeys','searchKeys','placeKeys','tempKeys','stratKeys']:
        for thes,words in keywords(group):
            if not words:continue
            joined=', '.join(words)
            if group=='themeKeys' and not thes:ov['K']=', '.join(filter(None,(ov.get('K'),joined)))
            elif group=='searchKeys':extra('Etiquetas',joined)
            elif group=='discKeys' and thes=='Temáticas MinTIC':
                for word in words:
                    if not prof.get('I'):prof['I']=word
                    else:extra('Otra palabra clave',word,'Disciplina',thes)
            elif group=='otherKeys' and thes=='Esquema Geodatabase Corporativa':
                for word in words:
                    if not prof.get('J'):prof['J']=word
                    else:extra('Otra palabra clave',word,'Otra',thes)
            else:
                label_type={'placeKeys':'Lugar','tempKeys':'Temporal','stratKeys':'Estrato','otherKeys':'Otra','discKeys':'Disciplina','themeKeys':'Tema'}[group]
                for word in words:extra('Otra palabra clave',word,label_type,thes)

    for p in repeated(root,DATA+'tpCat/TopicCatCd'):
        value=label(TOPICS,get(root,p+'/@value'))
        if not value:notes.append('Código de categoría ISO conservado en XML: '+get(root,p+'/@value'));continue
        if not ov.get('J'):ov['J']=value
        else:extra('Categoría ISO',value)
    for i,p in enumerate(repeated(root,FORMAT)):
        vals=[get(root,p+'/'+key) for key in ('formatName','formatVer','formatInfo')]
        if i==0:prof.update(zip('PQR',vals))
        else:extra('Formato',*vals)
    for path,col in [(DATA+'idCitation/citRespParty','K'),('mdContact','M'),(DATA+'idPoC','N')]:
        for p in repeated(root,path):
            role=label(ROLES,get(root,p+'/'+ROLE))
            c={k:get(root,p+'/'+f) for k,f in zip('CDEFGHIJKL',CONTACT)}
            c['B']='Unidad administrativa' if col=='N' else 'Persona'
            match=next((r for r in records['Contactos'] if all(r.get(k)==v for k,v in c.items())),None)
            if match:ident=match['A']
            else:
                ident='CT%04d'%(len(records['Contactos'])+1);records['Contactos'].append(dict(c,A=ident))
            if col=='N' and not role:
                notes.append('Rol de unidad sin correspondencia en el catálogo V9.1: '+ident);continue
            dest=({'Propietario':'K','Autor':'L'}.get(role) if col=='K' else col)
            if dest and not prof.get(dest):
                prof[dest]=ident
                if dest=='N':prof['O']=role
            elif col!='M' and role:extra('Contacto del recurso' if col=='N' else 'Contacto de citación',ident,role)
            else:notes.append('Contacto adicional conservado en XML: '+ident)
    for p in repeated(root,DQ+'report'):
        kind=next((k for k,v in types.items() if v==get(root,p+'/@type')),None)
        val=get(root,p+'/'+QUALITY+'conExpl')
        if kind=='Consistencia topológica' and not ov.get('M'):
            ov['M']=val
            ov['Q']={'1':'Sí','0':'No','true':'Sí','false':'No'}.get(get(root,p+'/'+QUALITY+'conPass').lower(),'')
        elif kind:extra('Calidad adicional',kind,val)
        else:notes.append('Informe de calidad conservado en XML: '+get(root,p+'/@type'))
    if len(root.findall(ENTITY))>1:
        notes.append('Varias entidades en XML. Diccionario disponible en el XML original para revisión individual.')
    else:extra('Entidad',get(root,ENTITY+'/enttyp/enttypd'),get(root,ENTITY+'/enttyp/enttypds'))
    for p in (repeated(root,ENTITY+'/attr') if len(root.findall(ENTITY))<=1 else []):
        field=get(root,p+'/attrlabl')
        if not field or field.upper() in ('OBJECTID','FID','SHAPE','SHAPE_LENGTH','SHAPE_AREA'):continue
        vals=root.findall(p+'/attrdomv/edom')
        kind='Subtipo' if field.casefold()==subtype_field.casefold() else 'Dominio'
        records['Campos'].append(dict(zip('ABCDEF',[name,field,get(root,p+'/attrdef'),get(root,p+'/attrdefs'),get(root,p+'/attrdomv/udom'),kind if vals else 'Ninguno'])))
        for el in vals:
            records['Dominios'].append(dict(zip('ABCDEF',[name,field,kind,get(el,'edomv'),get(el,'edomvd'),get(el,'edomvds')])))
    match=next((r for r in records['Perfiles'] if all(r.get(k)==prof.get(k) for k in COLUMNS['Perfiles'] if k!='A')),None)
    if match:ov['F']=match['A']
    else:
        ov['F']='SIG_%03d'%(len(records['Perfiles'])+1);records['Perfiles'].append(dict(prof,A=ov['F']))
    records['Excepciones'].append(ov)

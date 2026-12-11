"""Operaciones por capa, trazabilidad y verificación después de guardar."""
import csv, json, os, hashlib, tempfile, uuid, shutil
from pathlib import Path
from datetime import datetime
from lxml import etree as X
from .libro import Book,COLUMNS,write_copy
from .lectura import export_layer
from .modelo import parse,prep,get,change,text

def signature(xml):
    return hashlib.sha256(xml.encode()).hexdigest()

def report_types(md,directory):
    # El traductor de la instalación devuelve los tres códigos internos de ArcGIS.
    ns='http://www.isotc211.org/2005/gmd';gco='http://www.isotc211.org/2005/gco'
    def node(parent,name):return X.SubElement(parent,'{'+ns+'}'+name)
    doc=X.Element('{'+ns+'}MD_Metadata',nsmap={'gmd':ns,'gco':gco,'gml':'http://www.opengis.net/gml'})
    dq=node(node(doc,'dataQualityInfo'),'DQ_DataQuality')
    scope=node(node(node(dq,'scope'),'DQ_Scope'),'level')
    node(scope,'MD_ScopeCode').set('codeListValue','dataset')
    for title,iso in [('Consistencia topológica','DQ_TopologicalConsistency'),('Consistencia conceptual','DQ_ConceptualConsistency'),('Consistencia de dominio','DQ_DomainConsistency')]:
        report=node(node(dq,'report'),iso);result=node(node(report,'result'),'DQ_ConformanceResult')
        X.SubElement(node(result,'explanation'),'{'+gco+'}CharacterString').text=title
    probe=directory/'codigos_iso.xml';probe.write_bytes(X.tostring(doc,encoding='utf-8',xml_declaration=True))
    dest=directory/'codigos_arcgis.xml';dest.write_text('<metadata><Esri><ArcGISFormat>1.0</ArcGISFormat></Esri></metadata>',encoding='utf-8')
    target=md.Metadata(str(dest));target.importMetadata(str(probe),'ISO19139')
    root=parse(target.xml);result={}
    for r in root.findall('dqInfo/report'):
        key=get(r,'measResult/ConResult/conExpl')
        if key and r.get('type'):result[key]=r.get('type')
    return result

def resolve_content_types(md,directory,requested):
    """Consulta las equivalencias de la versión instalada mediante el exportador ISO."""
    result={}
    for number in range(1,17):
        if not requested-set(result):break
        native=str(number).zfill(3)
        item=md.Metadata()
        item.xml=('<metadata><Esri><ArcGISFormat>1.0</ArcGISFormat><DataProperties>'
                  '<itemProps><imsContentType>'+native+'</imsContentType></itemProps>'
                  '</DataProperties></Esri></metadata>')
        file=directory/('contenido_'+native+'.xml')
        item.exportMetadata(str(file),'ISO19139','EXACT_COPY')
        tree=X.parse(str(file))
        for group in tree.xpath('//*[local-name()="MD_Keywords"]'):
            thes=group.xpath('string(.//*[local-name()="thesaurusName"]//*[local-name()="title"])').strip().casefold()
            if thes!='arcgis content type':continue
            for kw in group.xpath('./*[local-name()="keyword"]'):
                term=''.join(kw.itertext()).strip().casefold()
                if term in requested:result[term]=native
    return {'contenido:'+k:v for k,v in result.items()}

def differences(plan,base=None):
    output=[];conflicts=[]
    for path,new in plan.values.items():
        old=get(plan.root,path)
        if new==old:continue
        if base:
            if base['desired'].get(path)==new:continue
            if old!=base['actual'].get(path,''):
                conflicts.append(path);continue
        output.append((path,old,new))
    return output,conflicts

def inventory(arcpy,workspace):
    paths={}
    for folder,_,files in arcpy.da.Walk(str(workspace),datatype=['FeatureClass','RasterDataset','Table']):
        for name in files:
            p=os.path.join(folder,name);key=os.path.relpath(p,workspace).replace('\\','/')
            paths[key]=p
    return paths

def resolve(paths,key):
    key=key.replace('\\','/').casefold()
    if key.startswith('./'):
        found=[(n,p) for n,p in paths.items() if n.casefold()==key[2:]]
    elif '/' in key:
        found=[(n,p) for n,p in paths.items() if n.casefold()==key]
    else:
        found=[(n,p) for n,p in paths.items() if n.split('/')[-1].casefold()==key]
    if len(found)!=1:raise ValueError('Coincidencia '+('ambigua' if found else 'inexistente')+' en la GDB: '+key)
    return found[0]

def run(mode,xlsx,gdb,out_dir,selection='',notify=print):
    import arcpy
    from arcpy import metadata as md
    book=Book(xlsx)
    run_dir=Path(out_dir)/('Metadatos_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6])
    run_dir.mkdir(parents=True)
    notify('Resultados: '+str(run_dir))
    log=open(run_dir/'resultado.csv','w',encoding='utf-8-sig',newline='')
    writer=csv.writer(log);writer.writerow(['Capa','Estado','Campo o detalle','Antes','Después'])
    def record(name,status,msg='',before='',after=''):
        writer.writerow([name,status,msg,before,after]);log.flush()
    export=mode=='ArcGIS Pro a Excel'
    apply=mode=='Excel a ArcGIS Pro'
    if not export and not apply and mode!='Simular Excel a ArcGIS Pro':raise ValueError('Operación inválida')
    failures=0;baseline={};snapshots={};images={}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            try:types=report_types(md,Path(tmp))
            except Exception as e:
                types={};record('','Revisión','Traductor de calidad no disponible: '+str(e))
            requested={text(r.get('C')).casefold() for r in book.rows['Extras'] if r.get('B')=='Tipo de contenido' and not text(r.get('C')).isdigit()}
            if requested:
                try:types.update(resolve_content_types(md,Path(tmp),requested))
                except Exception as e:record('','Revisión','Verificar tipo de contenido en ArcGIS: '+str(e))
        paths=inventory(arcpy,gdb)
        complete_inventory=paths.copy()
        if selection:
            selected=resolve(paths,selection)[0]
            paths={selected:paths[selected]}
        if not paths:raise ValueError('Sin elementos compatibles en la GDB.')
        aux=Path(xlsx).with_suffix('.base.json')
        if not export and book.export_id and not aux.is_file():raise ValueError('Falta la base de esta exportación: '+aux.name)
        if not export and aux.exists():
            meta=json.loads(aux.read_text(encoding='utf-8'))
            if meta.get('export_id','')!=book.export_id:raise ValueError('El archivo base pertenece a otra exportación.')
            if meta['workspace']!=os.path.normcase(os.path.abspath(gdb)):raise ValueError('El libro exportado corresponde a otra GDB.')
            baseline=meta['layers']
        if export:
            if any(book.rows.values()):raise ValueError('Seleccione la plantilla V9.1 vacía para exportar.')
            records={s:[] for s in COLUMNS}
            jobs=[(('./'+name if '/' not in name and sum(n.rsplit('/',1)[-1].casefold()==name.casefold() for n in complete_inventory)>1 else name),None) for name in sorted(paths)]
        else:
            jobs=list(book.bundles())
            if selection:
                candidates=[j for j in jobs if j[0].replace('\\','/').rsplit('/',1)[-1].casefold()==selected.rsplit('/',1)[-1].casefold()]
                jobs=[j for j in candidates if resolve(complete_inventory,j[0])[0]==selected]
            if not jobs:raise ValueError('No hay filas de Entrada para procesar.')
            seen=set()
            for key,_ in jobs:
                try:canonical,_=resolve(complete_inventory,key)
                except ValueError:continue
                if canonical in seen:raise ValueError('Dos filas apuntan a '+canonical)
                seen.add(canonical)
        for seq,(name,bundle) in enumerate(jobs,1):
            try:
                canonical,path=resolve(complete_inventory,name)
                item=md.Metadata(path);raw=item.xml or '';root=parse(raw)
                if len(root.findall('dataIdInfo'))>1 or root.find('dataIdInfo/DataIdent') is not None:
                    if export and raw:
                        item.saveAsXML(str(run_dir/f'original_{seq:04d}.xml'),'EXACT_COPY')
                    raise ValueError('Identificación XML múltiple o encapsulada. Revise la estructura individual antes del intercambio.')
                if export:
                    desc=arcpy.Describe(path)
                    geom={'Point':'Punto','Multipoint':'Multipunto','Polyline':'Línea','Polygon':'Polígono','MultiPatch':'Multiparche'}.get(getattr(desc,'shapeType',''),'Ráster' if 'Raster' in desc.dataType else '')
                    subtype=getattr(desc,'subtypeFieldName','') or ''
                    snap=run_dir/f'original_{seq:04d}.xml'
                    if raw:item.saveAsXML(str(snap),'EXACT_COPY')
                    notes=[]
                    export_layer(root,name,geom,item.thumbnailUri,types,records,notes,subtype)
                    image=Path(item.thumbnailUri) if item.thumbnailUri else None
                    if image and image.is_file():
                        target=run_dir/(f'miniatura_{seq:04d}'+image.suffix)
                        shutil.copyfile(image,target)
                        images[name]=hashlib.sha256(target.read_bytes()).hexdigest()
                        records['Extras'].append({'A':name,'B':'Miniatura externa','C':target.name})
                    snapshots[name]=raw
                    record(name,'Exportada',snap.name if raw else 'Sin metadatos previos')
                    for note in notes:record(name,'Revisión',note)
                    continue
                plan=prep(root,*bundle,types)
                existing_fields={f.name.casefold() for f in arcpy.ListFields(path) or []} if bundle[4] or bundle[5] else set()
                for r in bundle[4]+bundle[5]:
                    if text(r['B']).casefold() not in existing_fields:raise ValueError('Atributo ausente en la GDB: '+r['B'])
                base=baseline.get(name) or baseline.get(canonical)
                if book.export_id and not base:raise ValueError('La capa no corresponde a la base de esta exportación: '+name)
                updates,conflicts=differences(plan,base)
                for note in plan.warnings:record(name,'Revisión',note)
                # Cambios externos en una colección pueden desplazar índices posicionales.
                if base and updates and signature(raw)!=base['hash']:
                    conflicts.append('XML modificado desde la exportación. Exporte una copia reciente y concilie los cambios.')
                if conflicts:raise ValueError('Conflicto: '+' | '.join(conflicts))
                thumb=None
                if plan.thumbnail:
                    thumb=Path(xlsx).parent/plan.thumbnail
                    if not thumb.is_file():raise ValueError('Miniatura externa inexistente: '+str(thumb))
                    if base and base.get('image')==hashlib.sha256(thumb.read_bytes()).hexdigest():thumb=None
                    if thumb:
                        if base and signature(raw)!=base['hash']:raise ValueError('Conflicto de miniatura. Actualice la exportación.')
                        record(name,'Miniatura externa',str(thumb))
                for p,old,new in updates:record(name,'Diferencia',p,old,new)
                if not updates and not thumb:
                    record(name,'Sin cambios');continue
                if item.isReadOnly:raise ValueError('Metadatos de solo lectura.')
                if not apply:
                    record(name,'Simulada',str(len(updates))+' valores');continue
                if (md.Metadata(path).xml or '')!=raw:raise ValueError('El metadato cambió durante la preparación.')
                backup=run_dir/f'antes_{seq:04d}.xml'
                if raw:item.saveAsXML(str(backup),'EXACT_COPY')
                else:backup.write_text('<metadata/>',encoding='utf-8')
                record(name,'Respaldo',backup.name if raw else backup.name+' (sin metadatos previos)')
                for p,_,new in updates:change(root,p,new)
                item.xml=X.tostring(root,encoding='unicode')
                if thumb:item.thumbnailUri=str(thumb)
                proposed=item.xml
                if (md.Metadata(path).xml or '')!=raw:raise ValueError('El XML cambió después del respaldo.')
                try:
                    item.save();ver=md.Metadata(path);saved=parse(ver.xml)
                    for p,_,new in updates:
                        if get(saved,p)!=new:raise RuntimeError('La relectura difiere en '+p)
                    if thumb and not ver.thumbnailUri:raise RuntimeError('Miniatura ausente al releer.')
                except Exception:
                    undo=md.Metadata(path)
                    observed=undo.xml or ''
                    if observed==raw:record(name,'Original conservado',backup.name)
                    elif observed==proposed:
                        undo.xml=raw or '<metadata/>'
                        undo.save()
                        restored=md.Metadata(path).xml or ''
                        record(name,'Reversión verificada' if restored==raw else 'Verificar recuperación',backup.name)
                    else:record(name,'Revisar recuperación desde respaldo',backup.name+'; el contenido actual difiere del enviado.')
                    raise
                record(name,'Aplicada y releída',str(len(updates))+' valores')
            except Exception as e:
                failures+=1;record(name,'Error',str(e));notify(name+' — '+str(e))
                if export:raise
        if export:
            dest=run_dir/'Metadatos_exportados.xlsx'
            export_id=uuid.uuid4().hex
            write_copy(book,dest,records,export_id)
            try:
                for name,bundle in Book(dest).bundles():
                    raw=snapshots[name];root=parse(raw);plan=prep(root,*bundle,types)
                    baseline[name]={'hash':signature(raw),'image':images.get(name),'desired':plan.values,'actual':{p:get(root,p) for p in plan.values}}
                dest.with_suffix('.base.json').write_text(json.dumps({'export_id':export_id,'workspace':os.path.normcase(os.path.abspath(gdb)),'layers':baseline},ensure_ascii=False),encoding='utf-8')
            except Exception:
                dest.unlink(missing_ok=True);raise
        if failures:raise RuntimeError(f'{failures} capa(s) con error. Consulte {log.name}')
        return str(run_dir)
    except Exception as error:
        record('','Ejecución interrumpida',str(error))
        raise
    finally:log.close()

"""Explicit row union with reviewed mappings, source hashes and reconciliation."""
from __future__ import annotations

from pathlib import Path
from typing import Literal
import hashlib
import json
import math
import shutil

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from pyproj import CRS, Transformer

from .detector import detect_mapping
from .io_utils import read_table, file_sha256, write_safe_excel_sheet, neutralize_spreadsheet_value
from .union_integrity import validate_source, storage_frame, verify_written, verify_final_cells

MAX_ROWS = 200000
MAX_CELLS = 2000000
PROVENANCE = ['u_archivo', 'u_hoja', 'u_fila', 'u_sha256', 'u_longitud', 'u_latitud']

class UnionTable(BaseModel):
    model_config = ConfigDict(extra='forbid')
    file_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    sheet: str = Field(min_length=1, max_length=128)
    columns: dict[str, str]
    x: str = ''
    y: str = ''
    crs: str = ''

class UnionPlan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tables: list[UnionTable] = Field(min_length=1, max_length=100)
    duplicates: Literal['keep_all', 'remove_exact'] = 'keep_all'
    exclusion_reason: str = Field(default='', max_length=1000)
    same_entity: bool = False


def sheet_names(path):
    if path.suffix.lower() in {'.xls', '.xlsx'}:
        with pd.ExcelFile(path) as book:
            return list(book.sheet_names)
    return ['AUTO']


def _read(path, sheet):
    if sheet not in sheet_names(path):
        raise ValueError('La hoja seleccionada ya no existe. Actualice las fuentes.')
    validate_source(path,sheet)
    chosen=sheet_names(path).index(sheet) if path.suffix.lower() in {'.xls','.xlsx'} else sheet
    frame = read_table(path, sheet_name=chosen)
    frame.columns = frame.columns.map(str)
    if len(frame.columns) != len(set(frame.columns)):
        raise ValueError('La tabla contiene encabezados duplicados.')
    return frame


def catalog(state):
    tables, errors = [], []
    for identifier, path in state.files.items():
        name = state.file_names.get(identifier, path.name)
        try:
            sheets=sheet_names(path)
            if len(tables)+len(sheets)>100:
                errors.append({'name':name,'message':'El proyecto supera 100 tablas. Seleccione menos archivos para incluir todas sus hojas.'})
                continue
            for sheet in sheets:
                frame = _read(path, sheet)
                recipe = detect_mapping(frame).recipe
                x, y, crs = recipe.lon_source or '', recipe.lat_source or '', ''
                if x and y:
                    crs = 'EPSG:4326'
                elif recipe.x_source and recipe.y_source:
                    x, y = recipe.x_source, recipe.y_source
                if frame.attrs.get('geometry_x_column'):
                    x, y, crs = frame.attrs['geometry_x_column'], frame.attrs['geometry_y_column'], frame.attrs['source_crs']
                tables.append({'file_id': identifier, 'name': name, 'sheet': sheet, 'rows': len(frame),
                               'columns': [str(c) for c in frame.columns], 'x': x, 'y': y, 'crs': crs,
                               'examples': {str(c): [str(v)[:100] for v in frame[c].dropna().head(2)] for c in frame.columns},
                               'survey_source': state.file_info.get(identifier, {}).get('survey_source')})
        except ValueError as exc:
            errors.append({'name': name, 'message': str(exc)})
        except Exception:
            errors.append({'name': name, 'message': 'No se pudieron leer las hojas. Revise el archivo antes de incluirlo.'})
    return {'tables': tables, 'errors': errors}


def _cell(value):
    if pd.isna(value):
        return ''
    return str(value)[:200]


def assemble(state, plan):
    if not plan.same_entity:
        raise ValueError('Confirme que las tablas seleccionadas describen la misma clase de registro.')
    frames, sources, seen, warnings = [], [], set(), []
    total = 0
    target_names = {}
    for table in plan.tables:
        key = (table.file_id, table.sheet)
        if key in seen or table.file_id not in state.files:
            raise ValueError('Hay una tabla repetida o una fuente que ya no está disponible.')
        seen.add(key)
        path = state.files[table.file_id]
        before = file_sha256(path)
        frame = _read(path, table.sheet)
        if file_sha256(path) != before:
            raise ValueError('Una fuente cambió durante la lectura. Repita la vista previa.')
        if set(table.columns) != set(frame.columns):
            raise ValueError('Debe conservar y asignar todas las columnas de cada tabla. Actualice las fuentes.')
        targets = [name.strip() for name in table.columns.values()]
        if any(not name or len(name)>120 or name.lower().startswith('u_') or any(ord(c)<32 for c in name) for name in targets):
            raise ValueError('Use nombres de columna de 1 a 120 caracteres; el prefijo u_ se reserva para procedencia.')
        if len(set(name.casefold() for name in targets)) != len(targets):
            raise ValueError('Dos columnas de una misma tabla no pueden tener el mismo destino. Déjelas separadas para no perder valores.')
        for name in targets:
            canonical=str(neutralize_spreadsheet_value(name)).casefold()
            if canonical in target_names and target_names[canonical]!=name:
                raise ValueError('Nombres de destino ambiguos: '+target_names[canonical]+' / '+name+'. Use exactamente el mismo nombre o nombres claramente distintos.')
            target_names[canonical]=name
        total += len(frame)
        if total > MAX_ROWS or len(frame.columns)*len(frame)>MAX_CELLS:
            raise ValueError('La unificación admite hasta 200.000 filas y 2.000.000 de celdas. Divida el proyecto en lotes.')
        renamed = frame.rename(columns={key: value.strip() for key, value in table.columns.items()}).copy()
        renamed['u_longitud'], renamed['u_latitud'] = None, None
        bad_coordinates = len(frame)
        if table.x or table.y or table.crs:
            if table.x not in frame or table.y not in frame or table.x == table.y or not table.crs:
                raise ValueError('Seleccione ambas columnas de ubicación y su sistema de coordenadas para cada tabla.')
            try:
                crs = CRS.from_user_input(table.crs)
                converter = Transformer.from_crs(crs, 'EPSG:4326', always_xy=True)
            except Exception as exc:
                raise ValueError('Sistema de coordenadas no válido. Use un código EPSG reconocido para esa fuente.') from exc
            x = pd.to_numeric(frame[table.x], errors='coerce')
            y = pd.to_numeric(frame[table.y], errors='coerce')
            lon, lat = converter.transform(x.to_numpy(dtype=float), y.to_numpy(dtype=float))
            valid = [math.isfinite(a) and math.isfinite(b) and -180<=a<=180 and -90<=b<=90 for a,b in zip(lon,lat)]
            renamed['u_longitud'] = [a if ok else None for a,ok in zip(lon,valid)]
            renamed['u_latitud'] = [b if ok else None for b,ok in zip(lat,valid)]
            bad_coordinates = len(frame)-sum(valid)
        name = state.file_names.get(table.file_id, path.name)
        if bad_coordinates:
            warnings.append(f'{name} / {table.sheet}: {bad_coordinates} filas sin ubicación convertible; se conservan para revisión.')
        renamed['u_archivo'], renamed['u_hoja'], renamed['u_sha256'] = name, table.sheet, before
        renamed['u_fila'] = range(2, len(frame)+2)
        sources.append({'file_id':table.file_id, 'name':name, 'sheet':table.sheet, 'rows':len(frame), 'sha256':before,
                        'columns':table.columns, 'coordinates':{'x':table.x,'y':table.y,'crs':table.crs},
                        'survey_source':state.file_info.get(table.file_id,{}).get('survey_source')})
        frames.append(renamed.astype(object))
    result = pd.concat(frames, ignore_index=True, sort=False)
    if len(result.columns)>500 or result.size>MAX_CELLS:
        raise ValueError('La tabla final supera 500 columnas o 2.000.000 de celdas. Reduzca las fuentes o revise las equivalencias.')
    # Row equality uses all mapped data and converted geometry; provenance is excluded.
    compared = [c for c in result if c not in PROVENANCE[:4]]
    typed=pd.DataFrame({c:result[c].map(lambda v:(type(v).__name__,repr(v)) if not pd.isna(v) else ('null','')) for c in compared})
    duplicates = typed.duplicated(keep='first')
    excluded = result.iloc[0:0].copy()
    if plan.duplicates == 'remove_exact':
        if not plan.exclusion_reason.strip():
            raise ValueError('Explique por qué desea excluir filas idénticas.')
        excluded = result[duplicates].copy()
        result = result[~duplicates].copy()
    if not len(result):
        raise ValueError('Las tablas seleccionadas no contienen registros.')
    for column in result:
        if result[column].map(lambda value: isinstance(value,str) and len(value)>32767).any():
            raise ValueError(f'La columna {column} contiene texto que supera el límite de Excel. No se truncó ningún dato.')
    types = {column: sorted({type(value).__name__ for value in result[column].dropna()}) for column in compared}
    mixed = [column for column, kinds in types.items() if len(kinds)>1]
    if mixed:
        warnings.append('Tipos distintos conservados sin convertir en: '+', '.join(mixed))
    identity = detect_mapping(result).recipe.id_source
    repeated_ids = int(result[identity].dropna().astype(str).duplicated(keep=False).sum()) if identity else None
    token = hashlib.sha256(json.dumps({'plan':plan.model_dump(), 'sources':sources},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    summary = {'input_rows':total,'output_rows':len(result),'excluded_rows':len(excluded),'exact_duplicates':int(duplicates.sum()),
               'balanced':total==len(result)+len(excluded),'columns':list(result.columns), 'sources':sources,
               'missing_by_column':{column:int(result[column].isna().sum()) for column in result},
               'mixed_types':mixed,'id_column':identity,'repeated_id_rows':repeated_ids,
               'warnings':warnings,'preview':[{c:_cell(v) for c,v in row.items()} for row in result.head(10).to_dict('records')],
               'token':token, 'policy':plan.duplicates, 'exclusion_reason':plan.exclusion_reason}
    return result, excluded, summary


def materialize(state, target, plan, expected_token):
    frame, excluded, summary = assemble(state, plan)
    if summary['token'] != expected_token:
        raise ValueError('Las fuentes o las correspondencias cambiaron. Genere y revise nuevamente la vista previa.')
    evidence = target.root / 'union_evidence'
    evidence.mkdir()
    hashes = {}
    for source in summary['sources']:
        identifier = source['file_id']
        source_path = state.files[identifier]
        relative = 'originales/'+identifier+source_path.suffix.lower()
        if relative in hashes:
            continue
        destination = evidence / relative
        destination.parent.mkdir(exist_ok=True)
        shutil.copy2(source_path, destination)
        if file_sha256(destination) != source['sha256']:
            raise ValueError('Una fuente cambió al copiarla. No se confirmó la unificación.')
        hashes[relative] = source['sha256']
    frame,conversions=storage_frame(frame)
    excluded,excluded_conversions=storage_frame(excluded)
    identifier = __import__('uuid').uuid4().hex
    folder = target.upload_dir/identifier
    folder.mkdir()
    workbook = folder/'tabla_unificada.xlsx'
    with pd.ExcelWriter(workbook, engine='openpyxl') as writer:
        write_safe_excel_sheet(frame, writer, sheet_name='datos_unificados', index=False)
        for sheet in writer.sheets.values():
            sheet.freeze_panes='A2'; sheet.auto_filter.ref=sheet.dimensions
    if len(excluded):
        with pd.ExcelWriter(evidence/'EXCLUSIONES_JUSTIFICADAS.xlsx',engine='openpyxl') as writer:
            write_safe_excel_sheet(excluded,writer,sheet_name='registros_excluidos',index=False)
        hashes['EXCLUSIONES_JUSTIFICADAS.xlsx']=file_sha256(evidence/'EXCLUSIONES_JUSTIFICADAS.xlsx')
    summary['cell_verification']=verify_written(frame,workbook,'datos_unificados')
    summary['storage_conversions_to_text']=conversions
    if len(excluded):
        summary['excluded_cell_verification']=verify_written(excluded,evidence/'EXCLUSIONES_JUSTIFICADAS.xlsx','registros_excluidos')
    manifest = {**summary, 'plan':plan.model_dump(), 'source_session':state.id}
    (evidence/'CONCILIACION_UNIFICACION.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    hashes['CONCILIACION_UNIFICACION.json'] = file_sha256(evidence/'CONCILIACION_UNIFICACION.json')
    target.files[identifier]=workbook
    target.file_names[identifier]='tabla_unificada.xlsx'
    target.file_info[identifier]={'kind':'table','source_format':'XLSX','validation_status':'VALIDADO'}
    manifest_seal = {'files':hashes,'workbook_sha256':file_sha256(workbook)}
    (evidence/'integrity.json').write_text(json.dumps(manifest_seal,indent=2),encoding='utf-8')
    return summary


def verify_evidence(directory, workbook=None):
    directory=Path(directory)
    seal=json.loads((directory/'integrity.json').read_text(encoding='utf-8'))
    if workbook and file_sha256(workbook)!=seal['workbook_sha256']:
        raise ValueError('La tabla unificada cambió. Vuelva a crearla desde sus fuentes.')
    for relative,digest in seal['files'].items():
        candidate=directory/relative
        path=candidate.resolve()
        if directory.resolve() not in path.parents or candidate.is_symlink() or file_sha256(path)!=digest:
            raise ValueError('La evidencia de unificación cambió o está incompleta.')
    summary=json.loads((directory/'CONCILIACION_UNIFICACION.json').read_text(encoding='utf-8'))
    if 'cell_verification' not in summary:
        raise ValueError('Regénere la tabla unificada desde sus fuentes para activar la verificación por celdas.')
    return seal


def attach_evidence(directory, delivery):
    verify_evidence(directory)
    summary=json.loads((Path(directory)/'CONCILIACION_UNIFICACION.json').read_text(encoding='utf-8'))
    index=json.loads((Path(delivery)/'INDICE_ENTREGA_GINF.json').read_text(encoding='utf-8'))
    if len(index['capas'])!=1 or int(index['capas'][0]['registros'])!=summary['output_rows'] or not summary['balanced']:
        raise ValueError('La entrega no coincide con la conciliación de la tabla unificada. No se confirmó el resultado.')
    if 'cell_verification' not in summary:
        raise ValueError('La unificación fue creada antes de la verificación por celdas. Regénere la tabla desde sus fuentes.')
    verify_final_cells(summary,Path(delivery)/index['capas'][0]['tabla_xlsx'])
    target=Path(delivery)/'EVIDENCIA'/'UNIFICACION'
    shutil.copytree(directory,target,dirs_exist_ok=True)
    verify_evidence(target)

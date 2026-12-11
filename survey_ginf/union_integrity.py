"""Cell-level preservation checks at the union/Excel/delivery boundaries."""
import csv
import hashlib
import json
import numbers
from datetime import date, datetime, time

import pandas as pd
from openpyxl import load_workbook
from .io_utils import neutralize_spreadsheet_value, read_excel_typed


def validate_source(path, sheet):
    if path.suffix.lower()=='.xlsx':
        formulas=load_workbook(path,read_only=True,data_only=False)
        cached=load_workbook(path,read_only=True,data_only=True)
        try:
            ws=formulas[sheet]
            headers=list(next(ws.iter_rows(min_row=1,max_row=1,values_only=True),[]))
            for raw_row, cache_row in zip(ws.iter_rows(),cached[sheet].iter_rows()):
                for raw,value in zip(raw_row,cache_row):
                    if raw.data_type=='f' and (raw.row==1 or value.value is None):
                        raise ValueError(f'{sheet}!{raw.coordinate}: fórmula sin resultado guardado o en encabezado. Recalcule y guarde el libro en Excel antes de unirlo.')
                    if raw.data_type=='e' or value.data_type=='e':
                        raise ValueError(f'{sheet}!{raw.coordinate}: error de Excel. Corríjalo antes de unificar para no convertirlo en vacío.')
        finally:
            formulas.close();cached.close()
    elif path.suffix.lower()=='.csv':
        for encoding in ('utf-8-sig','cp1252','latin-1'):
            try:
                with path.open(encoding=encoding,newline='') as source:
                    headers=next(row for row in csv.reader(source) if row)
                break
            except UnicodeDecodeError:
                continue
    elif path.suffix.lower()=='.xls':
        headers=list(pd.read_excel(path,sheet_name=sheet,header=None,nrows=1,keep_default_na=False).iloc[0])
    else:
        return
    while headers and headers[-1] is None:
        headers.pop()
    names=[str(v) if v is not None else '' for v in headers]
    if any(not n.strip() for n in names) or len(names)!=len(set(names)):
        raise ValueError(f'{sheet}: hay encabezados vacíos o repetidos. Asigne nombres únicos antes de relacionar las columnas.')


def identity(value):
    if pd.isna(value):
        return ('null','')
    if isinstance(value,bool):
        return ('bool',str(value))
    if isinstance(value,numbers.Integral):
        return ('number',str(int(value)))
    if isinstance(value,numbers.Real):
        return ('number',format(float(value),'.15g'))
    return (type(value).__name__,str(value))


def storage_frame(frame):
    conversions={}
    def store(value,column):
        if isinstance(value,bool) or pd.isna(value):
            return value
        if isinstance(value,numbers.Integral) and abs(value)>=10**15:
            conversions[column]=conversions.get(column,0)+1
            return str(value)
        if isinstance(value,(datetime,date,time)) or (isinstance(value,numbers.Real) and not isinstance(value,numbers.Integral) and not column.startswith('u_')):
            conversions[column]=conversions.get(column,0)+1
            return value.isoformat() if hasattr(value,'isoformat') else repr(float(value))
        return value
    output=pd.DataFrame({c:frame[c].map(lambda v:store(v,c)) for c in frame},dtype=object)
    return output,conversions


def fingerprint(frame):
    digest=hashlib.sha256()
    digest.update(json.dumps(list(frame.columns),ensure_ascii=False).encode())
    for row in frame.itertuples(index=False,name=None):
        digest.update(json.dumps([identity(v) for v in row],ensure_ascii=False,separators=(',',':')).encode())
        digest.update(b'\n')
    return digest.hexdigest()


def verify_written(expected,path,sheet):
    escaped=pd.DataFrame({neutralize_spreadsheet_value(c):expected[c].map(neutralize_spreadsheet_value) for c in expected},dtype=object)
    actual=read_excel_typed(path,sheet)
    if fingerprint(escaped)!=fingerprint(actual):
        raise ValueError('El Excel no conserva las celdas esperadas. No se confirmó la tabla.')
    return {'sheet':sheet,'rows':len(actual),'columns':list(actual.columns),'cells_sha256':fingerprint(actual)}


def verify_final_cells(summary, workbook):
    frame=read_excel_typed(workbook,'datos_estandar')
    expected=summary['cell_verification']
    original_columns=['orig__'+name for name in expected['columns']]
    if any(c not in frame for c in original_columns):
        raise ValueError('La entrega perdió columnas de la tabla unificada.')
    preserved=frame[original_columns].copy()
    preserved.columns=expected['columns']
    if fingerprint(preserved)!=expected['cells_sha256']:
        raise ValueError('La entrega cambió valores originales o su correspondencia. No se confirmó el resultado.')

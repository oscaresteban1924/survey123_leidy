"""Lectura de entradas y escritura puntual de celdas en una copia de la V9.1."""
from pathlib import Path
import os, posixpath, re, tempfile, zipfile
from collections import defaultdict
from lxml import etree as X
import openpyxl
from openpyxl.utils.datetime import to_excel
from datetime import date, datetime
from .modelo import text

COLUMNS={'Entrada':'ABCD','Contactos':'ABCDEFGHIJKL','Perfiles':'ACDEFGHIJKLMNOPQR','Lotes':'ABCDEFGHIJKLMO','Excepciones':'AFGHIJKLMNOPQRS','Extras':'ABCDE','Campos':'ABCDEF','Dominios':'ABCDEF'}
N='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
REL='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

class Book:
    def __init__(self,path):
        self.path=Path(path)
        self.rows={}; self.capacity={}
        wb=openpyxl.load_workbook(path,read_only=True,data_only=False)
        try:
            if 'V9.1' not in str(wb['Inicio']['B2'].value):raise ValueError('Seleccione el libro V9.1.')
            with zipfile.ZipFile(path) as package:
                structure=X.fromstring(package.read('xl/workbook.xml'))
                self.export_id=structure.findtext(".//"+N+"definedName[@name='_SIG_Exportacion']",default='').strip('"')
            self.default=wb['Inicio']['B27'].value
            self.epoch=wb.epoch
            for sheet,cols in COLUMNS.items():
                ws=wb[sheet];self.capacity[sheet]=ws.max_row-4
                if ws.max_row > 20004 or ws.max_column > 200:
                    raise ValueError('La hoja '+sheet+' supera el alcance de lectura admitido (20.000 filas).')
                data=[]
                for cells in ws.iter_rows(min_row=5,max_col=ord(cols[-1])-64):
                    row={}
                    for c in cols:
                        cell=cells[ord(c)-65]
                        if cell.data_type in ('f','e'):raise ValueError(f'Use un valor válido en {sheet} {cell.coordinate}.')
                        if cell.value is not None:row[c]=cell.value
                    if row:
                        if not text(row.get('A')):raise ValueError(f'Fila sin identificador en {sheet}.')
                        data.append(row)
                self.rows[sheet]=data
        finally:wb.close()
    def index(self,sheet):
        result={}
        for r in self.rows[sheet]:
            name=text(r['A'])
            if name in result:raise ValueError(f'Clave repetida en {sheet}: {name}')
            result[name]=r
        return result
    def bundles(self):
        profiles=self.index('Perfiles');lots=self.index('Lotes')
        overrides=self.index('Excepciones');contacts=self.index('Contactos')
        entries=self.index('Entrada')
        dangling=set(overrides)-set(entries)
        if dangling:raise ValueError('Excepciones sin capa en Entrada: '+', '.join(sorted(dangling)))
        grouped={}
        for s in ('Extras','Campos','Dominios'):
            grouped[s]=defaultdict(list)
            for r in self.rows[s]:
                if r['A'] not in entries:raise ValueError(f'{s}: capa sin fila en Entrada: {r["A"]}')
                grouped[s][r['A']].append(r)
        for name,e in entries.items():
            overrides_row=overrides.get(name,{})
            key=overrides_row.get('F') or self.default
            if key and key not in profiles:raise ValueError('Perfil inexistente: '+str(key))
            lot=lots.get(key,{})
            o={
                target:lot.get(src) for src,target in [('B','G'),('C','H'),('D','I'),('E','J'),('F','K'),('G','L'),('H','M'),('I','N'),('J','O'),('K','R'),('L','P'),('M','Q'),('O','S')]}
            o.update(overrides_row)
            yield name,(e,profiles.get(key,{}),o,grouped['Extras'][name],grouped['Campos'][name],grouped['Dominios'][name],contacts)

def write_copy(book,output,records,export_id=None):
    if any(book.rows.values()):raise ValueError('Use la plantilla V9.1 vacía como base de exportación.')
    for s,rows in records.items():
        if len(rows)>book.capacity[s]:raise ValueError(f'{s} necesita {len(rows)} filas. Capacidad {book.capacity[s]}. Exporte una selección menor.')
    output=Path(output)
    if output.exists():raise FileExistsError(str(output))
    with zipfile.ZipFile(book.path) as src:
        wb=X.fromstring(src.read('xl/workbook.xml'))
        if export_id:
            X.SubElement(wb.find(N+'definedNames'),N+'definedName',name='_SIG_Exportacion',hidden='1').text=chr(34)+export_id+chr(34)
        rel={r.get('Id'):r.get('Target') for r in X.fromstring(src.read('xl/_rels/workbook.xml.rels'))}
        sheets={}
        for s in wb.find(N+'sheets'):
            dest=rel[s.get(REL+'id')]
            sheets[(dest.lstrip('/') if dest.startswith('/') else posixpath.normpath('xl/'+dest))]=s.get('name')
        wb.find(N+'calcPr').attrib.update({'calcMode':'auto','fullCalcOnLoad':'1','forceFullCalc':'1'})
        with tempfile.NamedTemporaryFile(dir=output.parent,suffix='.xlsx',delete=False) as temp:tmp=Path(temp.name)
        try:
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as out:
                for path in src.namelist():
                    b=src.read(path);sheet=sheets.get(path)
                    if path=='xl/workbook.xml':b=X.tostring(wb)
                    if sheet in records and records[sheet]:
                        root=X.fromstring(b);cells={c.get('r'):c for c in root.iter(N+'c')}
                        for i,row in enumerate(records[sheet],5):
                            for col,val in row.items():
                                if val is None or val=='':continue
                                if col not in COLUMNS[sheet]:raise ValueError(f'Columna de salida inválida {sheet} {col}')
                                c=cells[col+str(i)]
                                if c.find(N+'f') is not None:raise ValueError('Intento de modificar una fórmula')
                                for old in list(c):c.remove(old)
                                if isinstance(val,(datetime,date,int,float)):
                                    c.set('t','n');X.SubElement(c,N+'v').text=str(to_excel(val,book.epoch) if isinstance(val,(datetime,date)) else val)
                                else:
                                    val=text(val)
                                    if len(val)>32767:raise ValueError(f'Texto excede la capacidad de Excel en {sheet} {col}{i}')
                                    c.set('t','inlineStr');X.SubElement(X.SubElement(c,N+'is'),N+'t').text=val
                        b=X.tostring(root)
                    out.writestr(path,b)
            # En Windows rename rechaza un destino existente.
            if output.exists():raise FileExistsError(str(output))
            tmp.rename(output)
        finally:tmp.unlink(missing_ok=True)

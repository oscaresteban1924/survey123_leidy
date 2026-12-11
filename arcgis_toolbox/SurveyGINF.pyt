# -*- coding: utf-8 -*-
"""ArcGIS Pro toolbox backed by the same application, not a divergent reimplementation."""
import json
import os
from pathlib import Path
import subprocess
import uuid
import arcpy

ROOT = Path(__file__).resolve().parent
SPECS = json.loads((ROOT / 'herramientas.json').read_text(encoding='utf-8'))

def parameter(label, name, datatype='GPString', required=True, multi=False):
    return arcpy.Parameter(displayName=label, name=name, datatype=datatype,
                           parameterType='Required' if required else 'Optional',
                           direction='Input', multiValue=multi)

def runtime_parameters():
    python = parameter('Python de Survey GINF (opcional si ya está instalado)', 'python_runtime', 'DEFile', False)
    python.filter.list = ['exe']
    return [python, parameter('Carpeta de trabajo y resultados', 'workspace', 'DEFolder')]

def executable(value):
    candidates = [Path(value)] if value else []
    config = ROOT / 'runtime.local.json'
    if not value and config.exists():
        candidates.append(Path(json.loads(config.read_text(encoding='utf-8'))['python']))
    version = (ROOT / 'VERSION').read_text().strip()
    candidates.append(Path(os.environ.get('LOCALAPPDATA', '')) / 'SurveyGINF' / version / 'Scripts/python.exe')
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError('Instale el paquete incluido con instalar.ps1 o seleccione el Python de Survey GINF. No modifique arcgispro-py3.')

def command(parameters, args, detached=False):
    python = executable(parameters[0].valueAsText)
    workspace = Path(parameters[1].valueAsText).resolve()
    if not workspace.is_dir():
        raise ValueError('Seleccione una carpeta de trabajo existente.')
    argv = [python, '-I', str(ROOT / 'runner.py')] + args
    # Geoprocessing may inject another interpreter's home/launcher into subprocesses.
    environment = {k: v for k, v in os.environ.items()
                   if k.upper() not in {'PYTHONHOME', 'PYTHONPATH', '__PYVENV_LAUNCHER__'}}
    environment['PYTHONIOENCODING'] = 'utf-8'
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    if detached:
        log = workspace / ('aplicacion_' + uuid.uuid4().hex[:8] + '.log')
        with log.open('w', encoding='utf-8') as handle:
            process = subprocess.Popen(argv, cwd=workspace, stdin=subprocess.DEVNULL,
                                       stdout=handle, stderr=handle, creationflags=flags, env=environment)
        arcpy.AddMessage('Aplicación iniciada. Se abrirá el navegador. Registro: ' + str(log))
        return process.pid
    result = subprocess.run(argv, cwd=workspace, stdin=subprocess.DEVNULL, capture_output=True,
                            encoding='utf-8', errors='replace', creationflags=flags,
                            env=environment)
    if result.stdout:
        arcpy.AddMessage(result.stdout)
    if result.returncode:
        arcpy.AddError(result.stderr or 'La validación detectó pendientes. Consulte los mensajes y resultados.')
        raise arcpy.ExecuteError

class Diagnosticar:
    def __init__(self):
        self.label = '01 · Comprobar instalación y respaldo'
        self.description = 'Verifica las huellas del respaldo y las dependencias sin modificar ArcGIS Pro.'
        self.category = 'Inicio'
    def getParameterInfo(self):
        return runtime_parameters()
    def execute(self, parameters, messages):
        import hashlib
        manifest = json.loads((ROOT / 'MANIFIESTO.json').read_text(encoding='utf-8'))
        for name, digest in manifest['files_sha256'].items():
            path = ROOT / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise RuntimeError('Respaldo incompleto o modificado: ' + name)
        arcpy.AddMessage('Integridad del respaldo verificada. SHA-256 no es una firma institucional.')
        command(parameters, ['doctor'])

class AbrirAplicacion:
    def __init__(self):
        self.label = '02 · Abrir aplicación completa'
        self.description = 'Crear y adaptar Survey123, unificar tablas, diccionarios, revisiones, recuperación y gestión de metadatos. Abre la interfaz guiada en el navegador.'
        self.category = 'Inicio'
    def getParameterInfo(self):
        return runtime_parameters()
    def execute(self, parameters, messages):
        command(parameters, ['gui'], detached=True)

class ExportarXML:
    def __init__(self):
        self.label = '03 · Descargar XML de una geodatabase'
        self.description = 'Lee metadatos originales sin modificar la geodatabase. Genera un ZIP con expediente distrital pendiente de revisión.'
        self.category = 'Metadatos'
    def getParameterInfo(self):
        return runtime_parameters() + [parameter('Geodatabase o conexión empresarial', 'geodatabase', 'DEWorkspace')]
    def execute(self, parameters, messages):
        import sys
        sys.path.insert(0, str(ROOT / 'aplicacion'))
        from survey_ginf.metadata_engine.sincronizar import inventory
        from survey_ginf.metadata_worker import read_geodatabase
        # Check external runtime before writing any outputs.
        executable(parameters[0].valueAsText)
        gdb = parameters[2].valueAsText
        layers = inventory(arcpy, gdb)
        if not layers:
            raise ValueError('La geodatabase no contiene capas o tablas compatibles.')
        directory = Path(parameters[1].valueAsText) / ('metadatos_' + uuid.uuid4().hex)
        output = directory / 'resultados'
        output.mkdir(parents=True)
        read_geodatabase({'gdb': gdb, 'mode': 'xml', 'layers': list(layers), 'output': str(output)})
        command(parameters, ['seal', str(directory)])

class CliTool:
    spec = None
    def __init__(self):
        self.label = self.spec['label']
        self.description = self.spec['description'] + ' Usa el motor original y conserva sus controles de aprobación. Los accesos a ArcGIS requieren un perfil guardado; no ingrese contraseñas en parámetros.'
        self.category = 'Procesamiento y control'
    def getParameterInfo(self):
        params = runtime_parameters()
        for index, item in enumerate(self.spec['args']):
            p = parameter(item['label'], 'arg_' + str(index), item['type'], item['required'], item['multi'])
            if item['choices']:
                p.filter.type = 'ValueList'
                p.filter.list = item['choices']
            if item['default'] is not None:
                p.value = item['default']
            params.append(p)
        return params
    def execute(self, parameters, messages):
        args = ['cli', self.spec['command']]
        for p, item in zip(parameters[2:], self.spec['args']):
            if item['boolean']:
                if p.value:
                    args.append(item['flag'])
                continue
            if p.valueAsText is None or p.valueAsText == '':
                continue
            values = [str(v) for v in p.values] if item['multi'] else [p.valueAsText]
            if item['append']:
                for value in values:
                    args.extend([item['flag'], value])
            else:
                if item['flag']:
                    args.append(item['flag'])
                args.extend(values)
        command(parameters, args)

TOOLS = [Diagnosticar, AbrirAplicacion, ExportarXML]
for spec in SPECS:
    name = 'Cmd' + ''.join(word.title() for word in spec['command'].split('-'))
    tool = type(name, (CliTool,), {'spec': spec, '__module__': __name__})
    globals()[name] = tool
    TOOLS.append(tool)

class Toolbox:
    def __init__(self):
        self.label = 'Survey GINF · Respaldo institucional'
        self.alias = 'surveyginf'
        self.tools = TOOLS

"""Native file/folder selection in an isolated GUI process (no browser upload)."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import threading

_dialog_lock = threading.Lock()


def validate_selection(value, kind):
    if not value:
        return {'cancelled': True, 'path': ''}
    path = Path(value).resolve()
    valid = path.suffix.lower() == '.' + kind and (path.is_dir() if kind == 'gdb' else path.is_file())
    if not valid:
        raise ValueError('Seleccione la carpeta que termina en .gdb.' if kind == 'gdb'
                         else 'Seleccione un archivo de conexión que termina en .sde.')
    return {'cancelled': False, 'path': str(path)}


def choose_geodatabase(kind, current=''):
    if kind not in {'gdb', 'sde'}:
        raise ValueError('Tipo de geodatabase no admitido.')
    if not _dialog_lock.acquire(blocking=False):
        raise RuntimeError('Ya hay una ventana de selección abierta. Seleccione una geodatabase o cierre esa ventana.')
    try:
        initial = Path(current).expanduser() if current else Path.home()
        if initial.suffix.lower() in {'.gdb', '.sde'}: initial = initial.parent
        if not initial.is_dir(): initial = Path.home()
        with tempfile.TemporaryDirectory(prefix='ginf-selector-') as temporary:
            config = Path(temporary) / 'request.json'
            result = Path(temporary) / 'response.json'
            config.write_text(json.dumps(dict(kind=kind, initial=str(initial), result=str(result))), encoding='utf-8')
            try:
                # Use the actual interpreter rather than the venv launcher so timeout
                # terminates the GUI process, without leaving an orphan dialog.
                completed = subprocess.run([getattr(sys, '_base_executable', sys.executable),
                    str(Path(__file__).resolve()), str(config)], capture_output=True, timeout=300,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            except subprocess.TimeoutExpired as error:
                raise RuntimeError('La ventana de selección se cerró por tiempo de espera. Pulse Buscar geodatabase para abrirla de nuevo.') from error
            if completed.returncode or not result.exists():
                raise RuntimeError('No se pudo abrir el selector del equipo. Abra la aplicación desde su lanzador de Windows.')
            payload = json.loads(result.read_text(encoding='utf-8'))
            if payload.get('error'):
                raise RuntimeError('No se pudo abrir el selector del equipo. Compruebe que Python incluya Tcl/Tk y que haya una sesión de escritorio activa.')
            return validate_selection(payload.get('path', ''), kind)
    finally:
        _dialog_lock.release()


def show_dialog(config):
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    try:
        options = dict(parent=root, initialdir=config['initial'])
        if config['kind'] == 'gdb':
            value = filedialog.askdirectory(title='Seleccionar geodatabase (.gdb)', mustexist=True, **options)
        else:
            value = filedialog.askopenfilename(title='Seleccionar conexión de geodatabase (.sde)',
                                               filetypes=[('Conexión ArcGIS', '*.sde')], **options)
        return {'path': value or ''}
    finally:
        root.destroy()


if __name__ == '__main__':
    config = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    try:
        result = show_dialog(config)
    except Exception:
        result = {'error': True}
    Path(config['result']).write_text(json.dumps(result), encoding='utf-8')

"""Local launch authentication and bounded request admission (no user identity claims)."""
import asyncio
import secrets
import tempfile
from pathlib import Path
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

MAX_BODY = 210 * 1024 * 1024
MAX_STORAGE = 2 * 1024 * 1024 * 1024
MAX_FILES = 20000


def storage_full(root):
    size = count = 0
    for path in Path(root).rglob('*'):
        if path.is_file():
            count += 1
            size += path.stat().st_size
            if count >= MAX_FILES or size >= MAX_STORAGE:
                return True
    return False


class LocalAccess:
    def __init__(self, app, token, root):
        self.app, self.token, self.root = app, token, root
        self.active = 0
        self.slots = asyncio.Semaphore(4)

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope['path'].startswith('/api/'):
            return await self.app(scope, receive, send)
        if scope['path'] == '/api/health' or scope['method'] == 'OPTIONS':
            return await self.app(scope, receive, send)
        headers = dict(scope['headers'])
        supplied = headers.get(b'authorization', b'')
        if not secrets.compare_digest(supplied, ('Bearer ' + self.token).encode()):
            return await JSONResponse({'detail': 'Acceso no autorizado. Abra la aplicación desde su lanzador.'}, 401)(scope, receive, send)
        if self.active >= 20:
            return await JSONResponse({'detail': 'Hay varias operaciones en curso. Espere y vuelva a intentarlo.'}, 429)(scope, receive, send)
        self.active += 1
        acquired = False
        try:
            try:
                await asyncio.wait_for(self.slots.acquire(), timeout=10)
                acquired = True
            except TimeoutError:
                return await JSONResponse({'detail': 'El servicio está ocupado. Vuelva a intentarlo.'}, 429)(scope, receive, send)
            if scope['method'] not in {'GET', 'HEAD'} and await run_in_threadpool(storage_full, self.root):
                return await JSONResponse({'detail': 'Se alcanzó la capacidad del espacio de trabajo (2 GB o 20000 archivos). Conserve un respaldo y libere espacio.'}, 507)(scope, receive, send)
            # Limit actual bytes before the multipart parser, including chunked requests.
            with tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as body:
                total = 0
                while True:
                    try:
                        message = await asyncio.wait_for(receive(), timeout=30)
                    except TimeoutError:
                        return await JSONResponse({'detail': 'La carga excedió el tiempo de espera.'}, 408)(scope, receive, send)
                    if message['type'] == 'http.disconnect':
                        return await JSONResponse({'detail': 'Solicitud interrumpida.'}, 499)(scope, receive, send)
                    chunk = message.get('body', b'')
                    total += len(chunk)
                    if total > MAX_BODY:
                        return await JSONResponse({'detail': 'La solicitud supera el límite de 210 MB.'}, 413)(scope, receive, send)
                    await run_in_threadpool(body.write, chunk)
                    if not message.get('more_body', False):
                        break
                body.seek(0)
                finished = False
                async def replay():
                    nonlocal finished
                    if finished:
                        return await receive()
                    chunk = body.read(65536)
                    finished = body.tell() == total
                    return {'type': 'http.request', 'body': chunk, 'more_body': not finished}
                await self.app(scope, replay, send)
        finally:
            if acquired:
                self.slots.release()
            self.active -= 1

"""Independent, in-memory portal credentials; no changes to online items."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
import uuid
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from typing import Literal
from .arcgis_service import Survey123Service, ArcGISUnavailable
from .connection_diagnostics import record_connection_failure
from . import metadata_online as online
from .metadata_management import save_json


class OnlineConnect(BaseModel):
    model_config = ConfigDict(extra='forbid')
    portal: str = Field(default='https://www.arcgis.com', max_length=500)
    username: str = Field(default='', max_length=200)
    password: SecretStr | None = None
    profile: str = Field(default='', max_length=200)
    reuse: bool = False


class OnlineSearch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(default='', max_length=200)
    scope: Literal['mine', 'organization'] = 'mine'
    start: int = Field(default=1, ge=1, le=10000)


class OnlineExport(BaseModel):
    model_config = ConfigDict(extra='forbid')
    connection_id: str = Field(pattern='^[a-f0-9]{32}$')
    item_ids: list[str] = Field(min_length=1, max_length=100)


@dataclass
class OnlineContext:
    lock: object = field(default_factory=threading.Lock)
    gis: object = None
    user: str = ''
    portal: str = ''
    connection_id: str = ''
    items: dict = field(default_factory=dict)
    busy: bool = False


def register_online_metadata_routes(app, store, home, gate):
    contexts = {}
    contexts_lock = threading.Lock()

    def context(session_id):
        state = store.get(session_id)
        with contexts_lock:
            return state, contexts.setdefault(session_id, OnlineContext())

    def summary(ctx, state):
        return dict(connected=ctx.gis is not None, user=ctx.user, portal=ctx.portal,
                    connection_id=ctx.connection_id, busy=ctx.busy,
                    can_reuse=bool(state.arcgis_user and state.arcgis.gis is not None))

    @app.get('/api/sessions/{session_id}/metadata/online')
    def online_state(session_id: str):
        state, ctx = context(session_id)
        return summary(ctx, state)

    @app.post('/api/sessions/{session_id}/metadata/online/connect')
    def connect(session_id: str, payload: OnlineConnect):
        state, ctx = context(session_id)
        with ctx.lock:
            if ctx.busy: raise HTTPException(409, 'Espere a que termine la descarga antes de cambiar la cuenta.')
            ctx.gis, ctx.user, ctx.portal, ctx.connection_id, ctx.items = None, '', '', '', {}
            try:
                if payload.reuse:
                    if not state.arcgis_user or state.arcgis.gis is None:
                        raise HTTPException(409, 'No hay una conexión activa de ArcGIS para reutilizar.')
                    gis, user = state.arcgis.gis, state.arcgis_user
                else:
                    if not payload.profile and not (payload.username and payload.password and payload.password.get_secret_value()):
                        raise HTTPException(422, 'Indique usuario y contraseña o un perfil guardado.')
                    service = Survey123Service()
                    user = service.connect(payload.portal, username=payload.username or None,
                        password=payload.password.get_secret_value() if payload.password else None, profile=payload.profile or None)
                    gis = service.gis
                portal = online.portal_url(gis)
            except (HTTPException, ArcGISUnavailable): raise
            except online.MetadataReadError as error:
                raise HTTPException(422, str(error)) from None
            except Exception as error:
                incident, detail = record_connection_failure(state.root / 'diagnosticos', 'authentication', error)
                raise HTTPException(502, f'{detail} Referencia: {incident}.') from None
            ctx.gis, ctx.user, ctx.portal, ctx.connection_id = gis, user, portal, uuid.uuid4().hex
            return summary(ctx, state)

    @app.post('/api/sessions/{session_id}/metadata/online/disconnect')
    def disconnect(session_id: str):
        state, ctx = context(session_id)
        with ctx.lock:
            if ctx.busy: raise HTTPException(409, 'Espere a que termine la descarga antes de desconectar.')
            ctx.gis, ctx.user, ctx.portal, ctx.connection_id, ctx.items = None, '', '', '', {}
            return summary(ctx, state)

    @app.post('/api/sessions/{session_id}/metadata/online/search')
    def search(session_id: str, payload: OnlineSearch):
        state, ctx = context(session_id)
        with ctx.lock:
            if ctx.gis is None: raise HTTPException(409, 'Conecte ArcGIS Online para consultar sus elementos.')
            if ctx.busy: raise HTTPException(409, 'Espere a que termine la descarga antes de buscar.')
            try:
                result = online.search_items(ctx.gis, ctx.user, payload.text, payload.scope, payload.start)
            except online.MetadataReadError as error: raise HTTPException(422, str(error)) from None
            except Exception as error:
                incident, _ = record_connection_failure(state.root / 'diagnosticos', 'metadata_search', error)
                raise HTTPException(502, f'No se pudo consultar el contenido del portal. Revise la conexión y los permisos. Referencia: {incident}.') from None
            ctx.items.update({item['id']: item for item in result['items']})
            return {**result, 'connection_id': ctx.connection_id}

    @app.post('/api/sessions/{session_id}/metadata/online/export')
    def export(session_id: str, payload: OnlineExport):
        state, ctx = context(session_id)
        with ctx.lock:
            if ctx.gis is None or payload.connection_id != ctx.connection_id:
                raise HTTPException(409, 'La conexión cambió. Busque y seleccione los elementos de nuevo.')
            if len(set(payload.item_ids)) != len(payload.item_ids) or not set(payload.item_ids) <= set(ctx.items):
                raise HTTPException(422, 'Seleccione elementos de la lista consultada, sin duplicarlos.')
            if not gate.acquire(blocking=False): raise HTTPException(409, 'Hay una operación de metadatos en curso. Espere a que termine.')
            try:
                key = uuid.uuid4().hex
                directory = home(session_id) / key
                directory.mkdir()
                items = [ctx.items[key].copy() for key in payload.item_ids]
                job = dict(id=key, mode='online_xml', source='ArcGIS Online', portal=ctx.portal, user=ctx.user,
                           gdb='', selection='', status='running', rows=[], xml_files=[], processed=0, total=len(items),
                           created_at=datetime.now(timezone.utc).isoformat())
                save_json(directory / 'job.json', job)
                ctx.busy = True
                gis = ctx.gis
                def run():
                    try: online.export_online(directory, job, gis, items)
                    except Exception:
                        job.update(status='failed', error='No se pudo preparar la carpeta de descarga. Revise el espacio disponible.')
                        save_json(directory / 'job.json', job)
                    finally:
                        with ctx.lock: ctx.busy = False
                        gate.release()
                threading.Thread(target=run, daemon=True).start()
                return job
            except Exception:
                ctx.busy = False
                gate.release()
                raise

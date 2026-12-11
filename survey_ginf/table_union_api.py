"""Session-scoped endpoints for the guided table union."""
import json
import shutil
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel, Field
from .table_union import UnionPlan, catalog, assemble, materialize

class CreateUnion(BaseModel):
    plan: UnionPlan
    token: str = Field(pattern=r'^[a-f0-9]{64}$')


def register_union_routes(app, store, assert_mutable, get_session):
    @app.get('/api/sessions/{session_id}/union/catalog')
    def union_catalog(session_id: str):
        state=store.get(session_id)
        with state.lock:
            assert_mutable(state)
            if (state.root/'union_evidence').exists():
                raise HTTPException(409,'Esta sesión ya contiene una tabla unificada. Regrese a las fuentes para cambiar la selección.')
            data=catalog(state)
            draft=state.root/'union_draft.json'
            data['draft']=None
            if draft.exists():
                try:
                    data['draft']=UnionPlan.model_validate_json(draft.read_text(encoding='utf-8')).model_dump()
                except (ValueError,OSError):
                    data['draft_warning']='No se pudo recuperar el borrador. Las fuentes se conservan.'
            return data

    @app.put('/api/sessions/{session_id}/union/draft')
    def union_draft(session_id: str, plan: UnionPlan):
        state=store.get(session_id)
        with state.lock:
            assert_mutable(state)
            path=state.root/'union_draft.json'
            temporary=path.with_suffix('.tmp')
            temporary.write_text(plan.model_dump_json(indent=2),encoding='utf-8')
            temporary.replace(path)
        return {'ok':True}

    @app.post('/api/sessions/{session_id}/union/preview')
    def union_preview(session_id: str, plan: UnionPlan):
        state=store.get(session_id)
        with state.lock:
            assert_mutable(state)
            try:
                _,_,summary=assemble(state,plan)
            except (ValueError,KeyError,OSError) as exc:
                raise HTTPException(422,str(exc)) from exc
            union_draft(session_id,plan)
            return summary

    @app.post('/api/sessions/{session_id}/union/create')
    def union_create(session_id: str, payload: CreateUnion):
        state=store.get(session_id)
        with state.lock:
            assert_mutable(state)
            target=None
            # Recompute before creating a session, so changed sources never create a delivery.
            try:
                _,_,summary=assemble(state,payload.plan)
                if summary['token']!=payload.token:
                    raise ValueError('Las fuentes o las correspondencias cambiaron. Repita la vista previa.')
                target=store.create()
                for setting in ('workers','resume','require_approved_recipe','policy_path','rules_path'):
                    setattr(target,setting,getattr(state,setting))
                materialize(state,target,payload.plan,payload.token)
                store.save(target)
            except (ValueError,KeyError,OSError) as exc:
                if target is not None and target.root.resolve().parent==store.root.resolve():
                    shutil.rmtree(target.root)
                    with store.lock:
                        store.sessions.pop(target.id,None)
                raise HTTPException(422,str(exc)) from exc
            return {'session':get_session(target.id),'reconciliation':summary,'source_session':state.id}

"""Validación opt-in en staging. Sin --prepare/--publish no conecta al portal."""
import argparse
from datetime import datetime, timezone
from importlib.util import find_spec
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from survey_ginf.arcgis_service import Survey123Service
from survey_ginf.io_utils import file_sha256
from survey_ginf.release import build_release_candidate, publish_release_candidate, verify_release_candidate
from survey_ginf.territory import TerritoryResolver


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, default=Path('config/staging.local.json'))
    parser.add_argument('--output', type=Path, default=Path('validation/staging-live'))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--publish', type=Path, metavar='CANDIDATE')
    args = parser.parse_args()
    problems = []
    if find_spec('arcgis') is None:
        problems.append('SDK ArcGIS no instalado en este entorno')
    config = {}
    if not args.config.is_file():
        problems.append('Falta configuración local de portal, perfil y formulario de staging')
    else:
        config = json.loads(args.config.read_text(encoding='utf-8'))
        if config.get('environment') != 'staging':
            problems.append('environment debe ser staging')
        for key in ('portal', 'profile', 'expected_owner', 'prepared_by'):
            if not config.get(key) or config[key] in ('PERFIL_LOCAL_DE_PRUEBAS', 'USUARIO_DE_PRUEBAS', 'RESPONSABLE_DE_PREPARACION'):
                problems.append(f'Falta configurar {key}')
        if not config.get('portal', '').startswith('https://') or 'SU_ORGANIZACION' in config.get('portal', ''):
            problems.append('Portal de pruebas no válido')
        if not re.fullmatch('[0-9a-fA-F]{32}', config.get('source_item_id', '')):
            problems.append('ID de formulario no válido')
    args.output.mkdir(parents=True, exist_ok=True)
    status = {'status': 'BLOCKED' if problems else 'CONFIGURED_NOT_EXECUTED', 'issues': problems,
              'checked_utc': datetime.now(timezone.utc).isoformat(), 'remote_actions': False}
    if problems or not (args.prepare or args.publish):
        (args.output / 'status.json').write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(status, ensure_ascii=False))
        return 2 if problems else 0

    status['status'] = 'RUNNING'
    status['publication_requested'] = bool(args.publish)
    try:
        service = Survey123Service()
        username = service.connect(profile=config['profile'])
        normalize = lambda value: str(value).rstrip('/').casefold()
        if normalize(service.gis.url) != normalize(config['portal']) or normalize(username) != normalize(config['expected_owner']):
            raise RuntimeError('El perfil no corresponde al portal y usuario de pruebas configurados')
        source = service._source_item(config['source_item_id'])
        if normalize(source.owner) != normalize(config['expected_owner']):
            raise RuntimeError('El formulario de pruebas no pertenece al propietario configurado')
        if args.prepare:
            candidate = build_release_candidate(service, source.id, TerritoryResolver(), args.output / 'candidates',
                                                prepared_by=config['prepared_by'], use_js_projection=False)
            status.update(status=candidate.status, candidate=str(candidate.directory), release_id=candidate.release_id,
                          next_step='Revisar candidato y registrar aprobación independiente antes de --publish')
        else:
            candidate = args.publish.resolve()
            verified = verify_release_candidate(candidate)
            if not verified['ok'] or verified['manifest']['source']['item_id'] != source.id:
                raise RuntimeError('Candidato no válido o de otro formulario')
            # Comparar contenido extraído; los timestamps internos del ZIP no son identidad de datos.
            with TemporaryDirectory(prefix='ginf-staging-source-') as temporary:
                root = Path(temporary)
                def capture(folder):
                    folder.mkdir()
                    service._extract_source(service._source_item(source.id), folder)
                    tree = folder / 'source'
                    return {p.relative_to(tree).as_posix(): file_sha256(p) for p in tree.rglob('*') if p.is_file()}
                before = capture(root / 'before')
                try:
                    receipt = publish_release_candidate(service, candidate, new_title=f'GINF STAGING {source.title}')
                    if receipt.new_item_id == source.id:
                        raise RuntimeError('La copia no tiene un ID nuevo')
                    remote = service.gis.content.get(receipt.new_item_id)
                    if remote is None or remote.owner != source.owner:
                        raise RuntimeError('No se pudo verificar la copia remota')
                    try:
                        publish_release_candidate(service, candidate)
                    except RuntimeError as exc:
                        if 'PUBLICACION_RESERVADA' not in str(exc):
                            raise
                    else:
                        raise RuntimeError('No se bloqueó el segundo intento')
                    status.update(status='PASSED', remote_actions=True, new_item_id=receipt.new_item_id,
                                  receipt=str(receipt.receipt_path), duplicate_retry_blocked=True)
                finally:
                    after = capture(root / 'after')
                    status['source_content_unchanged'] = before == after
                    (args.output / 'source-integrity.json').write_text(json.dumps({'before': before, 'after': after}, indent=2))
                    if before != after:
                        status['status'] = 'FAILED_SOURCE_CHANGED'
                if status['status'] == 'FAILED_SOURCE_CHANGED':
                    raise RuntimeError('La fuente cambió durante la prueba; revisar evidencia')
    except Exception as exc:
        if status['status'] != 'FAILED_SOURCE_CHANGED':
            status['status'] = 'FAILED'
        status['error_type'] = type(exc).__name__
        raise
    finally:
        (args.output / 'status.json').write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding='utf-8')

    (args.output / 'status.json').write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(status, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

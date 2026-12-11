"""Read-only ArcGIS item metadata, using the authenticated portal session."""
from pathlib import Path
from urllib.parse import urlsplit
import csv
import io
import json
import os
import re
from lxml import etree
from .metadata_management import digest, finish_package, save_json

MAX_XML_BYTES = 10 * 1024 * 1024


class MetadataReadError(ValueError):
    """Only fixed, credential-free messages may be exposed from this exception."""


def portal_url(gis):
    value = str(gis.url).rstrip('/')
    if value.endswith('/sharing/rest'): value = value[:-len('/sharing/rest')]
    parsed = urlsplit(value)
    approved = {host.strip().lower() for host in os.environ.get('SURVEY_GINF_PORTAL_HOSTS', '').split(',') if host.strip()}
    host = (parsed.hostname or '').lower()
    if (parsed.scheme != 'https' or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.port not in (None, 443)
            or not (host == 'www.arcgis.com' or host.endswith('.maps.arcgis.com') or host in approved)):
        raise MetadataReadError('El portal conectado no está autorizado para descargar metadatos.')
    return value


def quote(value):
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"') + '"'


def search_items(gis, username, text='', scope='mine', start=1):
    if scope == 'mine':
        query = 'owner:' + quote(username)
    else:
        org = gis.properties.get('id')
        if not org: raise MetadataReadError('No se pudo identificar la organización de esta cuenta.')
        query = 'orgid:' + quote(org)
    if text.strip():
        query += ' AND ' + ('id:' + text.strip() if re.fullmatch('[a-fA-F0-9]{32}', text.strip()) else 'title:' + quote(text.strip()))
    result = gis.content.advanced_search(query=query, start=start, max_items=50,
                                        sort_field='title', sort_order='asc', as_dict=True)
    items = []
    for row in result.get('results', []):
        item_id = str(row.get('id', ''))
        if not re.fullmatch('[a-fA-F0-9]{32}', item_id): continue
        items.append(dict(id=item_id, title=str(row.get('title') or item_id),
                          owner=str(row.get('owner', '')), type=str(row.get('type', ''))))
    next_start = int(result.get('nextStart') or -1)
    return dict(items=items, total=int(result.get('total', len(items))),
                next_start=next_start if start < next_start <= 10000 else -1)


def metadata_bytes(gis, item_id):
    if not re.fullmatch('[a-fA-F0-9]{32}', item_id): raise MetadataReadError('Identificador de elemento no válido.')
    # Recheck permission after search; never follow an item's external service URL.
    item = gis.content.get(item_id)
    if item is None: raise MetadataReadError('El elemento ya no existe o la cuenta no tiene acceso.')
    endpoint = portal_url(gis) + '/sharing/rest/content/items/' + item_id + '/info/metadata/metadata.xml'
    response = gis.session.get(endpoint, stream=True, timeout=(10, 45), allow_redirects=False)
    try:
        if response.status_code in {401, 403, 498, 499}:
            raise MetadataReadError('ArcGIS rechazó el acceso. Revise los permisos o vuelva a iniciar sesión.')
        if response.status_code == 404: return None
        if 300 <= response.status_code < 400:
            raise MetadataReadError('El portal redirigió la solicitud. Conecte con la dirección correcta de su organización.')
        data = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            data.extend(chunk)
            if len(data) > MAX_XML_BYTES: raise MetadataReadError('El XML supera el límite de 10 MB por elemento.')
        raw = bytes(data)
        try: payload = json.loads(raw)
        except (ValueError, UnicodeError): payload = None
        if isinstance(payload, dict) and 'error' in payload:
            problem = payload['error']
            if str(problem.get('code')) in {'401', '403', '498', '499'}:
                raise MetadataReadError('La sesión venció o no tiene permiso para consultar los metadatos.')
            message = str(problem.get('message', '')).lower()
            if 'metadata for item not found' in message: return None
            raise MetadataReadError('ArcGIS no pudo entregar los metadatos de este elemento.')
        if raw.strip().lower().startswith(b'metadata for item not found'): return None
        if response.status_code >= 400: raise MetadataReadError('El portal devolvió un error al consultar el XML.')
        if not raw.strip(): return None
        try:
            tree = etree.parse(io.BytesIO(raw), etree.XMLParser(resolve_entities=False, no_network=True))
            if tree.docinfo.doctype or etree.QName(tree.getroot()).localname not in {'metadata', 'MD_Metadata', 'MI_Metadata', 'Record'}:
                raise ValueError()
        except (ValueError, etree.XMLSyntaxError):
            raise MetadataReadError('La respuesta no es un XML de metadatos admitido; no se guardó como metadato.') from None
        return raw
    finally:
        response.close()


def export_online(directory, job, gis, items):
    output = directory / 'resultados'
    output.mkdir()
    xml_dir = output / 'XML'
    xml_dir.mkdir()
    job['rows'], job['xml_files'] = [], []
    failures = 0
    total_bytes = 0
    try:
        for item in items:
            row = {'Elemento': item['title'], 'ID': item['id'], 'Estado': '', 'Detalle': ''}
            try:
                raw = metadata_bytes(gis, item['id'])
                if raw is None:
                    row.update(Estado='Sin XML disponible', Detalle='El portal no devolvió un XML de metadatos para este elemento.')
                else:
                    total_bytes += len(raw)
                    if total_bytes > 100 * 1024 * 1024: raise MetadataReadError('Se alcanzó el límite de 100 MB por lote. Descargue una selección menor.')
                    target = xml_dir / (item['id'] + '.xml')
                    target.write_bytes(raw)
                    job['xml_files'].append({**item, 'file': target.relative_to(output).as_posix(), 'sha256': digest(target)})
                    row.update(Estado='XML exportado', Detalle=target.name)
            except MetadataReadError as error:
                failures += 1
                row.update(Estado='Requiere atención', Detalle=str(error))
            except Exception:
                failures += 1
                row.update(Estado='Requiere atención', Detalle='No se pudo consultar este elemento. Revise la conexión y sus permisos.')
            job['rows'].append(row)
            job['processed'] = len(job['rows'])
            save_json(directory / 'job.json', job)
        job.update(status='failed' if failures else 'completed',
                   error=f'{failures} elemento(s) requieren revisión. Se conservan las descargas obtenidas.' if failures else '')
        save_json(output / 'INDICE_XML.json', job['xml_files'])
        with (output / 'resultado.csv').open('w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=['Elemento', 'ID', 'Estado', 'Detalle'])
            writer.writeheader()
            for row in job['rows']:
                writer.writerow({k: "'"+v if v.lstrip().startswith(('=', '+', '-', '@')) else v for k,v in row.items()})
        job['package_sha256'] = finish_package(output, job)
    except Exception:
        job.update(status='failed', error='No se pudo completar el paquete. Los archivos obtenidos se conservaron en la carpeta de resultados.')
    finally:
        save_json(directory / 'job.json', job)

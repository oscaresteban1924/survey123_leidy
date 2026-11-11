"""Read-only source diagnostics. Findings never remove or modify source records."""
from collections import defaultdict
from datetime import datetime, timezone

import pandas as pd

from .detector import detect_mapping
from .io_utils import file_sha256, read_table

PROFILE_LIMIT = 50000


def review_sources(files, names, metadata):
    items, hashes, coverage = [], defaultdict(list), defaultdict(list)
    for identifier, path in files.items():
        item = {'id': identifier, 'name': names.get(identifier, path.name), 'warnings': []}
        try:
            digest = file_sha256(path)
            frame = read_table(path)
            sample = frame.head(PROFILE_LIMIT)
            columns = [str(column) for column in frame.columns]
            blank = sample.isna() | sample.apply(lambda column: column.map(lambda value: isinstance(value, str) and not value.strip()))
            empty_columns = [str(column) for column in sample.columns if len(sample) and blank[column].all()]
            recipe = detect_mapping(frame).recipe
            id_column = recipe.id_source
            ids = sample[id_column] if id_column in sample.columns else None
            if ids is not None:
                ids = ids[~blank[id_column]].map(lambda value: str(value).strip())
            repeated_ids = int(ids.duplicated(keep=False).sum()) if ids is not None else None
            repeated_rows = int(sample.duplicated(keep=False).sum())
            item.update(ok=True, sha256=digest, rows=len(frame), columns=columns,
                        sheet=str(frame.attrs.get('source_sheet') or frame.attrs.get('source_layer') or ''),
                        available_sheets=frame.attrs.get('available_sheets', []),
                        checked_rows=len(sample), sampled=len(frame) > PROFILE_LIMIT,
                        empty_columns=empty_columns, repeated_rows=repeated_rows,
                        id_column=id_column, repeated_ids=repeated_ids,
                        missing_ids=int(blank[id_column].sum()) if ids is not None else None,
                        preview=[{str(k): '' if pd.isna(v) else str(v)[:200] for k, v in row.items()}
                                 for row in sample.iloc[:5, :12].to_dict('records')])
            if not len(frame):
                item['warnings'].append('La fuente no contiene registros.')
            if repeated_rows:
                item['warnings'].append(f'{repeated_rows} filas coinciden con otras filas de esta fuente. Revise antes de excluirlas.')
            if repeated_ids:
                item['warnings'].append(f'{repeated_ids} filas tienen identificadores repetidos. Pueden corresponder a repeticiones o a duplicados.')
            if ids is None:
                item['warnings'].append('No se detectó un identificador. Confirme su columna en el siguiente paso.')
            if empty_columns:
                item['warnings'].append(f'Columnas sin valores en las filas revisadas: {len(empty_columns)}.')
            if len(item['available_sheets']) > 1:
                item['warnings'].append('Este libro tiene varias hojas: el procesamiento utiliza la hoja indicada. Para incluir otras, cárguelas como archivos independientes.')
            if metadata.get(identifier, {}).get('survey_source', {}).get('relationships'):
                item['warnings'].append('Contiene relaciones de Survey123. Las tablas se procesan por separado; no se reconstruyen sus relaciones en las capas de salida.')
            hashes[digest].append(identifier)
            for column in columns:
                coverage[column].append(identifier)
        except Exception:
            item.update(ok=False, error='No se pudo leer esta fuente. Compruebe que el archivo no esté dañado y que incluya una tabla válida.')
        items.append(item)
    valid = [item for item in items if item.get('ok')]
    return {'created_at': datetime.now(timezone.utc).isoformat(), 'files': items,
            'total_rows': sum(item['rows'] for item in valid), 'readable': len(valid),
            'unreadable': len(items) - len(valid), 'profile_limit': PROFILE_LIMIT,
            'duplicate_files': [ids for ids in hashes.values() if len(ids) > 1],
            'common_columns': [column for column, ids in coverage.items() if len(ids) == len(valid)],
            'column_coverage': [{'column': column, 'file_ids': ids} for column, ids in coverage.items()],
            'schema_count': len({tuple(sorted(item['columns'])) for item in valid})}

"""Make global XLSForm pagination cover every root-level section."""


def normalize_pages(sheet):
    """Use only when settings.style=pages, before language columns are expanded.

    Root modules become pages. Consecutive ungrouped questions get a generated
    page; repeats retain their hierarchy and therefore their storage scopes.
    """
    headers = [cell.value for cell in sheet[1]]
    source = [dict(zip(headers, row)) for row in sheet.iter_rows(min_row=2, values_only=True)]
    output, depth, loose, count = [], 0, False, 0
    for row in source:
        kind = str(row.get('type') or '').replace('_', ' ')
        if kind.startswith('begin '):
            if depth == 0:
                if loose:
                    output.append({'type': 'end group'})
                    loose = False
                row['appearance'] = 'field-list'
            depth += 1
        elif kind.startswith('end '):
            depth -= 1
        elif depth == 0 and not loose:
            count += 1
            output.append({'type': 'begin group', 'name': f'ginf_page_{count}',
                           'label': 'Datos generales' if count == 1 else 'Preguntas generales',
                           'appearance': 'field-list'})
            loose = True
        output.append(row)
    if loose:
        output.append({'type': 'end group'})
    sheet.delete_rows(2, sheet.max_row)
    for row in output:
        sheet.append([row.get(header) for header in headers])

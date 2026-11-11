"""Portable report covers using unmodified official institutional assets."""
from pathlib import Path
from base64 import b64encode
from html import escape

MANUAL_URL = 'https://www.medellin.gov.co/es/wp-content/uploads/2026/08/Manual-de-Identidad-Visual_V20.pdf'

def add_report_cover(document: str, title: str, subtitle: str) -> str:
    root = Path(__file__).parent / 'resources' / 'branding'
    def logo(name, alt):
        data = b64encode((root / (name + '.png')).read_bytes()).decode('ascii')
        return f'<img class="cover-{name}" src="data:image/png;base64,{data}" alt="{escape(alt)}">'
    style = '''<style>
    .institutional-cover{box-sizing:border-box;background:white;color:#23343d;padding:48px 40px;margin:0 0 32px;min-height:620px;display:flex;flex-direction:column;border:0;border-top:5px solid #00aeef;border-radius:0;font-family:Arial,sans-serif}
    .institutional-cover h1{color:#003a57;font-size:36px;line-height:1.2;max-width:700px;margin:24px 0}
    .institutional-cover p{line-height:1.6;max-width:650px}
    .cover-logos{display:flex;align-items:center;justify-content:center;gap:64px;margin-top:auto;padding:40px 24px}
    .cover-logos img{display:block;object-fit:contain;height:auto;width:240px}
    .cover-logos .cover-edu{width:220px}
    .cover-manual{font-size:12px;color:#003a57}
    @media(max-width:650px){.institutional-cover{padding:24px 16px}.cover-logos{flex-direction:column;gap:32px}.cover-medellin{order:-1}}
    @media print{.institutional-cover{min-height:240mm;break-after:page;page-break-after:always}.cover-logos{flex-direction:row}.cover-medellin{order:0}.cover-logos img{width:50mm}.cover-logos .cover-edu{width:46mm}}
    </style>'''
    cover = (f'<section class="institutional-cover" aria-label="Portada institucional"><small>SURVEY GINF</small>'
             f'<h1>{escape(title)}</h1><p>{escape(subtitle)}</p><p>Documento técnico para revisión. Su generación no constituye aprobación institucional.</p>'
             '<div class="cover-logos">' + logo('edu', 'Empresa de Desarrollo Urbano — EDU')
             + logo('medellin', 'Alcaldía de Medellín — Distrito de Ciencia, Tecnología e Innovación')
             + f'</div><a class="cover-manual" href="{MANUAL_URL}">Manual de identidad visual de Medellín</a></section>')
    return document.replace('<main>', '<main>' + style + cover, 1)

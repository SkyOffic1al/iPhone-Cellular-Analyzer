"""Assemble the production assets for local browser tests. No private input required."""
from pathlib import Path
import json


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'


def read(name):
    return (WEB / name).read_text(encoding='utf8')


def page(data, append=''):
    scripts = ('model', 'icons', 'quality', 'timeline', 'distribution', 'insights', 'failure-review', 'app')
    styles = ('style', 'timeline', 'distribution', 'insights', 'failure-review')
    js = 'const schema=' + read('schema.json') + ';\n' + '\n'.join(read(s + '.js') for s in scripts)
    css = '\n'.join(read(s + '.css') for s in styles)
    logo = (ROOT / 'docs/assets/logo.svg').read_text(encoding='utf8')
    return (read('template.html').replace('__BRAND_LOGO__', logo)
            .replace('__STYLE__', css).replace('__APP__', js + '\n' + append)
            .replace('__DATA__', json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')))

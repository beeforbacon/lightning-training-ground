#!/usr/bin/env python3
"""Create a static recorded-demo build; never publish or include a live backend."""

import hashlib
import json
import re
import shutil
from pathlib import Path

from catalog import CATALOG
from foundations import build_recording as build_foundations_recording
from site_assets import STATIC_FILES
from web_model import build_recording

ROOT = Path(__file__).resolve().parents[1]
STATIC_FLAG = 'data-static-build'


def static_page(html):
    """Mark a page as the static build: its scripts then never request the live API."""
    flagged, count = re.subn(r'<html\b', f'<html {STATIC_FLAG}', html, count=1)
    if count != 1:
        raise ValueError('Static page has no <html> element to flag')
    return flagged


def build(root=ROOT, output=None):
    web = root / 'web'
    output = output or root / 'dist'
    if output.is_symlink():
        raise ValueError('Refusing symlinked static output')
    if output.exists():
        shutil.rmtree(output)
    output.mkdir()
    for name in STATIC_FILES:
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(web / name, target)
    pages = {
        'playground.html': (web / 'playground.html')
        .read_text()
        .replace('index.html', 'sandbox.html'),
        'foundations.html': (web / 'foundations.html')
        .read_text()
        .replace('index.html', 'sandbox.html'),
        'basics.html': (web / 'basics.html').read_text().replace('index.html', 'sandbox.html'),
        'sandbox.html': (web / 'index.html').read_text(),
        'help.html': (web / 'help.html').read_text().replace('index.html', 'sandbox.html'),
    }
    landing = (web / 'welcome.html').read_text().replace('index.html', 'sandbox.html')
    pages['index.html'] = pages['welcome.html'] = landing.replace('welcome.html', 'index.html')
    # A newly published page must not reuse a previous build's cached CSS or JS.
    versions = {
        name: hashlib.sha256((output / name).read_bytes()).hexdigest()[:12]
        for name in STATIC_FILES
        if name.endswith(('.css', '.js'))
    }

    def version_asset(match):
        name = match['name']
        return f'{match[0]}?v={versions[name]}'

    for name, html in pages.items():
        versioned = re.sub(
            r'(?:href|src)="(?P<name>[\w./-]+\.(?:css|js))(?=")', version_asset, html
        )
        (output / name).write_text(static_page(versioned))
    (output / 'recordings').mkdir()
    for scenario in CATALOG:
        # Regenerate from validated source, not from an unchecked hand-edited bundle.
        data = build_recording(root, scenario)
        (output / 'recordings' / (scenario + '.json')).write_text(json.dumps(data, indent=2) + '\n')
    (output / 'recordings/network-foundations.json').write_text(
        json.dumps(build_foundations_recording(root), indent=2) + '\n'
    )
    files = {
        str(p.relative_to(output)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(output.rglob('*'))
        if p.is_file()
    }
    (output / 'manifest.json').write_text(
        json.dumps(
            {
                'schema_version': 1,
                'kind': 'static_recorded_demo',
                'scenarios': list(CATALOG),
                'lessons': ['network-foundations'],
                'files_sha256': files,
            },
            indent=2,
        )
        + '\n'
    )
    return output


if __name__ == '__main__':
    print(build())

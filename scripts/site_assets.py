"""Every web asset, listed once: served by serve_dashboard.py and copied by build_site.py."""

from pathlib import PurePosixPath

from catalog import CATALOG

PAGES = (
    'index.html',
    'welcome.html',
    'help.html',
    'foundations.html',
    'basics.html',
    'playground.html',
)
# Add new scripts, styles and fonts here; both the live server and the static build use it.
STATIC_FILES = (
    'playground.js',
    'playground.css',
    'app.js',
    'style.css',
    'foundations.js',
    'foundations.css',
    'basics.js',
    'basics.css',
    'shared/tokens.css',
    'shared/dom.js',
    'shared/api.js',
    'shared/format.js',
    'fonts/ubuntu.ttf',
    'fonts/ubuntu-sans.ttf',
    'fonts/LICENSE.txt',
)
MIME_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.json': 'application/json',
    '.ttf': 'font/ttf',
    '.txt': 'text/plain; charset=utf-8',
}


def recordings():
    return tuple(f'recordings/{key}.json' for key in CATALOG) + (
        'recordings/network-foundations.json',
    )


def mime_type(name):
    return MIME_TYPES[PurePosixPath(name).suffix]


def served_files():
    """URL path -> file under web/, for the live server's allowlist."""
    files = {'/': 'index.html'}
    files.update({f'/{name}': name for name in (*PAGES, *STATIC_FILES, *recordings())})
    return files

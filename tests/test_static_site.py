"""The distributable demo must have complete local assets and verified recordings."""

import hashlib
import json
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_site import build


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ('src', 'href') and value:
                parsed = urlsplit(value)
                if not parsed.scheme and parsed.path:
                    self.targets.append(parsed.path)


class HtmlFlags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.flags = None

    def handle_starttag(self, tag, attrs):
        if tag == 'html' and self.flags is None:
            self.flags = {key for key, _ in attrs}


def html_flags(path):
    parser = HtmlFlags()
    parser.feed(path.read_text())
    return parser.flags


class AssetList(unittest.TestCase):
    def test_every_file_a_page_loads_is_in_the_one_asset_list(self):
        from site_assets import PAGES, STATIC_FILES, served_files

        served = set(served_files().values())
        for page in PAGES:
            links = Links()
            links.feed((ROOT / 'web' / page).read_text())
            for target in links.targets:
                if target.endswith('.html'):
                    self.assertIn(target, PAGES, page)
                else:
                    self.assertIn(target, STATIC_FILES, f'{page} loads {target}')
        for name in served:
            self.assertTrue((ROOT / 'web' / name).is_file(), name)


class StaticSite(unittest.TestCase):
    def setUp(self):
        # Build into a temporary directory: tests must not replace the developer's dist/.
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)

    def test_build_is_self_contained_and_manifest_matches_actual_files(self):
        output = build(ROOT, Path(self.temporary.name) / 'dist')
        manifest = json.loads((output / 'manifest.json').read_text())
        self.assertEqual(
            set(manifest['scenarios']),
            {'outbound-liquidity', 'disconnected-peer', 'expired-invoice'},
        )
        for relative, expected in manifest['files_sha256'].items():
            path = output / relative
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)
            self.assertNotIn(path.suffix, ('.py', '.macaroon', '.key', '.pem', '.log', '.db'))
        for path in output.glob('*.html'):
            parser = Links()
            parser.feed(path.read_text())
            for relative in parser.targets:
                self.assertTrue(
                    (path.parent / relative).exists(), f'{path.name}: missing {relative}'
                )
        for scenario in manifest['scenarios']:
            recording = json.loads((output / 'recordings' / f'{scenario}.json').read_text())
            self.assertEqual(recording['scenario_id'], scenario)
            self.assertTrue(all(recording['provenance']['lifecycle_checks'].values()))
        self.assertIn('sandbox.html?scenario=expired-invoice', (output / 'index.html').read_text())

    def test_only_built_pages_carry_the_static_build_flag(self):
        # The flag tells the frontend never to request the live API.
        output = build(ROOT, Path(self.temporary.name) / 'dist')
        built = sorted(output.glob('*.html'))
        self.assertEqual(
            [path.name for path in built],
            [
                'basics.html',
                'foundations.html',
                'help.html',
                'index.html',
                'playground.html',
                'sandbox.html',
                'welcome.html',
            ],
        )
        for path in built:
            self.assertIn('data-static-build', html_flags(path), path.name)
        for path in sorted((ROOT / 'web').glob('*.html')):
            self.assertNotIn('data-static-build', html_flags(path), path.name)

    def test_assets_follow_content_and_logo_is_bounded_without_css(self):
        site = build(ROOT, Path(self.temporary.name) / 'dist')
        for page in site.glob('*.html'):
            html = page.read_text()
            logo = re.search(r'<svg[^>]*viewBox="0 0 32 42"[^>]*>', html)
            self.assertIsNotNone(logo, page.name)
            for attr in ('width="25"', 'height="33"', 'fill="currentColor"'):
                self.assertIn(attr, logo.group(), page.name)
            assets = re.findall(r'(?:href|src)="([^"?]+\.(?:css|js))([^" ]*)"', html)
            self.assertIn('style.css', dict(assets))
            for name, query in assets:
                digest = hashlib.sha256((site / name).read_bytes()).hexdigest()[:12]
                self.assertEqual(query, '?v=' + digest, (page.name, name))

    def test_playground_is_reachable_and_separate_from_regtest(self):
        site = build(ROOT, Path(self.temporary.name) / 'dist')
        for page in site.glob('*.html'):
            links = Links()
            links.feed(page.read_text())
            self.assertIn('playground.html', links.targets, page.name)
        html = (site / 'playground.html').read_text()
        self.assertIn('Network sketch', html)
        self.assertIn('sandbox.html', html)
        self.assertNotIn('shared/api.js', html)
        self.assertNotRegex((site / 'playground.js').read_text(), r'fetch\s*\(|/api/|postAction')

    def test_learner_pages_do_not_use_bare_blockchain(self):
        # AGENTS.md: say "Bitcoin" or "the Bitcoin blockchain", never a bare "blockchain".
        pattern = re.compile(r'(?<!Bitcoin )(?<!Bitcoin regtest )\bblockchain\b', re.IGNORECASE)
        for suffix in ('*.html', '*.js'):
            for path in sorted((ROOT / 'web').glob(suffix)):
                matches = pattern.findall(path.read_text())
                self.assertEqual(matches, [], f'{path.name} uses bare "blockchain"')

    def test_stage_zero_basics_is_conceptual_only(self):
        html = (ROOT / 'web/basics.html').read_text()
        js = (ROOT / 'web/basics.js').read_text()
        self.assertNotIn('shared/api.js', html)
        self.assertIn('ILLUSTRATION', html)
        self.assertNotIn('fetch(', js)
        self.assertNotIn('api/', js)


if __name__ == '__main__':
    unittest.main()

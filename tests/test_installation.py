"""Installation failures and overlapping use must preserve the active tools."""

import contextlib
import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import common
import install_tools as installer


def cached_component(downloads, name, *, bad_pin=False):
    directory = downloads / f'{name}-test'
    directory.mkdir(parents=True)
    archive = directory / f'{name}.tar.gz'
    with tarfile.open(archive, 'w:gz') as bundle:
        member = tarfile.TarInfo('bin/tool')
        member.size = 3
        bundle.addfile(member, io.BytesIO(b'new'))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = directory / f'{name}.txt'
    checksum.write_text(f'{digest}  {archive.name}\n')
    signature = directory / f'{name}.sig'
    signature.touch()
    return {
        'version': 'test',
        'archive': archive.name,
        'sha256': 'wrong' if bad_pin else digest,
        'checksum_file': checksum.name,
        'signature_file': signature.name,
        'url': 'unused',
        'checksum_url': 'unused',
        'signature_url': 'unused',
        'keys': [],
        'members': {'bitcoind' if name == 'bitcoin' else 'lnd': 'bin/tool'},
    }


class Installation(unittest.TestCase):
    def test_bad_second_archive_preserves_complete_previous_installation(self):
        with tempfile.TemporaryDirectory() as temporary:
            local = Path(temporary) / '.local'
            (local / 'downloads').mkdir(parents=True)
            (local / 'tools').mkdir()
            (local / 'tools/bitcoind').write_text('known-good binary')
            (local / 'installed.json').write_text('known-good record')
            manifest = {
                name: cached_component(local / 'downloads', name, bad_pin=name == 'lnd')
                for name in ['bitcoin', 'lnd']
            }
            with (
                patch.object(installer, 'LOCAL', local),
                patch.object(installer, 'verify_signature', return_value=[]),
                contextlib.redirect_stdout(io.StringIO()),
                self.assertRaisesRegex(RuntimeError, 'signed manifest'),
            ):
                installer.install_tools(manifest, offline=True)
            self.assertEqual((local / 'tools/bitcoind').read_text(), 'known-good binary')
            self.assertEqual({path.name for path in (local / 'tools').iterdir()}, {'bitcoind'})
            self.assertEqual((local / 'installed.json').read_text(), 'known-good record')
            self.assertEqual(list(local.glob('install-*')), [])

    def test_versioned_cache_does_not_reuse_stale_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            local = Path(temporary) / '.local'
            manifest = {
                name: cached_component(local / 'downloads', name) for name in ['bitcoin', 'lnd']
            }
            (local / 'downloads/bitcoin-old').mkdir()
            (local / 'downloads/bitcoin-old/bitcoin.txt').write_text('stale old-version checksums')
            (local / 'downloads/bitcoin.txt').write_text('stale unversioned checksums')
            with (
                patch.object(installer, 'LOCAL', local),
                patch.object(installer, 'verify_signature', return_value=[]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                installer.install_tools(manifest, offline=True)
            self.assertEqual((local / 'tools/bitcoind').read_bytes(), b'new')
            self.assertEqual(
                json.loads((local / 'installed.json').read_text())['artifacts']['bitcoin'][
                    'version'
                ],
                'test',
            )

    def test_activation_error_restores_old_tools_and_record(self):
        with tempfile.TemporaryDirectory() as temporary:
            local = Path(temporary) / '.local'
            (local / 'tools').mkdir(parents=True)
            (local / 'tools/bitcoind').write_text('old')
            (local / 'installed.json').write_text('old record')

            def stage(manifest, tools, *, offline):
                (tools / 'bitcoind').write_text('new')
                return {'new': 'record'}

            with (
                patch.object(installer, 'LOCAL', local),
                patch.object(installer, 'stage_components', side_effect=stage),
                patch.object(Path, 'replace', side_effect=OSError('simulated disk error')),
                self.assertRaises(OSError),
            ):
                installer.install_tools({}, offline=True)
            self.assertEqual((local / 'tools/bitcoind').read_text(), 'old')
            self.assertEqual((local / 'installed.json').read_text(), 'old record')

    def test_running_lab_prevents_tool_replacement(self):
        with tempfile.TemporaryDirectory() as temporary:
            local = Path(temporary) / '.local'
            with (
                common.toolchain_lock(local),
                patch.object(installer, 'LOCAL', local),
                patch.object(installer, 'stage_components') as stage,
                self.assertRaises(RuntimeError),
            ):
                installer.install_tools({}, offline=True)
            stage.assert_not_called()


if __name__ == '__main__':
    unittest.main()

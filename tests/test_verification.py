"""Release verification must require pinned signers, even with partial keyrings."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import install_tools as installer


class ReleaseSignatures(unittest.TestCase):
    def verify(self, status):
        fingerprint = 'A' * 40
        component = {
            'keys': [{'fingerprint': fingerprint, 'file': 'key.asc'}],
            'signature_file': 'checks.sig',
            'checksum_file': 'checks.txt',
        }

        def fake_gpg(home, *args):
            if '--fingerprint' in args:
                return SimpleNamespace(returncode=0, stdout=f'fpr:::::::::{fingerprint}:\n')
            return SimpleNamespace(returncode=2, stdout=status)

        with patch.object(installer, 'gpg', side_effect=fake_gpg):
            return installer.verify_signature(Path('.'), Path('.'), component)

    def test_missing_unrelated_keys_do_not_invalidate_required_valid_signer(self):
        self.assertEqual(
            self.verify('[GNUPG:] VALIDSIG subkey date timestamp 0 4 0 1 8 00 ' + 'A' * 40),
            ['A' * 40],
        )

    def test_unpinned_signer_cannot_substitute_for_required_signer(self):
        with self.assertRaises(RuntimeError):
            self.verify('[GNUPG:] VALIDSIG subkey date timestamp 0 4 0 1 8 00 ' + 'B' * 40)

    def test_bad_signature_rejects_otherwise_valid_bundle(self):
        with self.assertRaises(RuntimeError):
            self.verify(
                '[GNUPG:] VALIDSIG subkey date timestamp 0 4 0 1 8 00 '
                + 'A' * 40
                + '\n[GNUPG:] BADSIG key bad'
            )


if __name__ == '__main__':
    unittest.main()

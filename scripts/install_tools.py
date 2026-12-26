#!/usr/bin/env python3
"""Verify and install pinned upstream binaries without root or global changes."""

import argparse
import json
import platform
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from common import cli_main, digest, toolchain_lock

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / '.local'


def fetch(url, destination, offline):
    if destination.is_symlink():
        raise RuntimeError('Refusing symlinked download target')
    if destination.exists():
        return
    if offline:
        raise RuntimeError(f'Missing cached artifact: {destination.name}')
    temporary = destination.with_suffix(destination.suffix + '.part')
    if temporary.is_symlink():
        raise RuntimeError('Refusing symlinked partial download')
    try:
        subprocess.run(
            [
                'curl',
                '--fail',
                '--silent',
                '--show-error',
                '--location',
                '--proto',
                '=https',
                '--proto-redir',
                '=https',
                '--connect-timeout',
                '15',
                '--max-time',
                '180',
                '--output',
                str(temporary),
                url,
            ],
            check=True,
            timeout=190,
        )
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def gpg(home, *args):
    return subprocess.run(
        ['gpg', '--homedir', str(home), '--batch', '--no-autostart', *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


def verify_signature(home, downloads, component):
    required = {key['fingerprint'] for key in component['keys']}
    for key in component['keys']:
        # Import may return nonzero when an optional gpg-agent cannot start.
        # Inspect the actual public key fingerprint instead of ignoring it.
        gpg(home, '--import', str(downloads / key['file']))
        listed = gpg(home, '--with-colons', '--fingerprint', key['fingerprint'])
        if listed.returncode or f'fpr:::::::::{key["fingerprint"]}:' not in listed.stdout:
            raise RuntimeError('Required upstream signing key was not imported')
    checked = gpg(
        home,
        '--status-fd',
        '1',
        '--verify',
        str(downloads / component['signature_file']),
        str(downloads / component['checksum_file']),
    )
    status = checked.stdout.splitlines()
    if any(
        line.startswith(
            ('[GNUPG:] BADSIG', '[GNUPG:] REVKEYSIG', '[GNUPG:] EXPKEYSIG', '[GNUPG:] EXPSIG')
        )
        for line in status
    ):
        raise RuntimeError('Invalid or expired release signature')
    valid = {line.split()[-1] for line in status if line.startswith('[GNUPG:] VALIDSIG ')}
    # Core publishes signatures from many builders; absent unrelated keys can
    # make gpg exit 2. Require every pinned signer, not just exit status 0.
    if not required.issubset(valid):
        raise RuntimeError('Release lacks required valid signing fingerprints')
    return sorted(required)


def install_tools(manifest, *, offline=False):
    with toolchain_lock(LOCAL, exclusive=True):
        install_verified(manifest, offline=offline)


def install_verified(manifest, *, offline):
    for path in [LOCAL / 'downloads', LOCAL / 'tools', LOCAL / 'gnupg']:
        if path.is_symlink():
            raise RuntimeError('Refusing symlinked local installation directory')
        path.mkdir(mode=0o700, exist_ok=True)
        path.chmod(0o700)
    with tempfile.TemporaryDirectory(prefix='install-', dir=LOCAL) as temporary:
        staged = Path(temporary)
        stage_tools = staged / 'tools'
        stage_tools.mkdir()
        report = stage_components(manifest, stage_tools, offline=offline)
        stage_report = staged / 'installed.json'
        stage_report.write_text(json.dumps(report, indent=2) + '\n')
        tools = LOCAL / 'tools'
        backup = staged / 'previous-tools'
        # Both components must verify and extract before replacing any active
        # executable. Checks hold the same lock, so they cannot see the swap.
        try:
            tools.rename(backup)
            stage_tools.rename(tools)
            stage_report.replace(LOCAL / 'installed.json')
        except BaseException:
            if backup.exists():
                if tools.exists():
                    shutil.rmtree(tools)
                backup.rename(tools)
            raise
    print('Pinned toolchain installed locally')


def stage_components(manifest, stage_tools, *, offline):
    report = {
        'artifacts': {},
        'trust_bootstrap': 'Pinned fingerprints from official upstream HTTPS repositories; no external web-of-trust certification.',
    }
    for name in ['bitcoin', 'lnd']:
        component = manifest[name]
        downloads = LOCAL / 'downloads' / f'{name}-{component["version"]}'
        if downloads.is_symlink():
            raise RuntimeError('Refusing symlinked component cache')
        downloads.mkdir(mode=0o700, exist_ok=True)
        files = [
            (component['url'], component['archive']),
            (component['checksum_url'], component['checksum_file']),
            (component['signature_url'], component['signature_file']),
        ]
        files += [(key['url'], key['file']) for key in component['keys']]
        for url, filename in files:
            fetch(url, downloads / filename, offline)
        signers = verify_signature(LOCAL / 'gnupg', downloads, component)
        archive = downloads / component['archive']
        actual = digest(archive)
        checksums = {}
        for line in (downloads / component['checksum_file']).read_text().splitlines():
            parts = line.split()
            if len(parts) == 2:
                checksums[parts[1].lstrip('*')] = parts[0]
        if actual != component['sha256'] or checksums.get(archive.name) != actual:
            raise RuntimeError('Archive does not match both pin and signed manifest')
        binaries = {}
        with tarfile.open(archive, 'r:gz') as bundle:
            for executable, member_name in component['members'].items():
                member = bundle.getmember(member_name)
                if not member.isfile():
                    raise RuntimeError('Expected a regular executable in release archive')
                if Path(executable).name != executable:
                    raise RuntimeError('Executable name must be a plain filename')
                target = stage_tools / executable
                with bundle.extractfile(member) as src, target.open('wb') as dst:
                    shutil.copyfileobj(src, dst)
                target.chmod(0o755)
                binaries[executable] = digest(target)
        report['artifacts'][name] = {
            'version': component['version'],
            'archive_sha256': actual,
            'valid_primary_signers': signers,
            'binaries': binaries,
        }
        print(f'{name} {component["version"]}: signatures and checksum verified')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true', help='Use cached artifacts only')
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise RuntimeError('This pinned toolset supports Linux x86_64 only')
    if not shutil.which('gpg') or not shutil.which('curl'):
        raise RuntimeError('Install curl and gpg before running this installer')
    manifest = json.loads((ROOT / 'versions.json').read_text())
    install_tools(manifest, offline=args.offline)


if __name__ == '__main__':
    cli_main(main, 'Tool installation', extra_errors=(tarfile.TarError,))

"""Shared helpers: integrity, locking, private files, evidence writes and CLI entry points."""

import fcntl
import hashlib
import json
import os
import signal
import subprocess
from contextlib import contextmanager


class RequirementFailed(RuntimeError):
    """A capture-script check did not hold. Unlike `assert`, never skipped under `python -O`."""


def require(condition, message):
    if not condition:
        raise RequirementFailed(message)


def private_write(path, content):
    """Create a new 0600 file; refuses symlinks and existing files (no permission window)."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        stream.write(content)


def write_json_atomic(path, data):
    """Replace `path` in one step, so readers never see a partial file."""
    if path.is_symlink():
        raise ValueError('Refusing to write through a symlink')
    temporary = path.with_name(f'.{path.name}.tmp')
    temporary.unlink(missing_ok=True)
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    os.replace(temporary, path)
    return path


def write_evidence(path, report):
    """Write a passed report to `path`; a failed one beside it, never over passed evidence."""
    if report.get('outcome') != 'passed':
        path = path.with_name(f'{path.stem}.failed{path.suffix}')
    return write_json_atomic(path, report)


def _interrupt(signum, _frame):
    raise KeyboardInterrupt(f'signal {signum}')


def cli_main(function, label, extra_errors=()):
    """Run a command-line entry point so SIGTERM/SIGHUP still run cleanup `finally` blocks."""
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, _interrupt)
    try:
        return function()
    except KeyboardInterrupt:
        raise SystemExit(
            f'{label} interrupted. Owned processes were stopped where possible; '
            'check .lab for retained private run data.'
        ) from None
    except (
        RuntimeError,
        ValueError,
        KeyError,
        OSError,
        subprocess.SubprocessError,
        *extra_errors,
    ) as exc:
        raise SystemExit(f'{label} failed: {exc}') from None


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@contextmanager
def toolchain_lock(local, *, exclusive=False):
    if local.is_symlink():
        raise ValueError('Refusing symlinked local tool directory')
    local.mkdir(mode=0o700, exist_ok=True)
    descriptor = os.open(local / 'toolchain.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'a') as lock:
        try:
            mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            fcntl.flock(lock.fileno(), mode | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('Tool installation or a lab check is using the toolchain') from exc
        yield

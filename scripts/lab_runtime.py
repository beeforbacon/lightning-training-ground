#!/usr/bin/env python3
"""Owned disposable regtest lifecycle: start, guard, observe and clean up every lab run."""

import fcntl
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from common import digest, private_write, toolchain_lock, write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / '.lab'
TOOLS = ROOT / '.local' / 'tools'
# Connection lessons delay LND's automatic reconnects so a disconnect stays observable.
# LND's defaults are minbackoff=1s, maxbackoff=1h; lessons that state this read it here.
LESSON_BACKOFF_SECONDS = 3600
LESSON_BACKOFF_SCENARIOS = ('disconnected-peer', 'network-foundations')
# Private, per-run RPC failure details (method, exit code, stderr). Set only inside run_lab.
_rpc_log = None


class LabNotStarted(RuntimeError):
    """The lab could not begin (lock busy, toolchain check failed); nothing was started."""


def validate_scope(path, network):
    if network != 'regtest':
        raise ValueError('Only regtest is allowed')
    if LAB.is_symlink() or path.is_symlink():
        raise ValueError('Symlinked lab directories are forbidden')
    resolved = path.resolve()
    if resolved.parent != LAB.resolve() or not resolved.name.startswith('check-'):
        raise ValueError('Run directory must be a direct project-owned check directory')
    marker = resolved / '.failure-lab-owner'
    if marker.is_symlink() or not marker.is_file() or marker.read_text() != 'regtest-check-v1\n':
        raise ValueError('Missing run ownership marker')


def require_regtest(info):
    if info.get('chain') != 'regtest':
        raise ValueError('Bitcoin backend is not regtest')


def free_ports(count):
    sockets = []
    try:
        for _ in range(count):
            sock = socket.socket()
            sock.bind(('127.0.0.1', 0))
            sockets.append(sock)
        return [sock.getsockname()[1] for sock in sockets]
    finally:
        for sock in sockets:
            sock.close()


def run_command(command, *, timeout=5):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(
            'RPC deadline exceeded; inspect outcome before retrying a mutation'
        ) from None


def run_json(command, *, timeout=5, text_result=False):
    result = run_command(command, timeout=timeout)
    if result.returncode:
        # Errors can contain RPC credentials or environment details: details go to
        # the private run log; the public exception text stays fixed.
        record_rpc_failure(command, result)
        raise RuntimeError('RPC not ready or request rejected')
    return result.stdout.strip() if text_result else json.loads(result.stdout)


def record_rpc_failure(command, result):
    if _rpc_log is None:
        return
    method = next((arg for arg in command[1:] if not arg.startswith('-')), '?')
    entry = {
        'at_utc': datetime.now(UTC).isoformat(),
        'method': method,
        'returncode': result.returncode,
        'stderr': result.stderr[-2000:],
    }
    with _rpc_log.open('a') as log:
        log.write(json.dumps(entry) + '\n')


def wait_for(check, process, label, timeout=60):
    """Retry a read-only `check` until it succeeds; never pass a mutation here."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'{label} exited before readiness; inspect private run logs')
        try:
            return check()
        except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError):
            time.sleep(0.25)
    raise TimeoutError(f'{label} readiness timed out after {timeout}s')


def stop_owned(process):
    if process.poll() is None:
        process.send_signal(signal.SIGTERM)
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
            raise RuntimeError('Owned process required forced shutdown') from None
    return process.returncode


def check_binary_integrity():
    installed = json.loads((ROOT / '.local' / 'installed.json').read_text())
    manifest = json.loads((ROOT / 'versions.json').read_text())
    for name in ['bitcoin', 'lnd']:
        artifact = installed['artifacts'][name]
        if (
            artifact['archive_sha256'] != manifest[name]['sha256']
            or artifact['version'] != manifest[name]['version']
        ):
            raise RuntimeError('Installed artifact does not match version pin')
        if set(artifact['binaries']) != set(manifest[name]['members']):
            raise RuntimeError('Installed record is missing required executables')
        for executable, expected in artifact['binaries'].items():
            if (TOOLS / executable).is_symlink():
                raise RuntimeError('Refusing symlinked installed executable')
            if digest(TOOLS / executable) != expected:
                raise RuntimeError('Installed executable changed; rerun verified installer')


@contextmanager
def locked_lab():
    if LAB.is_symlink():
        raise ValueError('Refusing symlinked lab root')
    LAB.mkdir(mode=0o700, exist_ok=True)
    LAB.chmod(0o700)
    descriptor = os.open(LAB / 'check.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'a') as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('Another compatibility check is running') from exc
        yield


@dataclass
class Node:
    command: list[str]
    process: subprocess.Popen
    peer_port: int
    pubkey: str
    rest_port: int | None = None


@dataclass
class LabSession:
    bitcoin_command: list[str]
    core: subprocess.Popen
    nodes: dict[str, Node]


def compatibility_check():
    return run_lab()


def record_owned(path, owned):
    """Record owned PIDs with start time and executable, so cleanup can verify identity."""
    entries = []
    for name, process in owned:
        try:
            start_ticks = (Path('/proc') / str(process.pid) / 'stat').read_text().rsplit(')', 1)[1]
            start_ticks = int(start_ticks.split()[19])
            exe = os.readlink(Path('/proc') / str(process.pid) / 'exe')
        except (OSError, IndexError, ValueError):
            start_ticks, exe = None, None
        entries.append({'name': name, 'pid': process.pid, 'start_ticks': start_ticks, 'exe': exe})
    write_json_atomic(path, {'schema_version': 1, 'processes': entries})


def run_lab(
    *,
    aliases=('alice', 'bob'),
    exercise=None,
    scenario_id=None,
    enable_rest=False,
    report_name=None,
):
    """Start owned regtest nodes, run `exercise`, then stop and verify cleanup.

    Always writes a cleanup receipt to .lab/<report_name> (the latest run, passed or not;
    a receipt, not evidence). Raises LabNotStarted when nothing was started.
    """
    global _rpc_log
    if type(enable_rest) is not bool:
        raise ValueError('REST test mode must be an explicit boolean')
    if aliases not in [('alice', 'bob'), ('alice', 'router', 'bob')]:
        raise ValueError('Unsupported named lab topology')
    if scenario_id not in (
        None,
        'outbound-liquidity',
        'disconnected-peer',
        'expired-invoice',
        'network-foundations',
    ) or (scenario_id and not exercise):
        raise ValueError('Unsupported named lab scenario')
    report = {
        'schema_version': 1,
        'checked_at_utc': datetime.now(UTC).isoformat(),
        'outcome': 'failed',
        'scope': 'isolated regtest payment baseline'
        if exercise
        else 'two-node startup/shutdown only; no channels or payment validation',
        'checks': {},
        'versions': {},
        'shutdown': {},
    }
    if scenario_id:
        report['scenario_id'] = scenario_id
        report['scope'] = (
            'isolated regtest network foundations'
            if scenario_id == 'network-foundations'
            else 'isolated regtest failure exercise'
        )
    if report_name is not None and not re.fullmatch(r'last-[a-z0-9-]+-run\.json', report_name):
        raise ValueError('Unsupported receipt name')
    processes = []
    logs = []
    with ExitStack() as stack:
        try:
            stack.enter_context(toolchain_lock(ROOT / '.local'))
            stack.enter_context(locked_lab())
            check_binary_integrity()
        except (RuntimeError, ValueError, OSError, KeyError) as exc:
            raise LabNotStarted('The lab could not start; nothing was started') from exc
        stride = 3 if enable_rest else 2
        ports = free_ports(3 + stride * len(aliases))
        run = Path(tempfile.mkdtemp(prefix='check-', dir=LAB))
        private_write(run / '.failure-lab-owner', 'regtest-check-v1\n')
        validate_scope(run, 'regtest')
        report['run_id'] = run.name
        report['checks']['owned_regtest_directory'] = True
        private_write(run / 'rpc.log', '')
        _rpc_log = run / 'rpc.log'
        nodes = {}
        failed = True
        started = time.monotonic()
        ready = None
        try:
            bitcoin_dir = run / 'bitcoin'
            bitcoin_dir.mkdir(mode=0o700)
            rpc, block_zmq, tx_zmq = ports[:3]
            password = secrets.token_urlsafe(32)
            private_write(
                bitcoin_dir / 'bitcoin.conf',
                '\n'.join(
                    [
                        'regtest=1',
                        'server=1',
                        'daemon=0',
                        'txindex=1',
                        'listen=0',
                        'dnsseed=0',
                        'discover=0',
                        'nosettings=1',
                        'fallbackfee=0.00002000',
                        'rpcuser=trainingground',
                        f'rpcpassword={password}',
                        '[regtest]',
                        'connect=0',
                        f'rpcport={rpc}',
                        'rpcbind=127.0.0.1',
                        'rpcallowip=127.0.0.1',
                        f'zmqpubrawblock=tcp://127.0.0.1:{block_zmq}',
                        f'zmqpubrawtx=tcp://127.0.0.1:{tx_zmq}',
                        '',
                    ]
                ),
            )
            core_args = [
                str(TOOLS / 'bitcoind'),
                f'-datadir={bitcoin_dir}',
                f'-conf={bitcoin_dir / "bitcoin.conf"}',
                '-regtest=1',
                '-nosettings=1',
            ]
            log = (run / 'bitcoin.log').open('w')
            logs.append(log)
            core = subprocess.Popen(core_args, stdout=log, stderr=subprocess.STDOUT)
            processes.append(('bitcoin', core))
            record_owned(run / 'owned-processes.json', processes)
            cli = [
                str(TOOLS / 'bitcoin-cli'),
                f'-datadir={bitcoin_dir}',
                f'-conf={bitcoin_dir / "bitcoin.conf"}',
                '-regtest=1',
                '-rpcclienttimeout=3',
            ]
            chain = wait_for(lambda: run_json(cli + ['getblockchaininfo']), core, 'Bitcoin Core')
            require_regtest(chain)
            # A single disposable block moves the backend out of genesis/IBD.
            # raw(51) pays an anyone-can-spend script; no real wallet is used.
            run_json(cli + ['generatetodescriptor', '1', 'raw(51)'])
            report['checks']['bitcoin_regtest'] = True
            report['versions']['bitcoin'] = run_json(cli + ['getnetworkinfo'])['subversion']
            report['checks']['bitcoin_has_no_peers'] = run_json(cli + ['getconnectioncount']) == 0
            for index, alias in enumerate(aliases):
                node_dir = run / alias
                node_dir.mkdir(mode=0o700)
                grpc_port, peer_port = ports[3 + index * stride : 5 + index * stride]
                rest_port = ports[5 + index * stride] if enable_rest else None
                private_write(
                    node_dir / 'lnd.conf',
                    '\n'.join(
                        [
                            '[Application Options]',
                            f'alias=training-ground-{alias}',
                            'noseedbackup=true',
                            'nobootstrap=true',
                            f'restlisten=127.0.0.1:{rest_port}' if enable_rest else 'norest=true',
                            # Local teaching topology: gossip should arrive within our
                            # bounded waits, rather than the default 90-second batch.
                            'trickledelay=1000',
                            # Interactive connection lessons delay persistent retries.
                            # Explicit lab reconnects still work. No production config
                            # or system-wide networking is changed.
                            *(
                                [
                                    f'minbackoff={LESSON_BACKOFF_SECONDS // 3600}h',
                                    f'maxbackoff={LESSON_BACKOFF_SECONDS // 3600}h',
                                ]
                                if scenario_id in LESSON_BACKOFF_SCENARIOS
                                else []
                            ),
                            f'rpclisten=127.0.0.1:{grpc_port}',
                            f'listen=127.0.0.1:{peer_port}',
                            'tlsdisableautofill=true',
                            'tlsextraip=127.0.0.1',
                            '[Bitcoin]',
                            'bitcoin.active=true',
                            'bitcoin.regtest=true',
                            'bitcoin.node=bitcoind',
                            '[Bitcoind]',
                            f'bitcoind.rpchost=127.0.0.1:{rpc}',
                            'bitcoind.rpcuser=trainingground',
                            f'bitcoind.rpcpass={password}',
                            f'bitcoind.zmqpubrawblock=tcp://127.0.0.1:{block_zmq}',
                            f'bitcoind.zmqpubrawtx=tcp://127.0.0.1:{tx_zmq}',
                            '',
                        ]
                    ),
                )
                log = (run / f'{alias}.log').open('w')
                logs.append(log)
                node = subprocess.Popen(
                    [
                        str(TOOLS / 'lnd'),
                        f'--lnddir={node_dir}',
                        f'--configfile={node_dir / "lnd.conf"}',
                        '--bitcoin.regtest',
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
                processes.append((alias, node))
                record_owned(run / 'owned-processes.json', processes)
                lncli = [
                    str(TOOLS / 'lncli'),
                    f'--lnddir={node_dir}',
                    '--network=regtest',
                    f'--rpcserver=127.0.0.1:{grpc_port}',
                    f'--tlscertpath={node_dir / "tls.cert"}',
                    f'--macaroonpath={node_dir / "data/chain/bitcoin/regtest/admin.macaroon"}',
                ]
                info = wait_for(
                    lambda lncli=lncli: run_json(lncli + ['getinfo']), node, f'LND {alias}'
                )
                if info['chains'] != [{'chain': 'bitcoin', 'network': 'regtest'}]:
                    raise ValueError('LND did not report the expected regtest identity')
                report['checks'][f'{alias}_regtest'] = True
                report['checks'][f'{alias}_authenticated_rpc'] = True
                denied = subprocess.run(
                    lncli + ['--no-macaroons', 'getinfo'], capture_output=True, text=True, timeout=5
                )
                report['checks'][f'{alias}_unauthenticated_rpc_rejected'] = (
                    denied.returncode != 0 and 'macaroon' in denied.stderr.lower()
                )
                # A negative credential check must not hide an unavailable node.
                run_json(lncli + ['getinfo'])
                report['checks'][f'{alias}_tls_and_macaroon_generated'] = (
                    node_dir / 'tls.cert'
                ).is_file() and (node_dir / 'data/chain/bitcoin/regtest/admin.macaroon').is_file()
                report['checks'][f'{alias}_no_peers_or_channels'] = (
                    info['num_peers'] == 0 and info['num_active_channels'] == 0
                )
                report['versions'][alias] = info['version']
                nodes[alias] = Node(lncli, node, peer_port, info['identity_pubkey'], rest_port)
            ready = time.monotonic()
            if exercise:
                result = exercise(LabSession(cli, core, nodes))
                report['scenario' if scenario_id else 'baseline'] = result
                if not isinstance(result, dict) or result.get('outcome') != 'passed':
                    raise RuntimeError('Lab exercise did not verify its complete outcome')
            report['checks']['local_listeners'] = verify_listeners(
                [proc.pid for _, proc in processes], ports
            )
            if not all(report['checks'].values()):
                raise RuntimeError('A compatibility assertion failed')
            failed = False
        finally:
            _rpc_log = None
            teardown = time.monotonic()
            errors = []
            interrupted = None
            for name, process in reversed(processes):
                # Keep stopping every owned process even if a second Ctrl-C/SIGTERM
                # arrives mid-cleanup; re-raise the interrupt once all are handled.
                try:
                    report['shutdown'][name] = stop_owned(process)
                except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
                    errors.append(str(exc))
                except BaseException as exc:
                    interrupted = interrupted or exc
                    try:
                        report['shutdown'][name] = stop_owned(process)
                    except BaseException as again:
                        errors.append(f'{name} cleanup interrupted: {type(again).__name__}')
            for log in logs:
                log.close()
            report['checks']['owned_processes_stopped'] = all(
                p.poll() is not None for _, p in processes
            )
            report['checks']['clean_exit_codes'] = (
                all(code == 0 for code in report['shutdown'].values())
                and len(report['shutdown']) == len(aliases) + 1
            )
            report['checks']['listeners_released'] = listeners_released(ports)
            # Keep failed-run logs private for diagnosis; successful test state
            # is removed only after every owned process has stopped.
            if not failed and not errors and all(report['checks'].values()):
                validate_scope(run, 'regtest')
                shutil.rmtree(run)
                report['checks']['run_data_removed'] = not run.exists()
            else:
                print(f'Private diagnostic directory retained: {run.name}', file=sys.stderr)
            if not failed and not errors and all(report['checks'].values()):
                report['outcome'] = 'passed'
            report_name = report_name or (
                f'last-{scenario_id}-run.json'
                if scenario_id
                else 'last-baseline-run.json'
                if exercise
                else 'last-check.json'
            )
            finished = time.monotonic()
            report['timings_seconds'] = {
                'startup': round((ready if ready is not None else teardown) - started, 3),
                'exercise_and_listener_check': round(teardown - ready, 3)
                if ready is not None
                else None,
                'teardown': round(finished - teardown, 3),
                'total': round(finished - started, 3),
            }
            write_json_atomic(LAB / report_name, report)
            if interrupted is not None:
                raise interrupted
            if errors:
                raise RuntimeError('; '.join(errors))
    if report['outcome'] != 'passed':
        raise RuntimeError('Shutdown or cleanup verification failed')
    return report


def verify_listeners(pids, expected_ports):
    owned_inodes = set()
    for pid in pids:
        for fd in (Path('/proc') / str(pid) / 'fd').iterdir():
            try:
                target = os.readlink(fd)
            except FileNotFoundError:
                continue
            if target.startswith('socket:['):
                owned_inodes.add(target[8:-1])
    listeners = set()
    for table in ['/proc/net/tcp', '/proc/net/tcp6']:
        for line in Path(table).read_text().splitlines()[1:]:
            parts = line.split()
            if parts[3] == '0A' and parts[9] in owned_inodes:
                address, port = parts[1].split(':')
                listeners.add((address, int(port, 16)))
    return listeners == {('0100007F', port) for port in expected_ports}


def listeners_released(ports):
    for port in ports:
        with socket.socket() as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(('127.0.0.1', port)) == 0:
                return False
    return True

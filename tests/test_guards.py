"""Safety properties for the disposable compatibility check."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import lab_runtime as stack


class ScopeGuards(unittest.TestCase):
    def test_rejects_wrong_network_and_unowned_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            lab = Path(temporary) / 'lab'
            lab.mkdir()
            run = lab / 'check-owned'
            run.mkdir()
            with patch.object(stack, 'LAB', lab):
                with self.assertRaises(ValueError):
                    stack.validate_scope(run, 'mainnet')
                with self.assertRaises(ValueError):
                    stack.validate_scope(run, 'regtest')
                (run / '.failure-lab-owner').write_text('regtest-check-v1\n')
                stack.validate_scope(run, 'regtest')
                with self.assertRaises(ValueError):
                    stack.validate_scope(Path(temporary), 'regtest')

    def test_symlink_cannot_redirect_cleanup_to_other_data(self):
        with tempfile.TemporaryDirectory() as temporary:
            lab = Path(temporary) / 'lab'
            lab.mkdir()
            other = Path(temporary) / 'other-node'
            other.mkdir()
            (other / '.failure-lab-owner').write_text('regtest-check-v1\n')
            link = lab / 'check-link'
            link.symlink_to(other, target_is_directory=True)
            with patch.object(stack, 'LAB', lab), self.assertRaises(ValueError):
                stack.validate_scope(link, 'regtest')
            self.assertTrue(other.is_dir())

    def test_rejects_backend_with_wrong_or_missing_identity(self):
        for identity in ['main', 'test', 'signet', None]:
            with self.subTest(identity=identity), self.assertRaises(ValueError):
                stack.require_regtest({'chain': identity})
        stack.require_regtest({'chain': 'regtest'})


class ProcessLifecycle(unittest.TestCase):
    def test_stop_only_affects_the_owned_child(self):
        command = [sys.executable, '-c', 'import time; time.sleep(60)']
        owned = subprocess.Popen(command)
        unrelated = subprocess.Popen(command)
        try:
            stack.stop_owned(owned)
            self.assertIsNotNone(owned.poll())
            self.assertIsNone(unrelated.poll())
        finally:
            for process in [owned, unrelated]:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=5)

    def test_startup_exit_is_reported_without_waiting_for_deadline(self):
        process = subprocess.Popen([sys.executable, '-c', 'raise SystemExit(1)'])
        process.wait(timeout=5)
        with self.assertRaisesRegex(RuntimeError, 'exited before readiness'):
            stack.wait_for(lambda: {}, process, 'failed node', timeout=30)

    def test_readiness_deadline_is_bounded(self):
        class Running:
            def poll(self):
                return None

        def unavailable():
            raise RuntimeError('not ready')

        with (
            patch.object(stack.time, 'monotonic', side_effect=[0, 0, 2]),
            patch.object(stack.time, 'sleep'),
            self.assertRaises(TimeoutError),
        ):
            stack.wait_for(unavailable, Running(), 'unready node', timeout=1)

    def test_failed_startup_cannot_produce_a_successful_report(self):
        self.check_failed_run()

    def test_cleanup_continues_after_one_process_stop_raises(self):
        self.check_failed_run(fail_stop=True)

    def test_interrupt_during_startup_still_stops_every_owned_child(self):
        self.check_failed_run(interrupt=True)

    def test_wrong_backend_is_rejected_before_mining_or_starting_lnd(self):
        from types import SimpleNamespace

        child = SimpleNamespace(pid=1, returncode=None)
        child.poll = lambda: child.returncode

        def stop(process):
            process.returncode = 0
            return 0

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with (
                patch.object(stack, 'ROOT', root),
                patch.object(stack, 'LAB', root / '.lab'),
                patch.object(stack, 'check_binary_integrity'),
                patch.object(stack, 'free_ports', return_value=list(range(20000, 20007))),
                patch.object(stack.subprocess, 'Popen', return_value=child) as start,
                patch.object(stack, 'wait_for', return_value={'chain': 'main'}),
                patch.object(stack, 'run_json') as rpc,
                patch.object(stack, 'stop_owned', side_effect=stop),
                patch.object(stack, 'listeners_released', return_value=True),
            ):
                with self.assertRaisesRegex(ValueError, 'not regtest'):
                    stack.compatibility_check()
                start.assert_called_once()
                rpc.assert_not_called()
            self.assertEqual(
                json.loads((root / '.lab/last-check.json').read_text())['outcome'], 'failed'
            )

    def test_real_command_deadline_reaps_the_timed_out_child(self):
        with tempfile.TemporaryDirectory() as temporary:
            pidfile = Path(temporary) / 'child.pid'
            command = [
                sys.executable,
                '-c',
                'import os, pathlib, sys, time; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)',
                str(pidfile),
            ]
            with self.assertRaisesRegex(RuntimeError, 'deadline exceeded'):
                stack.run_command(command, timeout=1)
            pid = int(pidfile.read_text())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_second_interrupt_during_cleanup_still_stops_every_owned_child(self):
        self.check_failed_run(interrupt_cleanup=True)

    def test_lab_busy_is_reported_as_not_started(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with (
                patch.object(stack, 'ROOT', root),
                patch.object(stack, 'LAB', root / '.lab'),
                patch.object(
                    stack, 'check_binary_integrity', side_effect=RuntimeError('pin mismatch')
                ),
                patch.object(stack.subprocess, 'Popen') as start,
            ):
                with self.assertRaises(stack.LabNotStarted):
                    stack.compatibility_check()
                start.assert_not_called()
            self.assertFalse((root / '.lab/last-check.json').exists())

    def test_failed_rpc_details_go_only_to_the_private_run_log(self):
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / 'rpc.log'
            log.write_text('')
            failure = SimpleNamespace(returncode=2, stdout='', stderr='secret detail')
            with (
                patch.object(stack, '_rpc_log', log),
                patch.object(stack, 'run_command', return_value=failure),
                self.assertRaises(RuntimeError) as raised,
            ):
                stack.run_json(['lncli', '--network=regtest', 'payinvoice', 'lnbcrt1'])
            self.assertNotIn('secret', str(raised.exception))
            entry = json.loads(log.read_text())
            self.assertEqual((entry['method'], entry['returncode']), ('payinvoice', 2))
            self.assertEqual(entry['stderr'], 'secret detail')

    def check_failed_run(self, fail_stop=False, interrupt=False, interrupt_cleanup=False):
        from types import SimpleNamespace

        class Process:
            pid = 1

            def __init__(self):
                self.returncode = None

            def poll(self):
                return self.returncode

        children = [Process() for _ in range(3)]
        stopped = []

        def stop(process):
            stopped.append(process)
            if fail_stop and process is children[-1]:
                raise OSError('simulated stop failure')
            if interrupt_cleanup and process is children[-1] and stopped.count(process) == 1:
                raise KeyboardInterrupt()
            process.returncode = 0
            return 0

        def rpc(command):
            if command[-1] == 'getconnectioncount':
                return 0
            return {'subversion': '/test/'}

        node_info = {
            'chains': [{'chain': 'bitcoin', 'network': 'regtest'}],
            'num_peers': 0,
            'num_active_channels': 0,
            'version': 'test',
            'identity_pubkey': 'test-key',
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with (
                patch.object(stack, 'ROOT', root),
                patch.object(stack, 'LAB', root / '.lab'),
                patch.object(stack, 'check_binary_integrity'),
                patch.object(stack, 'free_ports', return_value=list(range(20000, 20007))),
                patch.object(stack.subprocess, 'Popen', side_effect=children),
                patch.object(
                    stack.subprocess,
                    'run',
                    return_value=SimpleNamespace(returncode=1, stderr='missing macaroon'),
                ),
                patch.object(
                    stack,
                    'wait_for',
                    side_effect=[
                        {'chain': 'regtest'},
                        node_info,
                        KeyboardInterrupt()
                        if interrupt
                        else RuntimeError('simulated startup failure'),
                    ],
                ),
                patch.object(stack, 'run_json', side_effect=rpc),
                patch.object(stack, 'stop_owned', side_effect=stop),
                patch.object(stack, 'listeners_released', return_value=True),
                self.assertRaises(
                    KeyboardInterrupt if interrupt or interrupt_cleanup else RuntimeError
                ),
            ):
                stack.compatibility_check()
            expected = list(reversed(children))
            if interrupt_cleanup:
                # The interrupted stop is retried, then the remaining children are stopped.
                expected = [children[-1], *expected]
            self.assertEqual(stopped, expected)
            if not fail_stop:
                self.assertTrue(all(child.returncode == 0 for child in children))
            report = json.loads((root / '.lab/last-check.json').read_text())
            self.assertEqual(report['outcome'], 'failed')
            self.assertIsNone(report['timings_seconds']['exercise_and_listener_check'])
            self.assertEqual(len(list((root / '.lab').glob('check-*'))), 1)


class IntegrityAndListeners(unittest.TestCase):
    def test_changed_binary_is_rejected_after_a_valid_complete_installation(self):
        import hashlib

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            tools = root / '.local/tools'
            tools.mkdir(parents=True)
            expected = hashlib.sha256(b'verified tool').hexdigest()
            manifest, artifacts = {}, {}
            for component, executable in [('bitcoin', 'bitcoind'), ('lnd', 'lnd')]:
                (tools / executable).write_bytes(b'verified tool')
                manifest[component] = {
                    'version': 'test',
                    'sha256': 'archive',
                    'members': {executable: 'archive/path'},
                }
                artifacts[component] = {
                    'version': 'test',
                    'archive_sha256': 'archive',
                    'binaries': {executable: expected},
                }
            (root / 'versions.json').write_text(json.dumps(manifest))
            (root / '.local/installed.json').write_text(json.dumps({'artifacts': artifacts}))
            with patch.object(stack, 'ROOT', root), patch.object(stack, 'TOOLS', tools):
                stack.check_binary_integrity()
                (tools / 'lnd').write_bytes(b'changed after installation')
                with self.assertRaisesRegex(RuntimeError, 'executable changed'):
                    stack.check_binary_integrity()

    def test_missing_binary_record_is_rejected_before_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / '.local').mkdir()
            manifest = {
                'bitcoin': {
                    'version': 'test',
                    'sha256': 'hash',
                    'members': {'bitcoind': 'archive/path'},
                }
            }
            installed = {
                'artifacts': {
                    'bitcoin': {'version': 'test', 'archive_sha256': 'hash', 'binaries': {}}
                }
            }
            (root / 'versions.json').write_text(json.dumps(manifest))
            (root / '.local/installed.json').write_text(json.dumps(installed))
            with (
                patch.object(stack, 'ROOT', root),
                self.assertRaisesRegex(RuntimeError, 'missing required'),
            ):
                stack.check_binary_integrity()

    def test_every_expected_listener_must_exist_and_be_loopback(self):
        # Linux /proc table fixture: only inode 42 belongs to this child.
        def table(path):
            if str(path).endswith('tcp6'):
                return 'header\n'
            return 'header\n0: 0100007F:4E20 00000000:0000 0A 0 0 0 0 0 42\n'

        with (
            patch.object(Path, 'iterdir', return_value=[Path('/proc/1/fd/3')]),
            patch.object(os, 'readlink', return_value='socket:[42]'),
            patch.object(Path, 'read_text', table),
        ):
            self.assertTrue(stack.verify_listeners([1], [20000]))
            self.assertFalse(stack.verify_listeners([1], [20000, 20001]))
            self.assertFalse(stack.verify_listeners([1], [20001]))


if __name__ == '__main__':
    unittest.main()


class CommonHelperTests(unittest.TestCase):
    def test_private_write_creates_0600_and_refuses_existing_or_symlinked_paths(self):
        from common import private_write

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'secret.conf'
            private_write(path, 'rpcpassword=x\n')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                private_write(path, 'again')
            link = Path(temporary) / 'link.conf'
            link.symlink_to(Path(temporary) / 'elsewhere')
            with self.assertRaises(OSError):
                private_write(link, 'x')
            self.assertFalse((Path(temporary) / 'elsewhere').exists())

    def test_failed_evidence_never_replaces_passed_evidence(self):
        from common import write_evidence

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'last-baseline.json'
            write_evidence(path, {'outcome': 'passed', 'n': 1})
            written = write_evidence(path, {'outcome': 'failed', 'n': 2})
            self.assertEqual(written.name, 'last-baseline.failed.json')
            self.assertEqual(json.loads(path.read_text())['n'], 1)
            self.assertEqual(json.loads(written.read_text())['n'], 2)
            self.assertEqual(
                sorted(p.name for p in Path(temporary).iterdir()),
                ['last-baseline.failed.json', 'last-baseline.json'],
            )

    def test_require_raises_even_when_python_skips_asserts(self):
        result = subprocess.run(
            [sys.executable, '-O', '-c', 'from common import require; require(False, "no")'],
            capture_output=True,
            text=True,
            cwd=Path(__file__).resolve().parents[1] / 'scripts',
            timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('RequirementFailed: no', result.stderr)

    def test_sigterm_still_runs_cleanup_through_cli_main(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'cleaned'
            ready = Path(temporary) / 'ready'
            program = (
                'import pathlib, sys, time\n'
                'from common import cli_main\n'
                'def work():\n'
                '    try:\n'
                '        pathlib.Path(sys.argv[2]).write_text("1")\n'
                '        time.sleep(30)\n'
                '    finally:\n'
                '        pathlib.Path(sys.argv[1]).write_text("1")\n'
                'cli_main(work, "Probe")\n'
            )
            child = subprocess.Popen(
                [sys.executable, '-c', program, str(marker), str(ready)],
                cwd=Path(__file__).resolve().parents[1] / 'scripts',
                stderr=subprocess.PIPE,
                text=True,
            )
            deadline = time.monotonic() + 10
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            child.send_signal(signal.SIGTERM)
            _, stderr = child.communicate(timeout=10)
            self.assertEqual(child.returncode, 1)
            self.assertTrue(marker.exists())
            self.assertIn('Probe interrupted', stderr)

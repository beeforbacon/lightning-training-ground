#!/usr/bin/env python3
"""Verify read-only capture, partial permissions, TLS trust, and fresh rebuilds."""

import argparse
import json
import re
import socket
import ssl
from datetime import UTC, datetime
from pathlib import Path

from check_baseline import build_and_pay
from common import cli_main, write_evidence
from lab_runtime import LAB, run_command, run_json, run_lab
from observer_evidence import capture_sender, readonly_command
from topology import NODES


def option(command, name):
    values = [arg.split('=', 1)[1] for arg in command if arg.startswith(f'--{name}=')]
    if len(values) != 1:
        raise ValueError(f'Expected exactly one --{name} option')
    return values[0]


def check_tls(session):
    bob = session.nodes['bob'].command
    host, port = option(bob, 'rpcserver').split(':')
    if host != '127.0.0.1':
        raise ValueError('TLS experiment requires the owned loopback endpoint')

    def handshake(cert):
        context = ssl.create_default_context(cafile=cert)
        with (
            socket.create_connection((host, int(port)), timeout=3) as connection,
            context.wrap_socket(connection, server_hostname=host),
        ):
            pass

    handshake(option(bob, 'tlscertpath'))
    try:
        handshake(option(session.nodes['alice'].command, 'tlscertpath'))
    except ssl.SSLCertVerificationError:
        return True
    raise ValueError('Unrelated node certificate unexpectedly trusted the endpoint')


def exercise(session):
    baseline = build_and_pay(session)
    healthy = capture_sender(session)
    if any(
        healthy['evidence'][key]['state'] != 'present'
        for key in ['node', 'peers', 'channels', 'payment', 'invoice']
    ):
        raise ValueError('Read-only credential failed required sender reads')
    readonly = readonly_command(session.nodes['alice'])
    denied = run_command(readonly + ['newaddress', 'p2wkh'])
    if denied.returncode == 0 or not re.search(
        r'PermissionDenied|permission denied', denied.stderr, re.IGNORECASE
    ):
        raise ValueError('Read-only mutation rejection was not established')
    # Prove the denied mutation did not mask an unavailable or unhealthy RPC.
    run_json(readonly + ['getinfo'])
    admin = session.nodes['alice'].command
    restricted_path = Path(option(admin, 'macaroonpath')).with_name('inspector-info-only.macaroon')
    baked = run_command(
        admin + ['bakemacaroon', f'--save_to={restricted_path}', 'uri:/lnrpc.Lightning/GetInfo']
    )
    if baked.returncode or not restricted_path.is_file():
        raise ValueError('Could not create the disposable info-only credential')
    restricted_path.chmod(0o600)
    partial = capture_sender(session, restricted=True)
    if partial['evidence']['node']['state'] != 'present' or any(
        partial['evidence'][key]['state'] != 'permission_denied'
        for key in ['peers', 'channels', 'payment']
    ):
        raise ValueError('Partial permission evidence was not preserved')
    return {
        'outcome': 'passed',
        'baseline': baseline,
        'healthy_input': healthy,
        'restricted_input': partial,
        'checks': {
            'readonly_reads_succeeded': True,
            'readonly_mutation_denied': True,
            'rpc_healthy_after_denial': True,
            'restricted_reads_explicitly_denied': True,
            'correct_tls_trust_succeeded': True,
            'wrong_tls_trust_rejected': check_tls(session),
        },
    }


def verify():
    report = {
        'schema_version': 1,
        'checked_at_utc': datetime.now(UTC).isoformat(),
        'scope': 'two fresh local regtest read-only/TLS checks; no production credentials',
        'outcome': 'failed',
        'runs': [],
    }
    try:
        for _ in range(2):
            report['runs'].append(
                run_lab(aliases=NODES, exercise=exercise, report_name='last-reliability-run.json')
            )
        first, second = report['runs']
        if (
            first['run_id'] == second['run_id']
            or first['baseline']['baseline']['node_identity_commitment']
            == second['baseline']['baseline']['node_identity_commitment']
        ):
            raise ValueError('Reliability checks did not rebuild fresh identities')
        report['outcome'] = 'passed'
        return report
    finally:
        if LAB.is_dir() and not LAB.is_symlink():
            write_evidence(LAB / 'last-reliability.json', report)


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(verify(), indent=2))


if __name__ == '__main__':
    cli_main(main, 'Reliability verification')

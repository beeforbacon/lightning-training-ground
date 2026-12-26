"""Drive the live server over real loopback HTTP, the way the browser does (capture scripts)."""

import json
import secrets
import threading
import time
from contextlib import contextmanager
from urllib.request import Request, urlopen

from serve_dashboard import make_server


@contextmanager
def serving():
    """A live server on a free loopback port; both activities are closed on exit."""
    server = make_server(0)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.controller.close()
        server.foundations.close()
        server.server_close()
        thread.join()


class LiveApi:
    """State, action envelopes and polling for one activity (prefix '/api' or '/api/foundations')."""

    def __init__(self, server, prefix):
        self.server, self.prefix = server, prefix

    def get(self):
        with urlopen(f'{self.server.origin}{self.prefix}/state', timeout=5) as response:
            return json.load(response)

    def envelope(self, action, state=None, **fields):
        state = state or self.get()
        return {
            'action': action,
            **fields,
            'operation_id': state['operation_id'],
            'revision': state['revision'],
            'request_id': secrets.token_hex(16),
        }

    def post(self, body):
        request = Request(
            f'{self.server.origin}{self.prefix}/action',
            data=json.dumps(body).encode(),
            headers={
                'Content-Type': 'application/json',
                'Origin': self.server.origin,
                'X-Lightning-Training-Ground-Token': self.server.token,
            },
            method='POST',
        )
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    def wait(self, phase, *, stop_phases, poll, timeout_message, deadline=100):
        """Poll until ``phase`` is reached and idle; a stop phase or the deadline raises."""
        end = time.monotonic() + deadline
        while time.monotonic() < end:
            state = self.get()
            if state['phase'] in stop_phases:
                raise RuntimeError('Live run stopped: ' + state['message'])
            if state['phase'] == phase and not state['busy']:
                return state
            time.sleep(poll)
        raise TimeoutError(timeout_message)

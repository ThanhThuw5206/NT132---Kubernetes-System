"""UC05 functional tests with real loopback HTTP; no Kubernetes or cloud access."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('access_log', ROOT / 'apps/bookinfo/access_log.py')
access = importlib.util.module_from_spec(spec)
spec.loader.exec_module(access)


@contextlib.contextmanager
def running(handler, **settings):
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    for key, value in settings.items():
        setattr(server, key, value)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield 'http://127.0.0.1:' + str(server.server_port)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def event(when, status=200, pod='productpage-a', run=''):
    return {'event_id': str(uuid.uuid4()), 'occurred_at': when,
            'pod': pod, 'status': status, 'run_id': run}


class Application(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'Reviewer1 Reviewer2')

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        self.send_response(200)
        self.send_header('Set-Cookie', 'session=demo; HttpOnly')
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):
        self.send_response(200)
        self.send_header('Content-Length', '18')
        self.end_headers()


class AccessLogTests(unittest.TestCase):
    def test_vietnam_midnight_boundaries_deduplication_and_storage_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'events.sqlite'
            store = access.EventStore(path)
            records = [event('2026-12-20T16:59:59+00:00'),
                       event('2026-12-20T17:00:00+00:00', run='demo'),
                       event('2026-12-21T16:59:59+00:00', 404, 'productpage-b', 'demo'),
                       event('2026-12-21T17:00:00+00:00', 500)]
            store.append(records)
            store.append(records)  # Retried delivery must not double-count.
            result = access.EventStore(path).report('2026-12-21', 'demo')
            self.assertEqual(result['total_requests'], 2)
            self.assertEqual(result['successful_requests'], 1)
            self.assertEqual(result['client_errors'], 1)
            self.assertEqual(result['server_errors'], 0)
            self.assertEqual(result['per_pod'], {'productpage-a': 1, 'productpage-b': 1})
            self.assertEqual(store.report('2026-12-23')['total_requests'], 0)
            with self.assertRaises(ValueError):
                store.append([event('2026-12-21T12:00:00')])
            self.assertEqual(store.report('2026-12-21')['total_requests'], 2)

    def test_proxy_preserves_application_requests_and_excludes_health_and_static(self):
        with tempfile.TemporaryDirectory() as tmp:
            spool = access.EventStore(pathlib.Path(tmp) / 'spool.sqlite')
            saved = access.EventStore(pathlib.Path(tmp) / 'saved.sqlite')
            with running(Application) as upstream, running(access.Receiver, store=saved) as receiver:
                port = int(upstream.rsplit(':', 1)[1])
                with running(access.AccessProxy, store=spool, upstream=('127.0.0.1', port), pod_name='productpage-a') as proxy:
                    for path in ('/productpage?display=short', '/productpage', '/health', '/static/site.css'):
                        request = urllib.request.Request(proxy + path, headers={'X-NT132-Test-Run': 'http-demo'})
                        with urllib.request.urlopen(request, timeout=5) as response:
                            self.assertEqual(response.status, 200)
                    request = urllib.request.Request(proxy + '/login', data=b'username=student')
                    with urllib.request.urlopen(request, timeout=5) as response:
                        self.assertEqual(response.read(), b'username=student')
                        self.assertIn('session=demo', response.headers['Set-Cookie'])
                    with urllib.request.urlopen(urllib.request.Request(proxy + '/productpage', method='HEAD'), timeout=5) as response:
                        self.assertEqual(response.headers['Content-Length'], '18')
                        self.assertEqual(response.read(), b'')
                self.assertEqual(len(spool.pending()), 2)
                self.assertTrue(access.flush_events(spool, receiver))
                self.assertFalse(access.flush_events(spool, receiver))
                today = dt.datetime.now(access.VIETNAM).date().isoformat()
                report = access.daily_report(receiver, today, 'http-demo')
                self.assertEqual(report['total_requests'], 2)
                self.assertEqual(report['successful_requests'], 2)
                self.assertEqual(report['scope'], 'GET /productpage')
                self.assertNotIn('display', json.dumps(saved.pending()))

    def test_failed_or_ambiguous_delivery_keeps_queue_and_retry_deduplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            spool = access.EventStore(pathlib.Path(tmp) / 'spool.sqlite')
            saved = access.EventStore(pathlib.Path(tmp) / 'saved.sqlite')
            spool.append([event('2026-12-21T08:00:00+07:00')])
            with mock.patch.object(access, 'request_json', side_effect=urllib.error.URLError('offline')):
                with self.assertRaises(OSError):
                    access.flush_events(spool, 'http://unused')
            self.assertEqual(len(spool.pending()), 1)
            saved.append(spool.pending())  # Receiver committed but its acknowledgement was lost.
            with running(access.Receiver, store=saved) as receiver:
                access.flush_events(spool, receiver)
                self.assertEqual(spool.pending(), [])
                self.assertEqual(access.daily_report(receiver, '2026-12-21')['total_requests'], 1)

    def test_unreachable_application_is_counted_as_server_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = access.EventStore(pathlib.Path(tmp) / 'spool.sqlite')
            with running(access.AccessProxy, store=store, upstream=('127.0.0.1', 1), pod_name='productpage-a') as proxy:
                with self.assertRaises(urllib.error.HTTPError) as failed:
                    urllib.request.urlopen(proxy + '/productpage', timeout=5)
                self.assertEqual(failed.exception.code, 502)
                failed.exception.close()
            day = dt.datetime.now(access.VIETNAM).date().isoformat()
            self.assertEqual(store.report(day)['server_errors'], 1)

    def test_report_failure_does_not_print_completion_and_defaults_to_yesterday(self):
        for failure in (urllib.error.URLError('unavailable'), ValueError('wrong report')):
            with self.subTest(failure=str(failure)), mock.patch.object(access, 'daily_report', side_effect=failure), \
                    contextlib.redirect_stdout(output := io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(access.main(['report']), 1)
                self.assertNotIn('Hoàn tất', output.getvalue())
        expected = (dt.datetime.now(access.VIETNAM).date() - dt.timedelta(days=1)).isoformat()
        self.assertEqual(access.report_date(), expected)
        with mock.patch.object(access, 'request_json', return_value={'date': expected}):
            with self.assertRaises(ValueError):
                access.daily_report('http://unused')


if __name__ == '__main__':
    unittest.main()

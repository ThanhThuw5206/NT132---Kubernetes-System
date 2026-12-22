#!/usr/bin/env python3
"""UC05 lab: logging sidecar, PVC-backed receiver and daily report; stdlib only."""
import argparse
import contextlib
import datetime as dt
import http.client
import json
import os
import pathlib
import re
import signal
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VIETNAM = dt.timezone(dt.timedelta(hours=7))
HOP_HEADERS = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
               'te', 'trailer', 'transfer-encoding', 'upgrade', 'content-length'}


def report_date(value=None):
    return dt.date.fromisoformat(value).isoformat() if value else (
        dt.datetime.now(VIETNAM).date() - dt.timedelta(days=1)).isoformat()


def validate_event(event):
    if not isinstance(event, dict):
        raise ValueError('Expected an access event')
    if not isinstance(event.get('event_id'), str) or not isinstance(event.get('occurred_at'), str):
        raise ValueError('Expected event ID and timestamp strings')
    event_id = str(uuid.UUID(event['event_id']))
    occurred = dt.datetime.fromisoformat(event['occurred_at'])
    if occurred.tzinfo is None or type(event['status']) is not int or not 200 <= event['status'] <= 599:
        raise ValueError('Expected a timezone-aware timestamp and HTTP status')
    pod = event['pod']
    run = event.get('run_id', '')
    if not isinstance(pod, str) or not re.fullmatch(r'[a-z0-9.-]{1,253}', pod):
        raise ValueError('Invalid Pod name')
    if not isinstance(run, str) or (run and not re.fullmatch(r'[a-z0-9-]{1,63}', run)):
        raise ValueError('Invalid verification run label')
    return {'event_id': event_id, 'occurred_at': occurred.isoformat(),
            'date': occurred.astimezone(VIETNAM).date().isoformat(),
            'pod': pod, 'status': event['status'], 'run_id': run}


class EventStore:
    """SQLite deduplicates retransmissions by event ID; each operation commits to disk."""
    def __init__(self, filename):
        self.filename = str(filename)
        pathlib.Path(filename).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS access_events ('
                       'event_id TEXT PRIMARY KEY, occurred_at TEXT NOT NULL, '
                       'date TEXT NOT NULL, pod TEXT NOT NULL, status INTEGER NOT NULL, run_id TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS access_date ON access_events(date, run_id)')

    @contextlib.contextmanager
    def connect(self):
        db = sqlite3.connect(self.filename, timeout=15)
        try:
            with db:
                yield db
        finally:
            db.close()

    def append(self, events):
        if not isinstance(events, list) or not 1 <= len(events) <= 100:
            raise ValueError('Expected between 1 and 100 events')
        rows = [validate_event(event) for event in events]
        with self.connect() as db:
            db.executemany('INSERT OR IGNORE INTO access_events VALUES '
                           '(:event_id,:occurred_at,:date,:pod,:status,:run_id)', rows)

    def pending(self):
        with self.connect() as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute('SELECT * FROM access_events ORDER BY rowid LIMIT 100')]

    def acknowledge(self, events):
        with self.connect() as db:
            db.executemany('DELETE FROM access_events WHERE event_id=?', [(e['event_id'],) for e in events])

    def report(self, day, run=''):
        day = report_date(day)
        if run and not re.fullmatch(r'[a-z0-9-]{1,63}', run):
            raise ValueError('Invalid verification run label')
        where, args = 'date=?', [day]
        if run:
            where += ' AND run_id=?'
            args.append(run)
        with self.connect() as db:
            total, ok, client, server = db.execute(
                'SELECT count(*), coalesce(sum(status<400),0), '
                'coalesce(sum(status BETWEEN 400 AND 499),0), coalesce(sum(status>=500),0) '
                'FROM access_events WHERE ' + where, args).fetchone()
            per_pod = dict(db.execute('SELECT pod,count(*) FROM access_events WHERE ' + where + ' GROUP BY pod', args))
        return {'date': day, 'timezone': 'Asia/Ho_Chi_Minh', 'scope': 'GET /productpage',
                'total_requests': total, 'successful_requests': ok, 'client_errors': client,
                'server_errors': server, 'per_pod': per_pod, 'run_id': run}


def request_json(url, events=None):
    data = None if events is None else json.dumps(events).encode('utf-8')
    request = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    # Service-to-Service traffic must not be redirected through laptop/cloud HTTP proxy settings.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=10) as response:
        return json.load(response)


def flush_events(store, receiver):
    """A failed/ambiguous delivery stays queued; retry does not double-count accepted events."""
    events = store.pending()
    if not events:
        return False
    response = request_json(receiver.rstrip('/') + '/events', events)
    if response != {'accepted': len(events)}:
        raise ValueError('Receiver did not acknowledge the complete batch')
    store.acknowledge(events)
    return True


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def log_message(self, *_args):
        pass

    def send_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Receiver(Handler):
    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        try:
            if parsed.path == '/health':
                with self.server.store.connect() as db:
                    db.execute('SELECT event_id FROM access_events LIMIT 1').fetchone()
                self.send_json(200, {'ready': True})
            elif parsed.path == '/report':
                query = urllib.parse.parse_qs(parsed.query)
                self.send_json(200, self.server.store.report(query.get('date', [None])[0], query.get('run', [''])[0]))
            else:
                self.send_json(404, {'error': 'Unknown endpoint'})
        except (ValueError, sqlite3.Error) as exc:
            self.send_json(503, {'error': str(exc)})

    def do_POST(self):
        try:
            if self.path != '/events':
                self.send_json(404, {'error': 'Unknown endpoint'})
                return
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 131072:
                raise ValueError('Invalid event batch length')
            events = json.loads(self.rfile.read(length))
            self.server.store.append(events)
            self.send_json(200, {'accepted': len(events)})
        except (ValueError, KeyError, TypeError, sqlite3.Error) as exc:
            self.send_json(503, {'error': str(exc)})


class AccessProxy(Handler):
    """Only the productpage Service targets this port; application health probes stay on 9080."""
    def do_GET(self):
        if self.path == '/health':
            self.send_json(200, {'ready': True})
        else:
            self.proxy()

    def do_POST(self):
        self.proxy()

    def do_HEAD(self):
        self.proxy()

    def proxy(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.scheme or parsed.netloc or not self.path.startswith('/'):
            self.send_error(400)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 <= length <= 1048576 or self.headers.get('Transfer-Encoding'):
                self.send_error(413)
                return
        except ValueError:
            self.send_error(400)
            return
        connection = http.client.HTTPConnection(*self.server.upstream, timeout=15)
        try:
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_HEADERS}
            body = self.rfile.read(length) if length else None
            connection.request(self.command, self.path, body=body, headers=headers)
            response = connection.getresponse()
            status = response.status
            response_headers = response.getheaders()
            payload = response.read(8388609)
            if len(payload) > 8388608:
                raise ValueError('Lab response exceeds 8 MiB')
        except (OSError, http.client.HTTPException, ValueError):
            status, response_headers, payload = 502, [('Content-Type', 'text/plain')], b'Application unavailable\n'
        finally:
            connection.close()
        if self.command == 'GET' and parsed.path == '/productpage':
            run = self.headers.get('X-NT132-Test-Run', '')
            if not re.fullmatch(r'[a-z0-9-]{1,63}', run):
                run = ''
            event = {'event_id': str(uuid.uuid4()), 'occurred_at': dt.datetime.now(dt.timezone.utc).isoformat(),
                     'pod': self.server.pod_name, 'status': status, 'run_id': run}
            try:
                self.server.store.append([event])
            except sqlite3.Error as exc:
                print('ACCESS LOG LOST: ' + str(exc), file=sys.stderr, flush=True)
        self.send_response(status)
        for name, value in response_headers:
            if name.lower() not in HOP_HEADERS:
                self.send_header(name, value)
        head_length = next((value for name, value in response_headers if name.lower() == 'content-length'), str(len(payload)))
        self.send_header('Content-Length', head_length if self.command == 'HEAD' else str(len(payload)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(payload)


def daily_report(receiver, day=None, run=''):
    day = report_date(day)
    query = urllib.parse.urlencode({'date': day, 'run': run})
    result = request_json(receiver.rstrip('/') + '/report?' + query)
    if (not isinstance(result, dict) or result.get('date') != day or result.get('timezone') != 'Asia/Ho_Chi_Minh'
            or result.get('scope') != 'GET /productpage' or result.get('run_id') != run):
        raise ValueError('Receiver returned a report for the wrong date or scope')
    fields = ('total_requests', 'successful_requests', 'client_errors', 'server_errors')
    if any(type(result.get(key)) is not int or result[key] < 0 for key in fields):
        raise ValueError('Invalid report counts')
    if result['total_requests'] != sum(result[key] for key in fields[1:]):
        raise ValueError('Report counts do not match')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('proxy', 'receiver', 'report'))
    args = parser.parse_args(argv)
    receiver = os.environ.get('LOG_STORE_URL', 'http://access-log-store.bookinfo.svc.cluster.local:8080')
    try:
        if args.mode == 'report':
            result = daily_report(receiver, os.environ.get('REPORT_DATE'), os.environ.get('REPORT_RUN_ID', ''))
            print(json.dumps(result, ensure_ascii=False), flush=True)
            print('Hoàn tất báo cáo lượt truy cập.', flush=True)
            return 0
        proxy = args.mode == 'proxy'
        store = EventStore(os.environ.get('LOG_DB_PATH', '/spool/pending.sqlite' if proxy else '/data/access.sqlite'))
        server = ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('PORT', '9081' if proxy else '8080'))),
                                     AccessProxy if proxy else Receiver)
        server.store = store
        server.daemon_threads = False
        server.pod_name = os.environ.get('POD_NAME', 'local-productpage')
        server.upstream = ('127.0.0.1', 9080)
        stopping = threading.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_args: stopping.set())

        def deliver():
            while not stopping.is_set():
                try:
                    if flush_events(store, receiver):
                        continue
                except (OSError, ValueError, sqlite3.Error) as exc:
                    print('Access log delivery pending: ' + str(exc), file=sys.stderr, flush=True)
                stopping.wait(1)

        serving = threading.Thread(target=server.serve_forever)
        delivery = threading.Thread(target=deliver) if proxy else None
        serving.start()
        if delivery:
            delivery.start()
        try:
            stopping.wait()
        finally:
            server.shutdown()
            server.server_close()
            serving.join()
            if delivery:
                delivery.join(timeout=12)
                # Native sidecar stops after the application. Drain remaining accepted requests.
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline and flush_events(store, receiver):
                    pass
                if store.pending():
                    print('Undelivered access events remain in the Pod spool.', file=sys.stderr, flush=True)
        return 0
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print('UC05 ERROR: ' + str(exc), file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

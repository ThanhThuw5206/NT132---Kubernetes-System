#!/usr/bin/env python3
"""Run TV3 storage/access-report checks; retain evidence and HTTP events, remove owned demo jobs."""
import argparse
import copy
import datetime as dt
import json
import pathlib
import subprocess
import time
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[1]


def report_row(output):
    for line in output.splitlines():
        try:
            value = json.loads(line)
            dt.date.fromisoformat(value['date'])
            if value['scope'] == 'GET /productpage' and type(value['total_requests']) is int:
                return value
        except (ValueError, KeyError, TypeError):
            pass
    raise ValueError('Report has no valid access report JSON row')


def set_report_env(job, **values):
    container = job['spec']['template']['spec']['containers'][0]
    current = {entry['name']: entry for entry in container.get('env', [])}
    current.update({name: {'name': name, 'value': value} for name, value in values.items()})
    container['env'] = list(current.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    run = 'tv3-' + dt.datetime.now(dt.timezone.utc).strftime('%m%d%H%M%S') + '-' + uuid.uuid4().hex[:8]
    result = {'run': run, 'started_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
              'executor': 'Codex in TV3 session; personal and independent sign-off pending', 'checks': {}}
    owned = []
    baseline = None

    def save(name, data):
        (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def k(*argv, payload=None, timeout=180):
        command = ['kubectl', '--request-timeout=30s', *argv]
        p = subprocess.run(command, input=json.dumps(payload) if payload is not None else None,
                           capture_output=True, text=True, encoding='utf-8', timeout=timeout)
        with (out / 'commands.log').open('a', encoding='utf-8') as log:
            log.write(json.dumps(command, ensure_ascii=False) + '\n' + p.stdout + p.stderr + '\n')
        if p.returncode:
            raise RuntimeError(f'kubectl failed ({p.returncode}): ' + ' '.join(argv[:6]) + ': ' + p.stderr[-600:])
        return p.stdout

    def obj(*argv):
        return json.loads(k(*argv, '-o', 'json'))

    def pg(sql):
        return k('-n', 'shop-db', 'exec', 'postgres-0', '--', 'env',
                 'PGOPTIONS=-c timezone=Asia/Ho_Chi_Minh', 'psql', '-X', '-v', 'ON_ERROR_STOP=1',
                 '-U', 'shop', '-d', 'shop', '-At', '-F', '|', '-c', sql).strip()

    def fingerprint():
        return pg("SELECT count(*) || '|' || md5(coalesce(string_agg(row_to_json(s)::text, ',' ORDER BY id),'')) FROM sales s;")

    def create(resource, namespace='bookinfo'):
        resource = copy.deepcopy(resource)
        metadata = resource['metadata']
        metadata.setdefault('labels', {})['nt132.lab/tv3-run'] = run
        for key in ('uid', 'resourceVersion', 'creationTimestamp', 'managedFields', 'generation', 'ownerReferences'):
            metadata.pop(key, None)
        resource.pop('status', None)
        made = json.loads(k('-n', namespace, 'create', '-f', '-', '-o', 'json', payload=resource))
        owned.append((namespace, made['kind'].lower(), made['metadata']['name'], made['metadata']['uid']))
        return made

    def await_job(name, expect_failure=False):
        deadline = time.monotonic() + 160
        while time.monotonic() < deadline:
            job = obj('-n', 'bookinfo', 'get', 'job', name)
            conditions = {c['type']: c['status'] for c in job.get('status', {}).get('conditions', [])}
            if conditions.get('Complete') == 'True' or conditions.get('Failed') == 'True':
                save(name + '.json', job)
                logs = k('-n', 'bookinfo', 'logs', 'job/' + name, '--all-containers=true')
                (out / (name + '.log')).write_text(logs, encoding='utf-8')
                assert (conditions.get('Failed') == 'True') == expect_failure, 'Unexpected Job outcome: ' + name
                return logs
            time.sleep(3)
        raise TimeoutError('Job did not finish: ' + name)

    try:
        nodes = obj('get', 'nodes')
        assert any(n['metadata']['name'].split('.')[0] == 'cp-01' and
                   any(a.get('type') == 'InternalIP' and a.get('address') == '10.20.0.10'
                       for a in n['status']['addresses']) for n in nodes['items']), 'Wrong cluster'
        k('-n', 'shop-db', 'rollout', 'status', 'statefulset/postgres', '--timeout=180s')
        k('-n', 'shop-db', 'wait', '--for=condition=Ready', 'pod/postgres-0', '--timeout=180s')
        pg('CREATE TABLE IF NOT EXISTS sales(id serial primary key, item text, amount numeric, created_at timestamptz default now());')
        baseline = fingerprint()
        assert int(baseline.split('|', 1)[0]) > 0, 'Seed at least one sales row before the storage test'
        before_pod = obj('-n', 'shop-db', 'get', 'pod', 'postgres-0')
        before_pvc = obj('-n', 'shop-db', 'get', 'pvc', 'data-postgres-0')
        assert before_pvc['status']['phase'] == 'Bound'
        k('-n', 'shop-db', 'delete', 'pod', 'postgres-0', '--wait=true', '--timeout=120s')
        for attempt in range(90):
            candidates = obj('-n', 'shop-db', 'get', 'pods')['items']
            if any(p['metadata']['name'] == 'postgres-0' and p['metadata']['uid'] != before_pod['metadata']['uid'] for p in candidates):
                break
            time.sleep(1)
        else:
            raise TimeoutError('StatefulSet did not create the replacement Pod')
        k('-n', 'shop-db', 'wait', '--for=condition=Ready', 'pod/postgres-0', '--timeout=240s', timeout=260)
        after_pod = obj('-n', 'shop-db', 'get', 'pod', 'postgres-0')
        after_pvc = obj('-n', 'shop-db', 'get', 'pvc', 'data-postgres-0')
        assert before_pod['metadata']['uid'] != after_pod['metadata']['uid'], 'Pod was not replaced'
        assert fingerprint() == baseline, 'Existing data changed during replacement'
        assert before_pvc['metadata']['uid'] == after_pvc['metadata']['uid'] and before_pvc['spec']['volumeName'] == after_pvc['spec']['volumeName'] and after_pvc['status']['phase'] == 'Bound'
        save('storage.json', {'before_pod_uid': before_pod['metadata']['uid'], 'after_pod_uid': after_pod['metadata']['uid'],
                            'pvc_uid': after_pvc['metadata']['uid'], 'volume': after_pvc['spec']['volumeName'],
                            'node': after_pod['spec']['nodeName'], 'data_fingerprint': baseline})
        result['checks']['ST01_data_preserved'] = True
        result['checks']['ST02_same_pvc_and_volume'] = True
        print('ST01/ST02 PASS', flush=True)

        k('-n', 'bookinfo', 'rollout', 'status', 'deployment/access-log-store', '--timeout=180s')
        k('-n', 'bookinfo', 'rollout', 'status', 'deployment/productpage-v1', '--timeout=180s')
        service = obj('-n', 'bookinfo', 'get', 'service', 'productpage')
        assert service['spec']['ports'][0]['targetPort'] == 9081, 'Service bypasses the access sidecar'
        product = obj('-n', 'bookinfo', 'get', 'deployment', 'productpage-v1')
        assert any(c['name'] == 'access-logger' and c.get('restartPolicy') == 'Always'
                   for c in product['spec']['template']['spec'].get('initContainers', [])), 'Missing native logging sidecar'
        code = obj('-n', 'bookinfo', 'get', 'configmap', 'uc05-access-log')
        assert code['data']['access_log.py'] == (ROOT / 'apps/bookinfo/access_log.py').read_text(encoding='utf-8'), 'Receiver runtime differs from local source'
        cron = obj('-n', 'bookinfo', 'get', 'cronjob', 'daily-access-report')
        assert cron['spec']['schedule'] == '0 1 * * *' and cron['spec']['timeZone'] == 'Asia/Ho_Chi_Minh'
        probe = '''import datetime as dt,json,sys,urllib.request
zone=dt.timezone(dt.timedelta(hours=7))
day=dt.datetime.now(zone).date().isoformat()
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
for path in ['/productpage']*5+['/health']*2:
    request=urllib.request.Request('http://productpage:9080'+path,headers={'X-NT132-Test-Run':sys.argv[1]})
    with opener.open(request,timeout=20) as response:
        body=response.read()
        assert response.status==200
        if path=='/productpage': assert b'Reviewer1' in body and b'Reviewer2' in body
assert day==dt.datetime.now(zone).date().isoformat(),'Run crossed Vietnam midnight; retry'
print(json.dumps({'date':day,'requests':5}))'''
        captured = json.loads(k('-n', 'bookinfo', 'exec', 'deployment/access-log-store', '-c', 'receiver',
                                '--', 'python3', '-c', probe, run))
        day = captured['date']
        fetch = "import sys,json;sys.path.insert(0,'/opt/uc05');import access_log;print(json.dumps(access_log.daily_report('http://127.0.0.1:8080',sys.argv[1],sys.argv[2])))"
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            expected = json.loads(k('-n', 'bookinfo', 'exec', 'deployment/access-log-store', '-c', 'receiver',
                                    '--', 'python3', '-c', fetch, day, run))
            if expected['total_requests'] == 5:
                break
            time.sleep(2)
        else:
            raise TimeoutError('Sidecar did not deliver five real requests')
        assert expected['successful_requests'] == 5 and expected['client_errors'] == expected['server_errors'] == 0
        save('sidecar-http.json', expected)
        result['checks']['SC01_real_http_capture_excludes_health'] = True
        print('SC01 real HTTP capture PASS', flush=True)
        manual = {'apiVersion': 'batch/v1', 'kind': 'Job', 'metadata': {'name': run + '-manual'}, 'spec': copy.deepcopy(cron['spec']['jobTemplate']['spec'])}
        manual['spec']['backoffLimit'] = 0
        set_report_env(manual, REPORT_DATE=day, REPORT_RUN_ID=run)
        made = create(manual)
        assert report_row(await_job(made['metadata']['name'])) == expected, 'Access report mismatch'
        result['checks']['CJ01_manual_job_real_access_report'] = True
        print('CJ01 PASS', flush=True)

        negative = copy.deepcopy(manual)
        negative['metadata']['name'] = run + '-negative'
        set_report_env(negative, LOG_STORE_URL='http://127.0.0.1:1')
        made = create(negative)
        assert 'Hoàn tất báo cáo' not in await_job(made['metadata']['name'], expect_failure=True), 'Failure was swallowed'
        result['checks']['CJ03_receiver_error_fails_job'] = True
        print('CJ03 negative control PASS', flush=True)

        scheduled = copy.deepcopy(cron)
        scheduled['metadata']['name'] = run + '-schedule'
        scheduled['spec'].update(schedule='* * * * *', suspend=False, startingDeadlineSeconds=60)
        scheduled['spec']['jobTemplate']['spec']['backoffLimit'] = 0
        scheduled = create(scheduled)
        deadline = time.monotonic() + 125
        while time.monotonic() < deadline:
            jobs = obj('-n', 'bookinfo', 'get', 'jobs')['items']
            matches = [j for j in jobs if any(o.get('uid') == scheduled['metadata']['uid'] and o.get('controller') for o in j['metadata'].get('ownerReferences', []))]
            if matches:
                job = matches[0]
                save('scheduled-job.json', job)
                assert job['metadata'].get('annotations', {}).get('batch.kubernetes.io/cronjob-scheduled-timestamp'), 'No controller schedule timestamp'
                daily = report_row(await_job(job['metadata']['name']))
                assert daily['date'] == (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
                assert daily['run_id'] == '', 'Scheduled report must include all access events'
                fresh = obj('-n', 'bookinfo', 'get', 'cronjob', scheduled['metadata']['name'])
                assert fresh.get('status', {}).get('lastScheduleTime'), 'CronJob never scheduled'
                save('scheduled-cronjob.json', fresh)
                break
            time.sleep(3)
        else:
            raise TimeoutError('CronJob controller did not schedule the demo Job')
        result['checks']['CJ02_actual_controller_schedule'] = True
        print('CJ02 real schedule PASS', flush=True)
    except Exception as exc:
        result['error'] = str(exc)
        print('FAIL: ' + str(exc), flush=True)
    finally:
        cleanup_errors = []
        for namespace, kind, name, uid in reversed(owned):
            try:
                actual = obj('-n', namespace, 'get', kind, name)
                assert actual['metadata']['uid'] == uid and actual['metadata']['labels'].get('nt132.lab/tv3-run') == run
                k('-n', namespace, 'delete', kind, name, '--cascade=foreground', '--wait=true', '--timeout=90s')
            except Exception as exc:
                cleanup_errors.append(str(exc))
        if baseline is not None:
            try:
                assert fingerprint() == baseline, 'Existing UC04 data changed'
            except Exception as exc:
                cleanup_errors.append(str(exc))
        result['cleanup_errors'] = cleanup_errors
        result['finished_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
        result['passed'] = len(result['checks']) == 6 and not result.get('error') and not cleanup_errors
        save('result.json', result)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

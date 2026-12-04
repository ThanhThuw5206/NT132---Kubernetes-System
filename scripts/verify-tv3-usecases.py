#!/usr/bin/env python3
"""Run TV3 storage/scheduled-report checks on the lab; retain evidence, remove owned test data."""
import argparse
import copy
import datetime as dt
import decimal
import hashlib
import json
import pathlib
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]


def report_row(output):
    for line in output.splitlines():
        fields = [part.strip() for part in line.split('|')]
        if len(fields) == 3:
            try:
                return (dt.date.fromisoformat(fields[0]).isoformat(), int(fields[1]), decimal.Decimal(fields[2]))
            except (ValueError, decimal.InvalidOperation):
                pass
    raise ValueError('Report has no valid date/count/amount row')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    run = 'tv3-' + dt.datetime.now(dt.timezone.utc).strftime('%m%d%H%M%S')
    result = {'run': run, 'started_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
              'executor': 'Codex in TV3 session; personal and independent sign-off pending', 'checks': {}}
    owned = []
    seeded = False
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

    def create(resource):
        resource = copy.deepcopy(resource)
        metadata = resource['metadata']
        metadata.setdefault('labels', {})['nt132.lab/tv3-run'] = run
        for key in ('uid', 'resourceVersion', 'creationTimestamp', 'managedFields', 'generation', 'ownerReferences'):
            metadata.pop(key, None)
        resource.pop('status', None)
        made = json.loads(k('-n', 'shop-db', 'create', '-f', '-', '-o', 'json', payload=resource))
        owned.append((made['kind'].lower(), made['metadata']['name'], made['metadata']['uid']))
        return made

    def await_job(name, expect_failure=False):
        deadline = time.monotonic() + 160
        while time.monotonic() < deadline:
            job = obj('-n', 'shop-db', 'get', 'job', name)
            conditions = {c['type']: c['status'] for c in job.get('status', {}).get('conditions', [])}
            if conditions.get('Complete') == 'True' or conditions.get('Failed') == 'True':
                save(name + '.json', job)
                logs = k('-n', 'shop-db', 'logs', 'job/' + name, '--all-containers=true')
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

        k('apply', '-f', str(ROOT / 'usecases/uc05-cronjob.yaml'))
        cron = obj('-n', 'shop-db', 'get', 'cronjob', 'daily-sales-report')
        assert cron['spec']['schedule'] == '0 1 * * *' and cron['spec']['timeZone'] == 'Asia/Ho_Chi_Minh'
        original_report = report_row(pg("SELECT current_date-1, count(*), coalesce(sum(amount),0) FROM sales WHERE created_at >= (current_date-1)::timestamptz AND created_at < current_date::timestamptz;"))
        # Three yesterday records, plus today and two-days-ago controls. Remove only this run's rows.
        pg("INSERT INTO sales(item,amount,created_at) VALUES " + ','.join(
            "('%s-%s',%s,(current_date%s)::timestamptz + interval '12 hours')" % (run, suffix, amount, offset)
            for suffix, amount, offset in [('book',120000,'-1'),('pen',15000,'-1'),('bag',300000,'-1'),('today',700000,''),('older',900000,'-2')]) + ';')
        seeded = True
        expected = (original_report[0], original_report[1] + 3, original_report[2] + decimal.Decimal(435000))
        manual = {'apiVersion': 'batch/v1', 'kind': 'Job', 'metadata': {'name': run + '-manual'}, 'spec': copy.deepcopy(cron['spec']['jobTemplate']['spec'])}
        manual['spec']['backoffLimit'] = 0
        made = create(manual)
        assert report_row(await_job(made['metadata']['name'])) == expected, 'Daily filtering/report result mismatch'
        result['checks']['CJ01_manual_job_and_daily_filter'] = True
        print('CJ01 PASS', flush=True)

        negative = copy.deepcopy(manual)
        negative['metadata']['name'] = run + '-negative'
        negative['spec']['template']['spec']['containers'][0].setdefault('env', []).append({'name': 'POSTGRES_DB', 'value': 'tv3_missing_database'})
        made = create(negative)
        assert 'Hoàn tất báo cáo.' not in await_job(made['metadata']['name'], expect_failure=True), 'Failure was swallowed'
        result['checks']['CJ03_database_error_fails_job'] = True
        print('CJ03 negative control PASS', flush=True)

        scheduled = copy.deepcopy(cron)
        scheduled['metadata']['name'] = run + '-schedule'
        scheduled['spec'].update(schedule='* * * * *', suspend=False, startingDeadlineSeconds=60)
        scheduled['spec']['jobTemplate']['spec']['backoffLimit'] = 0
        scheduled = create(scheduled)
        deadline = time.monotonic() + 125
        while time.monotonic() < deadline:
            jobs = obj('-n', 'shop-db', 'get', 'jobs')['items']
            matches = [j for j in jobs if any(o.get('uid') == scheduled['metadata']['uid'] and o.get('controller') for o in j['metadata'].get('ownerReferences', []))]
            if matches:
                job = matches[0]
                save('scheduled-job.json', job)
                assert job['metadata'].get('annotations', {}).get('batch.kubernetes.io/cronjob-scheduled-timestamp'), 'No controller schedule timestamp'
                assert report_row(await_job(job['metadata']['name'])) == expected
                fresh = obj('-n', 'shop-db', 'get', 'cronjob', scheduled['metadata']['name'])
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
        for kind, name, uid in reversed(owned):
            try:
                actual = obj('-n', 'shop-db', 'get', kind, name)
                assert actual['metadata']['uid'] == uid and actual['metadata']['labels'].get('nt132.lab/tv3-run') == run
                k('-n', 'shop-db', 'delete', kind, name, '--cascade=foreground', '--wait=true', '--timeout=90s')
            except Exception as exc:
                cleanup_errors.append(str(exc))
        if seeded:
            try:
                pg("DELETE FROM sales WHERE item LIKE '%s-%%';" % run)
                assert fingerprint() == baseline, 'Test data cleanup changed existing data'
            except Exception as exc:
                cleanup_errors.append(str(exc))
        result['cleanup_errors'] = cleanup_errors
        result['finished_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
        result['passed'] = len(result['checks']) == 5 and not result.get('error') and not cleanup_errors
        save('result.json', result)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

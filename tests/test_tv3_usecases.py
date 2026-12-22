import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('uc_checks', ROOT / 'scripts/verify-tv3-usecases.py')
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)
BASH = shutil.which('bash') or ('C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else None)


class ReportChecks(unittest.TestCase):
    def test_parse_actual_report_and_reject_non_results(self):
        report = {'date': '2026-12-21', 'scope': 'GET /productpage', 'total_requests': 5}
        self.assertEqual(checks.report_row('header\n' + json.dumps(report)), report)
        for text in ('ERROR: connection failed', 'ngay | so_don | doanh_thu',
                     '{"date":"2026-02-30","scope":"GET /productpage","total_requests":1}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                checks.report_row(text)

    def test_report_job_overrides_env_without_duplicate_names(self):
        job = {'spec': {'template': {'spec': {'containers': [{'env': [
            {'name': 'LOG_STORE_URL', 'value': 'http://store'}]}]}}}}
        checks.set_report_env(job, LOG_STORE_URL='http://127.0.0.1:1', REPORT_DATE='2026-12-21')
        env = job['spec']['template']['spec']['containers'][0]['env']
        self.assertEqual(len(env), 2)
        self.assertEqual({e['name']: e['value'] for e in env}['LOG_STORE_URL'], 'http://127.0.0.1:1')


class MigrationGuardChecks(unittest.TestCase):
    def test_calico_install_cni_is_allowed_but_istio_cni_and_foreign_nodeport_are_rejected(self):
        script = (ROOT / 'scripts/11-migrate-calico-only.sh').read_text(encoding='utf-8')
        guard = script.split("python3 - <<'PY'\n", 1)[1].split('\nPY', 1)[0]
        for scenario in ('calico', 'istio-cni', 'foreign-port'):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as tmp:
                data = {
                    'namespaces.json': {'items': []},
                    'pods.json': {'items': [{'metadata': {'name': 'calico-node', 'namespace': 'istio-system' if scenario == 'istio-cni' else 'calico-system'},
                                             'spec': {'initContainers': [{'name': 'install-cni'}], 'containers': [{'name': 'calico-node'}]}}]},
                    'services.json': {'items': [{'metadata': {'namespace': 'other' if scenario == 'foreign-port' else 'istio-system', 'name': 'istio-ingressgateway'},
                                                 'spec': {'ports': [{'nodePort': 30080}]}}]},
                    'helm.json': [],
                    'deployments.json': {'items': [{'metadata': {'name': name}} for name in
                                                  ('details-v1', 'ratings-v1', 'reviews-v1', 'reviews-v2', 'reviews-v3', 'productpage-v1')]},
                }
                for name, value in data.items():
                    (pathlib.Path(tmp) / name).write_text(json.dumps(value), encoding='utf-8')
                p = subprocess.run([sys.executable, '-c', guard], env=dict(os.environ, BACKUP=tmp),
                                   capture_output=True, text=True, encoding='utf-8', timeout=10)
                self.assertEqual(p.returncode == 0, scenario == 'calico', p.stderr)


if __name__ == '__main__':
    unittest.main()

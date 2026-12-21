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
        self.assertEqual(checks.report_row('ngay | luot_truy_cap\n2026-12-03 | 3\n(1 row)'), ('2026-12-03', 3))
        for text in ('ERROR: connection failed', 'ngay | luot_truy_cap', '2026-02-30 | 3', '2026-12-03 | -1'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                checks.report_row(text)

    @unittest.skipUnless(BASH, 'bash required')
    def test_database_error_cannot_print_completion_or_exit_success(self):
        source = (ROOT / 'usecases/uc05-cronjob.yaml').read_text(encoding='utf-8')
        body = source.split('                - |\n', 1)[1]
        body = '\n'.join(line[18:] for line in body.splitlines())
        prefix = 'psql() { echo "mock database failure" >&2; return 2; }\n'
        result = subprocess.run([BASH], input=prefix + body + '\n', text=True, encoding='utf-8', capture_output=True, timeout=15,
                                env=dict(os.environ, POSTGRES_USER='shop', POSTGRES_PASSWORD='dummy', POSTGRES_DB='shop'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('mock database failure', result.stderr)
        self.assertNotIn('Hoàn tất báo cáo.', result.stdout)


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

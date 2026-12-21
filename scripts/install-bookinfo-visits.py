#!/usr/bin/env python3
"""Enable UC05 on the Bookinfo endpoint without changing its NodePort."""
import base64
import json
import pathlib
import re
import secrets
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
USE_CASES = ROOT / "usecases"
SOURCE = USE_CASES / "bookinfo-visits"
WRITER_SECRET = "bookinfo-visit-writer"


def kubectl(*args, input_text=None):
    result = subprocess.run(
        ["kubectl", *args], input=input_text, capture_output=True,
        encoding="utf-8", timeout=360, check=True,
    )
    return result.stdout.strip()


def get(namespace, resource, name, *, optional=False):
    args = ["-n", namespace, "get", resource, name, "-o", "json"]
    if optional:
        args.append("--ignore-not-found")
    output = kubectl(*args)
    return json.loads(output) if output else None


def secret_text(secret, key):
    return base64.b64decode(secret["data"][key]).decode("utf-8")


def main():
    node = json.loads(kubectl("get", "node", "cp-01", "-o", "json"))
    if {"type": "InternalIP", "address": "10.20.0.10"} not in node["status"]["addresses"]:
        raise RuntimeError("Wrong cluster: expected cp-01 at 10.20.0.10")

    service = get("bookinfo", "service", "productpage")["spec"]
    port = next((entry for entry in service["ports"] if entry.get("nodePort") == 30080), {})
    selector = service.get("selector")
    baseline_selector = {"app": "productpage"}
    recording_selector = {"app": "bookinfo-visits"}
    if (service["type"] != "NodePort" or port.get("port") != 9080
            or port.get("targetPort") != 9080 or selector not in (baseline_selector, recording_selector)):
        raise RuntimeError("Expected the Bookinfo Service on NodePort 30080 targeting port 9080")

    kubectl("-n", "shop-db", "wait", "--for=condition=Ready", "pod/postgres-0", "--timeout=180s")
    database = secret_text(get("shop-db", "secret", "postgres-secret"), "POSTGRES_DB")
    writer = get("bookinfo", "secret", WRITER_SECRET, optional=True)
    if writer is None:
        password = secrets.token_hex(24)
        kubectl("create", "-f", "-", input_text=json.dumps({
            "apiVersion": "v1", "kind": "Secret",
            "metadata": {"namespace": "bookinfo", "name": WRITER_SECRET},
            "stringData": {"password": password, "database": database},
        }))
    else:
        password = secret_text(writer, "password")
        if secret_text(writer, "database") != database:
            raise RuntimeError("The visit writer Secret points to a different PostgreSQL database")
    if not re.fullmatch("[0-9a-f]{48}", password):
        raise RuntimeError("Unexpected password format in the visit writer Secret")

    # Pass the password over stdin rather than a kubectl command argument.
    sql = f"\\set writer_password {password}\n" + (SOURCE / "schema.sql").read_text(encoding="utf-8")
    kubectl(
        "-n", "shop-db", "exec", "-i", "postgres-0", "--", "sh", "-ec",
        'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
        input_text=sql,
    )
    print(kubectl("apply", "-k", str(SOURCE)))
    print(kubectl("-n", "bookinfo", "rollout", "status", "deploy/bookinfo-visits", "--timeout=300s"))
    kubectl("-n", "bookinfo", "exec", "deploy/bookinfo-visits", "--", "node", "-e", """
      const { Client } = require('pg');
      const client = new Client({ connectionTimeoutMillis: 5000, statement_timeout: 5000 });
      (async () => {
        try {
          await client.connect();
          await client.query('BEGIN');
          await client.query('INSERT INTO public.bookinfo_page_views VALUES ($1, now())', [require('node:crypto').randomUUID()]);
          await client.query('ROLLBACK');
        } finally {
          await client.end();
        }
      })().catch((error) => { console.error(error.code ?? error.name); process.exitCode = 1; });
    """)
    print(kubectl("apply", "-f", str(USE_CASES / "uc05-cronjob.yaml")))

    if selector == baseline_selector:
        patch = [
            {"op": "test", "path": "/spec/selector", "value": baseline_selector},
            {"op": "replace", "path": "/spec/selector", "value": recording_selector},
        ]
        print(kubectl("-n", "bookinfo", "patch", "svc/productpage", "--type=json", "-p", json.dumps(patch)))
    if get("shop-db", "cronjob", "daily-sales-report", optional=True):
        print(kubectl("-n", "shop-db", "patch", "cronjob/daily-sales-report",
                      "--type=merge", "-p", '{"spec":{"suspend":true}}'))
    print("UC05 enabled: productpage NodePort 30080 → bookinfo-visits → productpage-origin")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        # PostgreSQL stderr can include password-bearing SQL during role creation.
        if error.cmd[:6] == ["kubectl", "-n", "shop-db", "exec", "-i", "postgres-0"]:
            raise SystemExit("Could not prepare the visit table and role in shop-db.") from None
        if error.cmd[:4] == ["kubectl", "create", "-f", "-"]:
            raise SystemExit("Could not create the visit writer Secret. Check access or rerun setup.") from None
        raise SystemExit(error.stderr.strip() or f"kubectl exited with {error.returncode}") from None

#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
cluster_ready
cd "$ROOT"
k() { kubectl "$@"; }
stamp() { date '+%Y-%m-%d %H:%M:%S %Z'; }
section() { echo; echo "=== $1 | $(stamp) ==="; }

section 'Baseline'
k get nodes -o wide
k -n bookinfo get deploy productpage-v1 -o wide
ORIGINAL_IMAGE="$(k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.template.spec.containers[?(@.name=="productpage")].image}')"
ORIGINAL_REPLICAS="$(k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.replicas}')"
ORIGINAL_MIN_READY="$(k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.minReadySeconds}')"
ORIGINAL_MIN_READY="${ORIGINAL_MIN_READY:-0}"
ORIGINAL_STRATEGY="$(k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.strategy}')"
echo "Original image=$ORIGINAL_IMAGE replicas=$ORIGINAL_REPLICAS"
if k -n bookinfo get hpa productpage >/dev/null 2>&1 || k -n bookinfo get deploy load-generator >/dev/null 2>&1; then
  die 'Existing HPA or load generator: inspect and clean up before cross-check.'
fi
cleanup() {
  local result=$?
  trap - EXIT
  k -n bookinfo delete -f usecases/uc03-load-generator.yaml --ignore-not-found || true
  k -n bookinfo delete -f usecases/uc03-hpa.yaml --ignore-not-found || true
  if [[ -n "${JOB:-}" ]]; then k -n bookinfo delete job "$JOB" --ignore-not-found || true; fi
  k -n bookinfo set image deploy/productpage-v1 "productpage=$ORIGINAL_IMAGE" || true
  k -n bookinfo scale deploy/productpage-v1 --replicas="$ORIGINAL_REPLICAS" || true
  k -n bookinfo patch deploy productpage-v1 --type=merge \
    -p "{\"spec\":{\"strategy\":$ORIGINAL_STRATEGY,\"minReadySeconds\":$ORIGINAL_MIN_READY}}" || true
  exit "$result"
}
trap cleanup EXIT

section 'RU01 rolling update'
k -n bookinfo patch deploy productpage-v1 --patch-file usecases/uc01-rolling-update-patch.yaml
k -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
k -n bookinfo set image deploy/productpage-v1 productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:1.20.2
k -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
k -n bookinfo get deploy productpage-v1 -o wide
k -n bookinfo get pods -l app=productpage -o wide

section 'RU02 rollback'
k -n bookinfo set image deploy/productpage-v1 productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:khong-ton-tai
sleep 20
k -n bookinfo get pods -l app=productpage
k -n bookinfo rollout undo deploy/productpage-v1
k -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
k -n bookinfo set image deploy/productpage-v1 "productpage=$ORIGINAL_IMAGE"
k -n bookinfo scale deploy/productpage-v1 --replicas="$ORIGINAL_REPLICAS"
k -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
k -n bookinfo get deploy productpage-v1 -o wide

section 'SH01 liveness restart'
POD="$(k -n bookinfo get pods -l app=productpage -o json | python3 -c 'import json,sys; pods=[p for p in json.load(sys.stdin)["items"] if not p["metadata"].get("deletionTimestamp") and p["status"].get("phase")=="Running" and any(c.get("type")=="Ready" and c.get("status")=="True" for c in p["status"].get("conditions",[]))]; assert pods, "No non-terminating Ready productpage Pod"; print(pods[0]["metadata"]["name"])')"
RESTARTS_BEFORE="$(k -n bookinfo get pod "$POD" -o jsonpath='{.status.containerStatuses[?(@.name=="productpage")].restartCount}')"
k -n bookinfo get pod "$POD" -o jsonpath='{.metadata.uid}{" restarts="}{.status.containerStatuses[?(@.name=="productpage")].restartCount}{"\n"}'
k -n bookinfo exec "$POD" -c productpage -- sh -c 'kill -TERM 1' || true
sleep 20
RESTARTS_AFTER="$(k -n bookinfo get pod "$POD" -o jsonpath='{.status.containerStatuses[?(@.name=="productpage")].restartCount}')"
k -n bookinfo get pod "$POD" -o jsonpath='{.metadata.uid}{" restarts="}{.status.containerStatuses[?(@.name=="productpage")].restartCount}{"\n"}'
(( RESTARTS_AFTER > RESTARTS_BEFORE )) || die 'SH01 failed: restart count did not increase'
k -n bookinfo wait --for=condition=Ready "pod/$POD" --timeout=180s

section 'SH02 ReplicaSet replaces pod'
k -n bookinfo delete pod "$POD" --wait=true
k -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
k -n bookinfo get pods -l app=productpage -o wide

section 'HPA01 scale up'
k -n bookinfo scale deploy/productpage-v1 --replicas=1
k -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
[[ "$(k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.replicas}')" == 1 ]] || die 'HPA baseline must be one replica'
k -n bookinfo apply -f usecases/uc03-hpa.yaml
k -n bookinfo get hpa productpage
k -n bookinfo apply -f usecases/uc03-load-generator.yaml
k -n bookinfo scale deploy/load-generator --replicas=6
for attempt in {1..18}; do
  sleep 20
  k -n bookinfo get hpa productpage
  replicas="$(k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.replicas}')"
  if (( replicas > 1 )); then echo "HPA01 PASS: replicas=$replicas"; break; fi
  if (( attempt == 18 )); then echo 'HPA01 FAIL: no scale up'; exit 1; fi
done

section 'HPA02 scale down'
k -n bookinfo delete -f usecases/uc03-load-generator.yaml --ignore-not-found
for attempt in {1..24}; do
  sleep 20
  k -n bookinfo get hpa productpage
  replicas="$(k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.replicas}')"
  if (( replicas == 1 )); then echo 'HPA02 PASS: replicas=1'; break; fi
  if (( attempt == 24 )); then echo 'HPA02 FAIL: no scale down'; exit 1; fi
done
k -n bookinfo delete -f usecases/uc03-hpa.yaml --ignore-not-found
k -n bookinfo get deploy productpage-v1

section 'ST01 and ST02 persistent data and PVC'
k -n shop-db rollout status statefulset/postgres --timeout=300s
BEFORE="$(k -n shop-db exec postgres-0 -- psql -U shop -d shop -tAc 'SELECT count(*) FROM sales')"
PVC_BEFORE="$(k -n shop-db get pvc data-postgres-0 -o jsonpath='{.spec.volumeName}')"
echo "count before=$BEFORE volume=$PVC_BEFORE"
k -n shop-db delete pod postgres-0 --wait=true
k -n shop-db rollout status statefulset/postgres --timeout=300s
k -n shop-db wait --for=condition=Ready pod/postgres-0 --timeout=300s
AFTER="$(k -n shop-db exec postgres-0 -- psql -U shop -d shop -tAc 'SELECT count(*) FROM sales')"
PVC_AFTER="$(k -n shop-db get pvc data-postgres-0 -o jsonpath='{.spec.volumeName}')"
echo "count after=$AFTER volume=$PVC_AFTER"
[[ "$BEFORE" == "$AFTER" && "$PVC_BEFORE" == "$PVC_AFTER" ]] || die 'ST01/ST02 failed'
k -n shop-db get pvc,pod -o wide

section 'CJ01 access report (manual); CJ02 scheduling needs verify-tv3-usecases.py'
k -n bookinfo get cronjob daily-access-report -o wide
k -n bookinfo get cronjob daily-access-report -o jsonpath='{.spec.schedule}{" "}{.spec.timeZone}{"\n"}'
JOB="tv1-crosscheck-$(date +%s)"
k -n bookinfo create job --from=cronjob/daily-access-report "$JOB"
k -n bookinfo wait --for=condition=complete "job/$JOB" --timeout=180s
k -n bookinfo logs "job/$JOB"
k -n bookinfo delete job "$JOB"
section 'Complete'

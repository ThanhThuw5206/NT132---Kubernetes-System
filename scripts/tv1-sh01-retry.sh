#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
cluster_ready
POD="$(kubectl -n bookinfo get pod -l app=productpage -o jsonpath='{.items[0].metadata.name}')"
echo "Pod: $POD"
kubectl -n bookinfo get pod "$POD" -o jsonpath='{.metadata.uid}{" restarts="}{.status.containerStatuses[?(@.name=="productpage")].restartCount}{"\n"}'
kubectl -n bookinfo exec "$POD" -c productpage -- /bin/sh -c 'kill -TERM 1' || true
sleep 25
kubectl -n bookinfo get pod "$POD" -o jsonpath='{.metadata.uid}{" restarts="}{.status.containerStatuses[?(@.name=="productpage")].restartCount}{"\n"}'
kubectl -n bookinfo wait --for=condition=Ready "pod/$POD" --timeout=180s

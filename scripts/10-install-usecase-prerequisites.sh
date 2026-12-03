#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
cluster_ready
lab_nodes
need curl
need python3

mkdir -p "$ROOT/.cache/usecase-prerequisites"
curl -fLsS 'https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.9.1/components.yaml' \
  -o "$ROOT/.cache/usecase-prerequisites/metrics-server.yaml"
kubectl apply -f "$ROOT/.cache/usecase-prerequisites/metrics-server.yaml"

# Preserve upstream container arguments while making the lab's kubelet certificates usable.
kubectl -n kube-system get deployment metrics-server -o json | python3 -c '
import json, sys
d = json.load(sys.stdin)
c = next(c for c in d["spec"]["template"]["spec"]["containers"] if c["name"] == "metrics-server")
args = [a for a in c.get("args", []) if a != "--kubelet-insecure-tls"] + ["--kubelet-insecure-tls"]
patch = {"spec": {"template": {"spec": {
    "nodeName": "cp-01",
    "tolerations": [{"key": "node-role.kubernetes.io/control-plane", "operator": "Exists", "effect": "NoSchedule"}],
    "containers": [{"name": "metrics-server", "args": args}]
}}}}
print(json.dumps(patch))
' | kubectl -n kube-system patch deployment metrics-server --type=strategic --patch-file /dev/stdin
kubectl -n kube-system rollout status deployment/metrics-server --timeout=300s

curl -fLsS 'https://raw.githubusercontent.com/rancher/local-path-provisioner/v0.0.30/deploy/local-path-storage.yaml' \
  -o "$ROOT/.cache/usecase-prerequisites/local-path-storage.yaml"
kubectl apply -f "$ROOT/.cache/usecase-prerequisites/local-path-storage.yaml"
kubectl -n local-path-storage rollout status deployment/local-path-provisioner --timeout=300s
kubectl get storageclass local-path
for attempt in {1..12}; do
  if kubectl top nodes; then exit 0; fi
  sleep 10
done
die "Metrics API did not return node usage within two minutes."

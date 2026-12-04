#!/usr/bin/env bash
source "$(dirname "$0")/lib.sh"
cluster_ready
lab_nodes
kubectl wait --for=condition=Ready node "${LAB_NODES[@]}" --timeout=180s
kubectl -n kube-system rollout status deploy/coredns --timeout=180s
kubectl -n cattle-system rollout status deploy/rancher --timeout=180s
kubectl get tigerastatus
kubectl -n kube-system rollout status deploy/metrics-server --timeout=180s
kubectl -n local-path-storage rollout status deploy/local-path-provisioner --timeout=180s
kubectl top nodes
kubectl get nodes -o wide
kubectl -n cattle-system get ingress
kubectl -n bookinfo get svc productpage -o wide
kubectl get pods -A --field-selector=status.phase=Pending
echo "Also perform the DNS/TLS test and external HTTP tests in docs/deploy-cloud.md."

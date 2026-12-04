#!/usr/bin/env bash
# Existing cluster only. Backups remain private on the control plane.
source "$(dirname "$0")/lib.sh"
[[ "${1:-}" == --apply ]] || die "Usage: bash scripts/11-migrate-calico-only.sh --apply"
cluster_ready
lab_nodes
need python3
need helm
need curl
kubectl wait --for=condition=Ready node "${LAB_NODES[@]}" --timeout=180s
[[ "$(kubectl -n bookinfo get hpa -o jsonpath='{.items[*].metadata.name}')" == '' ]] || die 'Stop the active HPA experiment first.'
umask 077
mkdir -p "$ROOT/.cache"
backup="$(mktemp -d "$ROOT/.cache/calico-only-backup.XXXXXX")"
export BACKUP="$backup"
kubectl get namespaces -o json > "$backup/namespaces.json"
kubectl get pods -A -o json > "$backup/pods.json"
kubectl get services -A -o json > "$backup/services.json"
kubectl -n bookinfo get deployments -o json > "$backup/deployments.json"
helm list -A -o json > "$backup/helm.json"
python3 - <<'PY'
import json, os, pathlib
p=pathlib.Path(os.environ['BACKUP'])
read=lambda n: json.loads((p/n).read_text())
for ns in read('namespaces.json')['items']:
    name=ns['metadata']['name']; labels=ns['metadata'].get('labels',{})
    if name not in ('bookinfo','shop-db','istio-system'):
        assert labels.get('istio-injection')!='enabled' and not labels.get('istio.io/rev') and labels.get('istio.io/dataplane-mode')!='ambient', 'Foreign mesh namespace: '+name
for pod in read('pods.json')['items']:
    names=[c['name'] for field in ('containers','initContainers') for c in pod['spec'].get(field,[])]
    if 'istio-proxy' in names:
        assert pod['metadata']['namespace'] in ('bookinfo','istio-system'), 'Foreign proxy: '+pod['metadata']['name']
    assert not (pod['metadata']['namespace']=='istio-system' and any(n in ('install-cni','ztunnel') for n in names)), 'Istio CNI/ambient migration needs a separate procedure'
for svc in read('services.json')['items']:
    if any(port.get('nodePort')==30080 for port in svc['spec'].get('ports',[])):
        assert (svc['metadata']['namespace'],svc['metadata']['name']) in (('bookinfo','productpage'),('istio-system','istio-ingressgateway')), 'NodePort 30080 has a different owner'
for release in read('helm.json'):
    if release['namespace']=='istio-system':
        assert release['name'] in ('istio-base','istiod','istio-ingressgateway'), 'Unknown Helm release in istio-system'
names={d['metadata']['name'] for d in read('deployments.json')['items']}
assert names=={'details-v1','ratings-v1','reviews-v1','reviews-v2','reviews-v3','productpage-v1'}, 'Unexpected Bookinfo deployments'
PY
if kubectl get ns istio-system >/dev/null 2>&1; then
  kubectl -n istio-system rollout status deploy/istiod --timeout=300s
  kubectl -n istio-system get deployments,statefulsets,daemonsets,pvc -o json > "$backup/istio-workloads.json"
  python3 - <<'PY'
import json, os, pathlib
for r in json.loads((pathlib.Path(os.environ['BACKUP'])/'istio-workloads.json').read_text())['items']:
    assert r['kind']=='Deployment' and r['metadata']['name'] in ('istiod','istio-ingressgateway','prometheus','kiali'), 'Unknown workload/storage in istio-system'
PY
fi
# Save and remove only mesh configuration in Bookinfo. Other namespaces stop the migration.
mapfile -t mesh_kinds < <(kubectl api-resources --verbs=list --namespaced=true -o name | awk '/\.istio\.io$/')
for kind in "${mesh_kinds[@]}"; do
  kubectl get "$kind" -A -o json > "$backup/$kind.json"
  python3 - "$backup/$kind.json" <<'PY'
import json, sys
for r in json.load(open(sys.argv[1]))['items']:
    assert r['metadata']['namespace']=='bookinfo', 'Foreign Istio configuration: '+r['metadata']['name']
PY
  kubectl -n bookinfo delete "$kind" --all --wait=true
done
kubectl label ns bookinfo istio-injection=disabled --overwrite
kubectl label ns bookinfo istio.io/rev- istio.io/dataplane-mode- --overwrite
python3 - <<'PY'
import json, os, pathlib, subprocess
data=json.loads((pathlib.Path(os.environ['BACKUP'])/'deployments.json').read_text())
for d in data['items']:
    meta=d['spec']['template']['metadata']
    changes={key:None for key in meta.get('annotations',{}) if 'istio' in key}
    label_changes={key:None for key in meta.get('labels',{}) if key.startswith(('istio.io/','security.istio.io/'))}
    patch={'spec':{'template':{'metadata':{'annotations':changes,'labels':label_changes}}}}
    subprocess.run(['kubectl','-n','bookinfo','patch','deployment',d['metadata']['name'],'--type=merge','-p',json.dumps(patch)],check=True)
PY
if ! kubectl -n bookinfo get pods -o json | python3 "$ROOT/scripts/check-bookinfo-pods.py" --baseline >/dev/null; then
  kubectl -n bookinfo rollout restart deploy/details-v1 deploy/ratings-v1 deploy/reviews-v2 deploy/productpage-v1
fi
for name in details-v1 ratings-v1 reviews-v2 productpage-v1; do
  kubectl -n bookinfo rollout status "deployment/$name" --timeout=300s
done
kubectl -n bookinfo get pods -o json | python3 "$ROOT/scripts/check-bookinfo-pods.py" --baseline
service_ip="$(kubectl -n bookinfo get svc productpage -o jsonpath='{.spec.clusterIP}')"
curl -fsS --max-time 20 "http://$service_ip:9080/productpage" > "$backup/site-before.html"
grep -q Reviewer1 "$backup/site-before.html"
grep -q Reviewer2 "$backup/site-before.html"
if kubectl -n istio-system get svc istio-ingressgateway >/dev/null 2>&1; then
  kubectl -n istio-system get svc istio-ingressgateway -o json > "$backup/gateway.json"
  python3 - "$backup/gateway.json" <<'PY'
import json, subprocess, sys
s=json.load(open(sys.argv[1])); ports=s['spec']['ports']
for port in ports: port.pop('nodePort',None)
subprocess.run(['kubectl','-n','istio-system','patch','svc','istio-ingressgateway','--type=merge','-p',json.dumps({'spec':{'type':'ClusterIP','ports':ports,'externalTrafficPolicy':None}})],check=True)
PY
fi
kubectl -n bookinfo patch svc productpage --type=merge -p '{"spec":{"type":"NodePort","externalTrafficPolicy":"Cluster","ports":[{"name":"http","port":9080,"targetPort":9080,"protocol":"TCP","nodePort":30080}]}}'
for ip in 10.20.0.11 10.20.0.12; do
  curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 20 "http://$ip:30080/productpage" > "$backup/site-$ip.html"
  grep -q Reviewer1 "$backup/site-$ip.html"
  grep -q Reviewer2 "$backup/site-$ip.html"
  echo "Direct NodePort $ip:30080 HTTP 200; both reviewers present"
done
# Routing is verified before removing the control plane and its webhooks.
for release in istio-ingressgateway istiod istio-base; do
  if helm list -n istio-system -q | grep -qx "$release"; then
    helm uninstall "$release" -n istio-system --wait --timeout 300s
  fi
done
if kubectl get ns istio-system >/dev/null 2>&1; then
  kubectl delete namespace istio-system --wait=true --timeout=180s
fi
python3 - <<'PY'
import json, subprocess
def get(kind):
    return json.loads(subprocess.check_output(['kubectl','get',kind,'-A','-o','json']))['items']
roles=set()
for b in get('clusterrolebindings'):
    subjects=b.get('subjects',[])
    if subjects and all(s.get('kind')=='ServiceAccount' and s.get('namespace')=='istio-system' for s in subjects):
        subprocess.run(['kubectl','delete','clusterrolebinding',b['metadata']['name']],check=True)
        roles.add(b['roleRef']['name'])
remaining=get('clusterrolebindings')+get('rolebindings')
for name in roles:
    if name.startswith(('istio','kiali','prometheus')) and not any(b['roleRef'].get('kind')=='ClusterRole' and b['roleRef']['name']==name for b in remaining):
        subprocess.run(['kubectl','delete','clusterrole',name,'--ignore-not-found'],check=True)
for kind in ('mutatingwebhookconfigurations','validatingwebhookconfigurations'):
    for r in get(kind):
        hooks=r.get('webhooks',[])
        if hooks and all(h.get('clientConfig',{}).get('service',{}).get('namespace')=='istio-system' for h in hooks):
            subprocess.run(['kubectl','delete',kind,r['metadata']['name']],check=True)
PY
mapfile -t crds < <(kubectl get crds -o name | grep '\.istio\.io$' || true)
for crd in "${crds[@]}"; do
  kind="${crd#*/}"
  [[ "$(kubectl get "$kind" -A -o jsonpath='{.items[*].metadata.name}')" == '' ]] || die "Remaining instances of $kind; keeping CRD"
  kubectl delete "$crd"
done
kubectl get pods -A -o json > "$backup/final-pods.json"
python3 - "$backup/final-pods.json" <<'PY'
import json, sys
for p in json.load(open(sys.argv[1]))['items']:
    if p['metadata'].get('deletionTimestamp'): continue
    assert not any(c['name']=='istio-proxy' for field in ('containers','initContainers') for c in p['spec'].get(field,[])), 'A proxy remains'
PY
kubectl get tigerastatus
kubectl -n kube-system rollout status deploy/coredns --timeout=180s
kubectl -n cattle-system rollout status deploy/rancher --timeout=180s
kubectl top nodes
echo "Calico-only migration complete. Private backup: $backup"

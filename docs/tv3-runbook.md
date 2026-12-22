# TV3 — UC04/UC05 trên kiến trúc Calico

## Phạm vi

Giữ Calico; bỏ Istio/Kiali và addon Prometheus mesh. UC04 giữ PostgreSQL/PVC; UC05 dùng sidecar ghi nhận truy cập Bookinfo và CronJob báo cáo. [Báo cáo và ôn bảo vệ](tv3-bao-cao.md), [bàn giao](tv3-handover.md), [kết quả](evidence/TV3-status.md). UC05 đã được triển khai và kiểm chứng trên cloud, gồm hồi quy UC01–UC03; chờ xác nhận cá nhân và ký chéo độc lập. Các bước dưới dùng để tái hiện.

## Kiểm tra laptop

PowerShell tại root repo:

```powershell
$Python = '.\.cache\gcloud-592.0.0\google-cloud-sdk\platform\bundledpython\python.exe'
& $Python scripts/check-tv3-local.py
& $Python scripts/prepare-bookinfo.py --check
```

Máy khác dùng Python >=3.10. Không dùng alias Microsoft Store. Checker offline không thay nghiệm thu cloud.

## Chuyển cụm đã có Istio

Đồng bộ source đã review lên thư mục riêng trên cp-01. Cụm có ba node Ready, không ai đang chạy HPA/rollout. Dùng kubeconfig tại VM; không chép admin.conf xuống laptop:

```bash
export KUBECONFIG=/etc/kubernetes/admin.conf
bash scripts/11-migrate-calico-only.sh --apply
```

Nếu tài khoản thường không đọc được admin.conf, chạy bằng sudo -n env KUBECONFIG=/etc/kubernetes/admin.conf. Script kiểm đúng cluster, người sở hữu NodePort, namespace mesh lạ và thí nghiệm HPA. Snapshot mode 0700 nằm trong .cache/calico-only-backup.*. Nó tắt injection, tạo lại Pod không proxy, kiểm ClusterIP rồi chuyển NodePort 30080 sang productpage. Chỉ sau khi cả hai worker trả website đúng mới gỡ Helm/namespace/CRD Istio.

Nếu script dừng, đọc đúng log và snapshot tại bước lỗi. Trước khi gỡ control plane, có thể phục hồi namespace/Deployment và Service gateway/productpage theo snapshot; phải nhả NodePort hiện tại trước khi gắn lại cổng cũ. Không xóa PVC/namespace DB hoặc cài lại CNI để chữa lỗi web. Sau khi gỡ mesh, ưu tiên sửa đường Service trực tiếp theo thiết kế mới.

## Dựng mới và dữ liệu

Sau bootstrap Calico/Rancher và script 10 cài metrics-server/local-path:

```bash
GEN=$(python3 scripts/prepare-bookinfo.py)
kubectl apply -f "$GEN/namespace-baseline.json"
kubectl apply -f "$GEN/workloads.json"
for name in details-v1 ratings-v1 reviews-v2 productpage-v1; do
  kubectl -n bookinfo rollout status deployment/$name --timeout=300s
done
kubectl -n bookinfo get pods -o json | python3 scripts/check-bookinfo-pods.py --baseline
kubectl apply -f usecases/uc04-postgres-statefulset.yaml
kubectl -n shop-db rollout status statefulset/postgres --timeout=300s
kubectl -n shop-db exec postgres-0 -- psql -X -v ON_ERROR_STOP=1 -U shop -d shop -c "CREATE TABLE IF NOT EXISTS sales(id serial primary key, item text, amount numeric, created_at timestamptz default now());"
kubectl -n shop-db exec postgres-0 -- psql -X -v ON_ERROR_STOP=1 -U shop -d shop -c "INSERT INTO sales(item,amount) SELECT 'initial-book',120000 WHERE NOT EXISTS (SELECT 1 FROM sales WHERE item='initial-book');"
```

Không apply lại replica trong lúc demo. Với DB có sẵn, không apply Secret mẫu để đổi mật khẩu. Không chuyển PostgreSQL sang node khác chỉ để khớp tên thành viên vì local-path gắn với node lưu dữ liệu.

## Thử Calico Ingress Gateway cho Bookinfo

Hai manifest đã được chuẩn bị trên máy. Khi có phiên thử cụm, dùng source ở root repo, với Calico đã cài qua Tigera Operator và Service `productpage` trong namespace `bookinfo` đã có endpoint. Gateway dùng HTTP qua `ClusterIP`, truy cập từ laptop bằng tunnel. NodePort `30080` vẫn dùng được song song.

Trên cp-01, kiểm tra `kubectl get gatewayapi.operator.tigera.io default --ignore-not-found -o yaml`. Nếu đã có cấu hình, đối chiếu `spec.gatewayClasses` và giữ các lớp hiện có khi thêm `nt132-bookinfo`. Với cụm chưa bật Gateway API, chạy:

```bash
kubectl apply -f cluster/calico/gateway-api.yaml
for crd in envoyproxies.gateway.envoyproxy.io gateways.gateway.networking.k8s.io httproutes.gateway.networking.k8s.io; do
  kubectl wait --for=create "crd/$crd" --timeout=180s && \
    kubectl wait --for=condition=Established "crd/$crd" --timeout=120s || break
done
```

Sau khi cả ba CRD có `Established=True`, áp manifest Bookinfo. Operator cần đọc `EnvoyProxy` trong manifest này để tạo lớp `nt132-bookinfo`.

```bash
kubectl apply -f apps/bookinfo/calico-gateway.yaml
kubectl wait --for=create gatewayclass/nt132-bookinfo --timeout=300s
kubectl wait --for=condition=Accepted=True gatewayclass/nt132-bookinfo --timeout=300s
kubectl -n bookinfo wait --for=condition=Programmed=True gateway/bookinfo --timeout=300s
kubectl -n bookinfo describe httproute bookinfo
```

Kiểm tra route có `Accepted=True` và `ResolvedRefs=True` cho Gateway `bookinfo`. Tìm Service Envoy để mở port-forward trên cp-01:

```bash
kubectl -n bookinfo get svc -l gateway.envoyproxy.io/owning-gateway-namespace=bookinfo,gateway.envoyproxy.io/owning-gateway-name=bookinfo
# Thay TEN_SERVICE_ENVOY bằng tên Service ClusterIP vừa tìm được.
kubectl -n bookinfo port-forward --address=127.0.0.1 svc/TEN_SERVICE_ENVOY 8081:80
```

Mở tunnel SSH qua IAP với `-L 8081:127.0.0.1:8081` như [hướng dẫn mở tunnel](bat-tat-lab.md), rồi vào `http://localhost:8081/productpage`. Kiểm tra trang hiển thị đánh giá và tải được CSS. Route chuyển vào Service `productpage:9080`, qua sidecar `9081` khi UC05 bật.

Khi UC05 đã bật, dùng terminal khác trên cp-01 để gửi một lượt qua gateway và đối chiếu báo cáo:

```bash
run="gateway-$(date +%s)"
day="$(TZ=Asia/Ho_Chi_Minh date +%F)"
curl -fsS -o /dev/null -w '%{http_code}\n' -H "X-NT132-Test-Run: $run" http://127.0.0.1:8081/productpage
kubectl -n bookinfo exec deploy/access-log-store -- env REPORT_DATE="$day" REPORT_RUN_ID="$run" python3 /opt/uc05/access_log.py report
```

Kỳ vọng HTTP `200` và `successful_requests: 1`. Nếu receiver chưa nhận đợt log, đọc lại báo cáo sau vài giây.

## UC05 — Bật sidecar trên Bookinfo đã có

### Nếu cụm đang dùng proxy bookinfo-visits

Nhánh bookinfo-visit-report có thể đã đổi selector Service productpage sang app=bookinfo-visits,
thêm proxy riêng và ghi public.bookinfo_page_views vào PostgreSQL. Đây là cách triển khai khác;
không chỉ đổi targetPort sang 9081 khi selector vẫn trỏ proxy cũ. Cần thống nhất với nhóm trước khi đổi.

Khi đã chọn sidecar, lưu Service, Deployment productpage/bookinfo-visits, ConfigMap mà proxy tham chiếu,
HPA và CronJob cũ vào thư mục backup riêng có quyền 0700 trên cp-01. Giữ bản backup trên đĩa và tải
bằng chứng về laptop. Không xuất Secret vận hành vào Git. Ghi nhận dữ liệu sales và bookinfo_page_views
trước khi đổi để so sánh sau; không xóa bảng, role, Secret hoặc PVC cũ.

Tạm lưu/dừng HPA trong buổi kiểm chứng có kiểm soát. Sau khi sidecar Ready, đổi selector Service
thành app=productpage cùng targetPort 9081. Chỉ khi cả hai worker trả website đúng mới scale proxy
bookinfo-visits về 0, giữ Deployment/ConfigMap để rollback. Sau kiểm thử, phục hồi chính sách HPA
ban đầu, đổi metric CPU sang ContainerResource cho container productpage và giữ các giới hạn/target
cũ. Tạm dừng CronJob doanh thu/lượt truy cập cũ khi daily-access-report đã hoạt động.

Rollback dùng đúng snapshot Service (selector và ports), template/image/replica productpage, số replica
proxy và HPA/CronJob cũ. Bật lại proxy cũ, đợi Ready rồi mới đổi đường web về; sau đó phục hồi template
ứng dụng và các chính sách từ snapshot. Giữ dữ liệu log mới và
dữ liệu PostgreSQL cũ. Không chạy đồng thời hai bộ báo cáo như thể cùng một nguồn số liệu.

Phiên chuyển đổi đã lưu snapshot trên cp-01 tại /var/backups/nt132-uc05/20261221T182044Z (0700).
Proxy cũ đang 0 replica; dữ liệu PostgreSQL và các cấu hình cũ vẫn được giữ. Không chạy installer
bookinfo-visits từ nhánh cũ lên cụm đã chuyển đổi, vì nó sẽ đổi đường web về mô hình proxy riêng.

### Cài receiver và thêm sidecar

Thực hiện trong phiên cloud được thống nhất; Kubernetes >=1.33 (cụm lab dùng 1.35), namespace bookinfo,
local-path và Bookinfo phải sẵn sàng. Không có thí nghiệm rollout/HPA đang chạy. Source mới phải có
`apps/bookinfo/access_log.py`. Các lệnh dưới không tạo hay sửa bảng PostgreSQL của UC04.

```bash
GEN=$(python3 scripts/prepare-bookinfo.py --with-access-log)
kubectl apply -f "$GEN/access-log-configmap.json"
kubectl apply -f usecases/uc05-cronjob.yaml
# Nạp lại code nếu receiver đã được triển khai từ phiên trước.
kubectl -n bookinfo rollout restart deployment/access-log-store
kubectl -n bookinfo rollout status deployment/access-log-store --timeout=300s
kubectl -n bookinfo patch deployment productpage-v1 --type=strategic --patch-file "$GEN/access-log-patch.json"
kubectl -n bookinfo rollout status deployment/productpage-v1 --timeout=300s
# Chỉ chuyển cổng Service sau khi tất cả Pod ứng dụng đã có sidecar sẵn sàng.
kubectl -n bookinfo patch service productpage --type=strategic -p '{"spec":{"selector":{"app":"productpage"},"ports":[{"port":9080,"targetPort":9081}]}}'
kubectl -n bookinfo get service productpage
kubectl -n bookinfo get pvc access-log-data
kubectl -n bookinfo get pods -o json | python3 scripts/check-bookinfo-pods.py --baseline
```

Patch chỉ thêm sidecar/volume/annotation, giữ image và số replica hiện tại của ứng dụng. Không apply
lại toàn bộ workloads.json lên cụm đang chạy thí nghiệm. Nếu dựng Bookinfo mới hoàn toàn, bản
`workloads.json` sinh với `--with-access-log` đã có sidecar/targetPort; apply ConfigMap và manifest UC05
trước khi apply workload. Manifest UC05 hiện dùng namespace bookinfo cố định.

Nếu còn CronJob doanh thu cũ, tạm dừng nó, giữ tài nguyên và bằng chứng lịch sử:

```bash
for OLD_REPORT in daily-sales-report daily-bookinfo-visits; do
  if kubectl -n shop-db get cronjob "$OLD_REPORT" >/dev/null 2>&1; then
    kubectl -n shop-db patch cronjob "$OLD_REPORT" --type=merge -p '{"spec":{"suspend":true}}'
  fi
done
```

Luồng truy cập: NodePort 30080 → Service 9080 → sidecar 9081 → productpage 9080. Chỉ đếm yêu cầu
`GET /productpage`; không đếm health check, static, người dùng duy nhất, truy cập thẳng Pod port 9080,
hay lưu cookie/query/IP. Sidecar không phải Istio: đó là init container `access-logger` với
`restartPolicy: Always`, khởi động trước và dừng sau container ứng dụng. HPA UC03 đo riêng CPU
container productpage qua `ContainerResource`; khi bật lại HPA phải apply manifest UC03 mới.

Sidecar chuyển từng đợt sự kiện tới receiver nội bộ. Receiver lưu SQLite trên PVC access-log-data,
gom các replica của productpage, chống đếm trùng theo event ID. Không gắn một PVC local-path vào
tất cả replica ứng dụng. Bộ đệm chưa gửi nằm trong emptyDir của từng Pod; nếu receiver ngừng lâu
và Pod bị xóa/VM hỏng trước khi gửi xong thì có thể mất các sự kiện đó. PVC receiver cũng phụ thuộc
node/ổ đĩa, chưa có HA, backup hay dọn log tự động. Theo dõi dung lượng PVC trong phiên lab.

CronJob daily-access-report chạy 01:00 Asia/Ho_Chi_Minh; mặc định lấy ngày hôm trước, in JSON ra log
với total_requests, successful_requests (HTTP 2xx/3xx), client_errors (4xx), server_errors (5xx), per_pod.
Ngày không có sự kiện cho kết quả 0. Các lượt tạo báo cáo không ghi thêm sự kiện nên chạy lại không
nhân đôi số liệu. Nếu cluster tắt qua giờ chạy, deadline 1 giờ không đảm bảo chạy bù mọi ngày;
có thể đặt REPORT_DATE=YYYY-MM-DD cho một Job riêng khi dữ liệu ngày đó còn trong receiver.
Lịch sử PostgreSQL của proxy cũ được giữ riêng, không nhập/trộn tự động vào báo cáo sidecar mới.

```bash
curl -fsS http://10.20.0.11:30080/productpage >/dev/null
kubectl -n bookinfo create job --from=cronjob/daily-access-report access-report-manual-001
kubectl -n bookinfo wait --for=condition=complete job/access-report-manual-001 --timeout=150s
kubectl -n bookinfo logs job/access-report-manual-001
```

Job trên báo cáo ngày hôm trước; yêu cầu curl vừa tạo thuộc hôm nay. Muốn đối chiếu ngay với truy cập
vừa tạo, dùng SC01/CJ01 trong bộ kiểm chứng dưới: Job thử đặt REPORT_DATE theo hôm nay và có nhãn
lượt kiểm tra riêng. Không thay ngày của CronJob gốc chỉ để có số liệu khác 0 khi demo.

Nếu cần trở về đường web cũ, patch targetPort của Service thành 9080 trước; giữ PVC log. Các lệnh
rollout/rollback UC01 phải dùng revision đã có sidecar nếu Service vẫn trỏ 9081. Không chạy lại script
migration Istio để bật UC05: migration cũ đưa Service về targetPort 9080 và sẽ bỏ qua logger.

## Kiểm chứng và dọn

```bash
python3 scripts/verify-tv3-usecases.py --output .generated/tv3-uc04-uc05-LUOT_MOI
```

Output phải chưa tồn tại; bảng sales UC04 có ít nhất một dòng và UC05 đã triển khai theo phần trên.
ST01/ST02 so sánh Pod UID, PVC/PV và fingerprint dữ liệu PostgreSQL. SC01 gửi 5 yêu cầu thật tới
productpage và 2 health check, kiểm receiver chỉ đếm 5. CJ01 tạo Job báo cáo hôm nay với nhãn lượt
kiểm tra để đối chiếu chính xác 5 yêu cầu. CJ02 dùng CronJob tên riêng mỗi phút, đợi controller tạo
Job, kiểm owner UID/scheduled timestamp và báo cáo ngày hôm trước. CJ03 dùng receiver URL lỗi,
Job phải Failed, không in hoàn tất. Lọc ngày quanh 00:00 Việt Nam và gửi lại không đếm trùng được
kiểm thử bằng fixtures trên laptop; không dùng fixtures đó làm bằng chứng truy cập thật trên cloud.

Giữ result.json, storage.json, sidecar-http.json và log thật. Bộ chạy chỉ xóa Job/CronJob thử có đúng
UID/nhãn của lượt, kiểm PostgreSQL không đổi, giữ PVC/CronJob gốc. Sự kiện truy cập thật của lượt
thử được giữ trong log, có run_id để phân biệt. Dọn Job access-report-manual-001 riêng nếu đã tạo
bằng ví dụ thủ công. Không xóa PVC khi kết thúc lab. Không tự ký thay TV1/TV2 hoặc chủ tài khoản.

## Website và kết thúc

Trong VPC: http://10.20.0.11:30080/productpage và http://10.20.0.12:30080/productpage. Laptop mở bash scripts/09-port-forward.sh app trên cp-01 rồi tunnel 8080; xem http://localhost:8080/productpage. LB tùy chọn vẫn dùng TCP 30080, không cần đổi frontend chỉ vì bỏ gateway.

Tải bằng chứng, chờ hết rollout/Job thử, dừng worker rồi control plane và xác nhận đủ ba VM TERMINATED theo [bat-tat-lab](bat-tat-lab.md). Không xóa namespace shop-db hoặc PVC để nghỉ lab.

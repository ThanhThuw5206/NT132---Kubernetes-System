# TV3 — UC04/UC05 trên kiến trúc Calico

## Phạm vi

Giữ Calico; bỏ Istio/Kiali và addon Prometheus mesh. TV3 phụ trách StatefulSet/PVC và CronJob. [Báo cáo và ôn bảo vệ](tv3-bao-cao.md), [bàn giao](tv3-handover.md), [kết quả](evidence/TV3-status.md). Không làm slide trong đợt này.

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
kubectl apply -f usecases/uc05-cronjob.yaml
```

Không apply lại replica trong lúc demo. Với DB có sẵn, không apply Secret mẫu để đổi mật khẩu. Không chuyển PostgreSQL sang node khác chỉ để khớp tên thành viên vì local-path gắn với node lưu dữ liệu.

## Kiểm chứng và dọn

```bash
python3 scripts/verify-tv3-usecases.py --output .generated/tv3-uc04-uc05-LUOT_MOI
```

Output phải chưa tồn tại; bảng sales có ít nhất một dòng. ST01/ST02 so sánh Pod UID, PVC/PV và fingerprint dữ liệu. CJ01 kiểm báo cáo đúng ngày hôm trước theo giờ Việt Nam; CJ02 dùng CronJob tên riêng mỗi phút, đợi controller tạo Job và kiểm owner UID/scheduled timestamp; CJ03 xác minh lỗi DB làm Job Failed. Job Failed của đối chứng là kỳ vọng.

Giữ result.json, storage.json và log thật. Bộ chạy xóa đúng dữ liệu/tài nguyên có nhãn lượt riêng, kiểm fingerprint trở lại ban đầu, giữ DB/PVC và CronJob gốc. Không tự ký thay TV1/TV2 hoặc chủ tài khoản.

## Website và kết thúc

Trong VPC: http://10.20.0.11:30080/productpage và http://10.20.0.12:30080/productpage. Laptop mở bash scripts/09-port-forward.sh app trên cp-01 rồi tunnel 8080; xem http://localhost:8080/productpage. LB tùy chọn vẫn dùng TCP 30080, không cần đổi frontend chỉ vì bỏ gateway.

Tải bằng chứng, chờ hết rollout/Job thử, dừng worker rồi control plane và xác nhận đủ ba VM TERMINATED theo [bat-tat-lab](bat-tat-lab.md). Không xóa namespace shop-db hoặc PVC để nghỉ lab.

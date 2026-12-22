# Runbook vận hành — 5 UC chức năng lõi Kubernetes

**Kiến trúc Calico, không Istio.** Chuyển cụm cũ theo [runbook TV3](tv3-runbook.md). UC05 sidecar báo cáo truy cập ngày hôm trước và thoát lỗi khi receiver không dùng được. Chạy scripts/verify-tv3-usecases.py để kiểm HTTP thật, lịch tự động và ca lỗi đối chứng.

> Runbook thao tác **chính thức** cho định hướng hiện tại (rolling update, self-healing, HPA, StatefulSet/PVC, CronJob).
> - Manifest: [../usecases/](../usecases/) · Sơ đồ: [../usecases/diagrams/](../usecases/diagrams/)
> - Đặc tả use case & kịch bản demo bản đầy đủ: nhóm giữ riêng ngoài repo.
> - Runbook mesh/security cũ (tv2-runbook, tv3-runbook…) là **lịch sử**, không dùng cho nghiệm thu nữa.

Mọi lệnh chạy trên `cp-01` với alias:
```bash
alias k='sudo kubectl --kubeconfig=/etc/kubernetes/admin.conf'
```

---

## 1. Phân công

| Thành viên | Máy | Phụ trách |
|---|---|---|
| **TV1** | cp-01 | Hạ tầng, Rancher. **Điều kiện nền:** cài metrics-server (UC03) + StorageClass `local-path` (UC04). Chạy đối chứng độc lập. |
| **TV2** | wk-01 | **UC01** rolling update/rollback · **UC02** self-healing · **UC03** HPA + load-generator (cả 3 trên `productpage`). |
| **TV3** | wk-02 | **UC04** PostgreSQL StatefulSet/PVC · **UC05** CronJob. |

Thứ tự: hạ tầng → cụm Ready → UC01 → UC02 → (metrics-server) UC03 → (local-path) UC04 → UC05.

---

## 2. Điều kiện nền (TV1 làm một lần)

### 2.1. Đồng bộ manifest lên cụm
```bash
cd ~/NT132---Kubernetes-System && git pull     # hoặc scp thư mục repo/usecases/
ls usecases/
```

### 2.2. metrics-server (cho UC03)
```bash
bash scripts/10-install-usecase-prerequisites.sh
```
Script cài metrics-server v0.9.1 với `--kubelet-insecure-tls`, ghim trên cp-01 và thêm toleration control plane; đồng thời cài `local-path` v0.0.30. Chạy sau khi ba node Ready và Terraform firewall đã áp dụng. **Verify:** `k top nodes` và `k -n bookinfo top pods` ra số CPU/memory (không lỗi).

### 2.3. StorageClass local-path (cho UC04)
```bash
k get storageclass local-path
```
**Verify:** `k get sc` thấy `local-path`; provisioner `local-path-storage` Available. Nếu dùng cluster cũ, chạy lại script ở §2.2 (kubectl apply là lặp lại được).

---

## 3. UC01 — Rolling update + rollback (TV2)

| Bước | Lệnh | Kỳ vọng |
|---|---|---|
| Apply strategy | `k -n bookinfo patch deploy productpage-v1 --patch-file usecases/uc01-rolling-update-patch.yaml` | 3 Pod Running |
| Cập nhật | `k -n bookinfo set image deploy/productpage-v1 productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:1.20.2` | Pod thay từng cái |
| Theo dõi | `k -n bookinfo rollout status deploy/productpage-v1` | `successfully rolled out`; web `/productpage` không lỗi |
| Lịch sử | `k -n bookinfo rollout history deploy/productpage-v1` | nhiều revision |
| **Rollback** | `k -n bookinfo set image ...:khong-ton-tai` → `k -n bookinfo rollout undo deploy/productpage-v1` | Pod mới `ImagePullBackOff` nhưng dịch vụ KHÔNG tụt; undo về bản chạy |
| **Dọn** | `k -n bookinfo set image deploy/productpage-v1 productpage=...:1.20.3` ; `k -n bookinfo scale deploy/productpage-v1 --replicas=1` | về trạng thái gốc |

---

## 4. UC02 — Self-healing (TV2)

| Bước | Lệnh | Kỳ vọng |
|---|---|---|
| Baseline | `k -n bookinfo get pods -l app=productpage` | `RESTARTS = 0` |
| Liveness → restart | `POD=$(k -n bookinfo get pod -l app=productpage -o jsonpath='{.items[0].metadata.name}')` ; `k -n bookinfo exec "$POD" -c productpage -- kill 1` | `RESTARTS` +1, Pod cùng tên |
| ReplicaSet bù | `k -n bookinfo delete pod "$POD"` | Pod mới (UID khác) tự tạo, `READY` đủ |

Không cần dọn (cụm tự về trạng thái đủ replicas).

---

## 5. UC03 — HPA autoscaling (TV2)

| Bước | Lệnh | Kỳ vọng |
|---|---|---|
| Apply HPA | `k -n bookinfo apply -f usecases/uc03-hpa.yaml` | `k -n bookinfo get hpa productpage` → `TARGETS <x>%/50%`, `REPLICAS 1` |
| Bật tải | `k -n bookinfo apply -f usecases/uc03-load-generator.yaml` ; (mạnh hơn) `k -n bookinfo scale deploy/load-generator --replicas=6` | `TARGETS` vượt 50%, `REPLICAS` tăng (2,3,…) |
| Tắt tải | `k -n bookinfo delete -f usecases/uc03-load-generator.yaml` | sau ~2 phút `REPLICAS` về 1 |
| **Dọn** | `k -n bookinfo delete -f usecases/uc03-hpa.yaml` | — |

---

## 6. UC04 — StatefulSet + PVC (TV3)

| Bước | Lệnh | Kỳ vọng |
|---|---|---|
| Deploy | `k apply -f usecases/uc04-postgres-statefulset.yaml` ; `k -n shop-db rollout status statefulset/postgres` | `postgres-0` Running; PVC `data-postgres-0` = `Bound` |
| Seed | `k -n shop-db exec -it postgres-0 -- psql -U shop -d shop -c "CREATE TABLE IF NOT EXISTS sales(id serial primary key, item text, amount numeric, created_at timestamptz default now());"` ; `... -c "INSERT INTO sales(item,amount) VALUES ('book',120000),('pen',15000),('bag',300000);"` | 3 dòng |
| **Chứng minh** | `k -n shop-db delete pod postgres-0` ; `k -n shop-db rollout status statefulset/postgres` ; `k -n shop-db exec -it postgres-0 -- psql -U shop -d shop -c "SELECT count(*) FROM sales;"` | PVC vẫn `Bound`; `count = 3` (không mất) |

---

## 7. UC05 — Sidecar và CronJob báo cáo truy cập (TV3)

| Bước | Lệnh | Kỳ vọng |
|---|---|---|
| Chuẩn bị | Theo phần UC05 của [runbook TV3](tv3-runbook.md): ConfigMap, receiver/PVC, sidecar, sau đó targetPort 9081 | Web hoạt động, sidecar Ready, PVC Bound |
| Chạy thử | `k -n bookinfo create job --from=cronjob/daily-access-report access-report-manual-001` ; `k -n bookinfo wait --for=condition=complete job/access-report-manual-001 --timeout=150s` | Job Complete |
| Xem báo cáo | `k -n bookinfo logs job/access-report-manual-001` | JSON ngày hôm trước và total_requests; không phải doanh thu |
| Kiểm chứng | `python3 scripts/verify-tv3-usecases.py --output .generated/tv3-LUOT_MOI` | ST01/ST02, SC01, CJ01–CJ03; giữ output thật |
| **Dọn** | `k -n bookinfo delete job access-report-manual-001 --ignore-not-found` | Giữ PVC, receiver và CronJob gốc |

Job mặc định báo cáo hôm qua nên không cộng truy cập vừa tạo hôm nay. Bộ kiểm chứng dùng Job riêng
với REPORT_DATE hôm nay để đối chiếu 5 HTTP thật. UC05 sidecar đã chạy đạt trên cloud, xem
[bằng chứng](evidence/TV3-UC05-cronjob.md); bằng chứng doanh thu cũ chỉ là lịch sử. HPA UC03 dùng ContainerResource đo riêng container productpage.

---

## 8. Dọn dẹp & tắt VM
```bash
k -n bookinfo delete -f usecases/uc03-hpa.yaml --ignore-not-found
k -n bookinfo delete -f usecases/uc03-load-generator.yaml --ignore-not-found
k -n bookinfo scale deploy/productpage-v1 --replicas=1
k -n bookinfo delete job access-report-manual-001 --ignore-not-found
# k delete namespace shop-db      # CHỈ khi muốn xóa cả dữ liệu PostgreSQL
# Tắt VM (Cloud Shell):
gcloud compute instances stop wk-01 wk-02 cp-01 --project=nt132-kubernetes-513805 --zone=asia-southeast1-a
```

---

## 9. Troubleshooting
| Triệu chứng | Nguyên nhân / xử lý |
|---|---|
| `kubectl ... localhost:8080 refused` | Dùng alias `k` (kubeconfig admin). |
| HPA `TARGETS = <unknown>/50%` | metrics-server chưa chạy / thiếu `--kubelet-insecure-tls` (mục 2.2). |
| `rollout status` treo ở bản lỗi | Đúng thiết kế (`maxUnavailable: 0`) → `rollout undo`. |
| PVC `Pending` | Chưa có StorageClass → mục 2.3. |
| CronJob không tạo Job | Sai `schedule`/`timeZone` (cụm 1.35 hỗ trợ `timeZone`). |
| Job UC05 lỗi kết nối receiver | Kiểm access-log-store Ready, PVC Bound, ConfigMap/code và Service nội bộ; UC05 mới không dùng postgres-secret. |
| `kill 1` không restart | Thử `-- sh -c 'kill -9 1'` hoặc xóa Pod để minh họa ReplicaSet. |

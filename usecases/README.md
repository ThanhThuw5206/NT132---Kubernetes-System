# UC chứng minh chức năng lõi của Kubernetes — manifest

Bộ manifest cho 5 use case **test chức năng của Kubernetes** (không phải của service mesh).
App nền vẫn là **Bookinfo** (`productpage`) cho UC01–UC03; UC04–UC05 thêm **PostgreSQL** +
**CronJob** trong namespace riêng `shop-db` (tắt Istio injection vì đây là UC lõi K8s).

| UC | Chức năng Kubernetes | Đối tượng K8s | File |
|---|---|---|---|
| UC01 | Rolling update không gián đoạn + rollback | Deployment (strategy RollingUpdate) | [uc01-rolling-update-patch.yaml](uc01-rolling-update-patch.yaml) |
| UC02 | Tự phục hồi (restart container lỗi, tạo lại Pod bị xóa) | Deployment, ReplicaSet, livenessProbe | *(dùng productpage sẵn có — không cần manifest riêng)* |
| UC03 | Tự co giãn theo tải | HorizontalPodAutoscaler, metrics-server | [uc03-hpa.yaml](uc03-hpa.yaml) · [uc03-load-generator.yaml](uc03-load-generator.yaml) |
| UC04 | Giữ dữ liệu khi Pod tạo lại | StatefulSet, PVC/PV, StorageClass, Headless Service | [uc04-postgres-statefulset.yaml](uc04-postgres-statefulset.yaml) |
| UC05 | Chạy tác vụ theo lịch | CronJob → Job | [uc05-cronjob.yaml](uc05-cronjob.yaml) |

Hướng dẫn thao tác từng bước (trên cụm 3 VM Google Cloud, qua `kubectl`/Rancher):
xem **[../docs/runbook-k8s-usecases.md](../docs/runbook-k8s-usecases.md)** (runbook thao tác từng UC).
Đặc tả use case & kịch bản demo bản đầy đủ nhóm giữ riêng ngoài repo.

> Các file này **không** đụng tới cấu hình mesh/security cũ (Istio, NetworkPolicy,
> AuthorizationPolicy vẫn còn trong cụm nhưng không phải trọng tâm của 5 UC này).

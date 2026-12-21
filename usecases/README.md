# UC chứng minh chức năng lõi của Kubernetes — manifest

Bộ manifest cho 5 use case **test chức năng của Kubernetes** (không phải của service mesh).
App nền vẫn là **Bookinfo** (`productpage`) cho UC01–UC03; UC04–UC05 thêm **PostgreSQL** +
**CronJob** trong namespace riêng `shop-db` (tắt Istio injection vì đây là UC lõi K8s).

| UC | Chức năng Kubernetes | Đối tượng K8s | File |
|---|---|---|---|
| UC01 | Rolling update không gián đoạn + rollback | Deployment (strategy RollingUpdate) | [uc01-rolling-update-patch.yaml](uc01-rolling-update-patch.yaml) |
| UC02 | Tự phục hồi (restart container lỗi, tạo lại Pod bị xóa) | Deployment, ReplicaSet, livenessProbe | *(dùng productpage sẵn có — không cần manifest riêng)* |
| UC03 | Tự co giãn theo tải | HorizontalPodAutoscaler, metrics-server | [uc03-hpa.yaml](uc03-hpa.yaml) · [uc03-load-generator.yaml](uc03-load-generator.yaml) |
| UC04 | Giữ lượt truy cập Bookinfo khi Pod PostgreSQL tạo lại | StatefulSet, PVC/PV, StorageClass, Headless Service | [uc04-postgres-statefulset.yaml](uc04-postgres-statefulset.yaml) |
| UC05 | Báo cáo lượt mở trang Bookinfo ngày hôm trước | Bộ ghi HTTP → PostgreSQL, CronJob → Job | [bookinfo-visits/](bookinfo-visits/) · [uc05-cronjob.yaml](uc05-cronjob.yaml) |

Hướng dẫn thao tác từng bước (trên cụm 3 VM Google Cloud, qua `kubectl`/Rancher):
xem **[../docs/runbook-k8s-usecases.md](../docs/runbook-k8s-usecases.md)** (runbook thao tác từng UC).
Đặc tả use case & kịch bản demo bản đầy đủ nhóm giữ riêng ngoài repo.


Kiến trúc dùng Calico, Service NodePort 30080 và PostgreSQL nội bộ. [Script cài UC05](../scripts/install-bookinfo-visits.py) cấu hình đường ghi lượt truy cập trên NodePort hiện có. metrics-server và local-path vẫn cần cho UC03/UC04.

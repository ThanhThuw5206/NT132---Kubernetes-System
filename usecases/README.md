# UC chứng minh chức năng lõi của Kubernetes — manifest

Bộ manifest cho 5 use case **test chức năng của Kubernetes** (không phải của service mesh).
App nền là **Bookinfo** (`productpage`) cho UC01–UC03 và log truy cập UC05.
UC04 dùng **PostgreSQL** trong `shop-db`; UC05 dùng sidecar, receiver/PVC và CronJob trong `bookinfo`.

| UC | Chức năng Kubernetes | Đối tượng K8s | File |
|---|---|---|---|
| UC01 | Rolling update không gián đoạn + rollback | Deployment (strategy RollingUpdate) | [uc01-rolling-update-patch.yaml](uc01-rolling-update-patch.yaml) |
| UC02 | Tự phục hồi (restart container lỗi, tạo lại Pod bị xóa) | Deployment, ReplicaSet, livenessProbe | *(dùng productpage sẵn có — không cần manifest riêng)* |
| UC03 | Tự co giãn theo tải | HorizontalPodAutoscaler, metrics-server | [uc03-hpa.yaml](uc03-hpa.yaml) · [uc03-load-generator.yaml](uc03-load-generator.yaml) |
| UC04 | Giữ dữ liệu khi Pod tạo lại | StatefulSet, PVC/PV, StorageClass, Headless Service | [uc04-postgres-statefulset.yaml](uc04-postgres-statefulset.yaml) |
| UC05 | Ghi nhận và báo cáo truy cập theo lịch | Sidecar → receiver/PVC; CronJob → Job | [uc05-cronjob.yaml](uc05-cronjob.yaml) |

Hướng dẫn thao tác từng bước (trên cụm 3 VM Google Cloud, qua `kubectl`/Rancher):
xem **[../docs/runbook-k8s-usecases.md](../docs/runbook-k8s-usecases.md)** (runbook thao tác từng UC).
Đặc tả use case & kịch bản demo bản đầy đủ nhóm giữ riêng ngoài repo.


Giữ Calico, bỏ Istio. UC05 bật bằng `python3 scripts/prepare-bookinfo.py --with-access-log` theo runbook TV3;
NodePort 30080 → Service 9080 → sidecar 9081 → ứng dụng 9080. Sidecar là init container có
`restartPolicy: Always`, không phải proxy Istio. Báo cáo đếm yêu cầu `GET /productpage`, không đếm
người dùng duy nhất. CronJob chạy 01:00 giờ Việt Nam, báo cáo ngày hôm trước. Bằng chứng doanh thu
tháng 12 là của phiên bản UC05 cũ; bản sidecar có [bằng chứng cloud riêng](../docs/evidence/TV3-UC05-cronjob.md).

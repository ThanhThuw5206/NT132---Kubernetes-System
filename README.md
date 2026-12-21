# NT132 · Kubernetes System

Cụm kubeadm ba VM Compute Engine, mạng Calico, quản trị Rancher. **Giữ Calico, bỏ Istio.** Năm use case kiểm chứng chức năng lõi Kubernetes; slide không được sửa trong đợt TV3 này.

| Use case | Chức năng | Phụ trách |
|---|---|---|
| UC01 | Rolling update và rollback | TV2 |
| UC02 | Restart container, tạo lại Pod | TV2 |
| UC03 | HPA theo CPU, metrics-server | TV2 |
| UC04 | PostgreSQL StatefulSet, PVC/PV, local-path | TV3 |
| UC05 | Sidecar thu log; CronJob báo cáo truy cập ngày hôm trước | TV3 |

## Tài liệu và trạng thái

- [Triển khai từ đầu](docs/deploy-cloud.md), [bật/tắt VM và Rancher](docs/bat-tat-lab.md).
- [Runbook 5 UC](docs/runbook-k8s-usecases.md), [việc còn lại và ký nhận](docs/viec-con-lai.md).
- TV3: [runbook](docs/tv3-runbook.md), [báo cáo/ôn bảo vệ](docs/tv3-bao-cao.md), [bàn giao](docs/tv3-handover.md), [bằng chứng](docs/evidence/TV3-status.md).
- TV2: [runbook](docs/tv2-runbook.md), [bằng chứng](docs/evidence/TV2-status.md).
- [Ứng dụng Bookinfo](apps/bookinfo/README.md), [manifest 5 UC](usecases/README.md), [sơ đồ](usecases/diagrams/README.md).

## Kiến trúc và source

productpage dùng NodePort 30080, Service port 9080, externalTrafficPolicy Cluster. Khi bật UC05, targetPort là 9081 của sidecar ghi log, chuyển tiếp tới ứng dụng 9080; baseline chưa bật UC05 vẫn target 9080. Cloud LB tùy chọn tiếp tục TCP 30080 đến hai worker. Rancher dùng Traefik/CA/hostname riêng qua tunnel. PostgreSQL UC04 nằm trong shop-db; sidecar/receiver/PVC/CronJob UC05 nằm trong bookinfo. Không có Istio. HPA đo riêng CPU container productpage; local-path cấp PVC cho UC04 và nơi lưu log UC05.

Source Bookinfo upstream được ghim release/hash/license trong apps/bookinfo/source-lock.json. ISTIO_VERSION và tên registry.istio.io chỉ ghi nguồn gốc mẫu ứng dụng, không yêu cầu cài service mesh. scripts/prepare-bookinfo.py xác minh hash rồi sinh workload không proxy; xem runbook trước khi apply lên cụm đang có.

UC05 sidecar đã được triển khai và kiểm chứng cloud, gồm hồi quy UC01–UC03; xem [kết quả TV3](docs/evidence/TV3-status.md) và [runbook](docs/tv3-runbook.md). Dữ liệu/cấu hình proxy cũ được giữ để rollback. Kết quả doanh thu cũ là lịch sử, không thay bằng chứng truy cập mới.

scripts/11-migrate-calico-only.sh chuyển cụm đã cài mesh, lưu snapshot và kiểm đường web trước khi gỡ. scripts/05-install-istio.sh và 07-install-observability.sh đã vô hiệu hóa. Những cấu hình mesh/observability còn trong repo là lịch sử, không thuộc luồng triển khai hiện tại. Lịch sử đầy đủ nằm trong Git.

## Kiểm tra và làm việc nhóm

Dùng Python >=3.10, chạy python3 scripts/check-tv3-local.py để kiểm source/unit test/cú pháp. Trên Windows hiện tại dùng Python bundled trong SDK theo runbook TV3, không dùng alias Microsoft Store. Kiểm thử offline không thay bằng chứng trên cloud.

main là nhánh tích hợp. Mỗi thành viên làm trên branch riêng, review diff, rồi mở PR về main khi được giao. Không đưa kubeconfig/admin.conf, SSH key, token, Secret, Terraform state hoặc cache đăng nhập lên Git. Terraform chỉ do TV1 vận hành. Khi kết thúc phiên cloud, tải bằng chứng và xác nhận cả ba VM TERMINATED; không xóa PVC để nghỉ lab.

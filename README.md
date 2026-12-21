# NT132 · Kubernetes System

Cụm kubeadm ba VM Compute Engine, mạng Calico, quản trị Rancher. **Giữ Calico, bỏ Istio.** Năm use case kiểm chứng chức năng lõi Kubernetes; slide không được sửa trong đợt TV3 này.

| Use case | Chức năng | Phụ trách |
|---|---|---|
| UC01 | Rolling update và rollback | TV2 |
| UC02 | Restart container, tạo lại Pod | TV2 |
| UC03 | HPA theo CPU, metrics-server | TV2 |
| UC04 | PostgreSQL StatefulSet và PVC giữ dữ liệu lượt truy cập khi Pod được tạo lại | TV3 |
| UC05 | CronJob tổng hợp lượt mở trang Bookinfo ngày hôm trước | TV3 |

## Tài liệu và trạng thái

- [Triển khai từ đầu](docs/deploy-cloud.md), [bật/tắt VM và Rancher](docs/bat-tat-lab.md).
- [Runbook 5 UC](docs/runbook-k8s-usecases.md), [việc còn lại và ký nhận](docs/viec-con-lai.md).
- TV3: [runbook](docs/tv3-runbook.md), [báo cáo/ôn bảo vệ](docs/tv3-bao-cao.md), [bàn giao](docs/tv3-handover.md), [bằng chứng](docs/evidence/TV3-status.md).
- TV2: [runbook](docs/tv2-runbook.md), [bằng chứng](docs/evidence/TV2-status.md).
- [Ứng dụng Bookinfo](apps/bookinfo/README.md), [manifest 5 UC](usecases/README.md), [sơ đồ](usecases/diagrams/README.md).

## Kiến trúc và source

Service `productpage` trong `bookinfo` dùng NodePort 30080, port/targetPort 9080 và `externalTrafficPolicy: Cluster`. Khi cài UC05, Service chuyển lưu lượng qua bộ ghi lượt truy cập rồi đến Pod Bookinfo. Bộ ghi lưu thời điểm của mỗi lượt `GET /productpage` thành công vào PostgreSQL của UC04. CronJob trong `shop-db` chạy lúc 01:00 giờ Việt Nam và đếm lượt của ngày hôm trước. Cloud LB tùy chọn tiếp tục chuyển TCP 30080 đến hai worker. Rancher dùng Traefik và tunnel riêng. Xem [cách cài và demo UC04/UC05](docs/tv3-runbook.md).

Source Bookinfo upstream được ghim release/hash/license trong apps/bookinfo/source-lock.json. ISTIO_VERSION và tên registry.istio.io chỉ ghi nguồn gốc mẫu ứng dụng, không yêu cầu cài service mesh. scripts/prepare-bookinfo.py xác minh hash rồi sinh workload không proxy; xem runbook trước khi apply lên cụm đang có.

scripts/11-migrate-calico-only.sh chuyển cụm đã cài mesh, lưu snapshot và kiểm đường web trước khi gỡ. scripts/05-install-istio.sh và 07-install-observability.sh đã vô hiệu hóa. Những cấu hình mesh/observability còn trong repo là lịch sử, không thuộc luồng triển khai hiện tại. Lịch sử đầy đủ nằm trong Git.

## Kiểm tra và làm việc nhóm

Dùng Python >=3.10, chạy python3 scripts/check-tv3-local.py để kiểm source/unit test/cú pháp. Trên Windows hiện tại dùng Python bundled trong SDK theo runbook TV3, không dùng alias Microsoft Store. Kiểm thử offline không thay bằng chứng trên cloud.

main là nhánh tích hợp. Mỗi thành viên làm trên branch riêng, review diff, rồi mở PR về main khi được giao. Không đưa kubeconfig/admin.conf, SSH key, token, Secret, Terraform state hoặc cache đăng nhập lên Git. Terraform chỉ do TV1 vận hành. Khi kết thúc phiên cloud, tải bằng chứng và xác nhận cả ba VM TERMINATED; không xóa PVC để nghỉ lab.

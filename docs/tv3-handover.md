# Bàn giao TV3 — Calico, UC04 và UC05

## Kiến trúc

Calico cung cấp mạng Pod. Khi bật UC05 mới: NodePort 30080 → Service 9080 → sidecar 9081 → app 9080. Sidecar gửi sự kiện GET /productpage tới receiver/PVC trong bookinfo; CronJob báo cáo ngày hôm trước lúc 01:00 Việt Nam. PostgreSQL UC04 vẫn trong shop-db. Rancher dùng Traefik riêng. Không cài Istio/Kiali hoặc addon Prometheus mesh.

## Source và hướng dẫn

- scripts/11-migrate-calico-only.sh: chuyển cụm cũ, lưu snapshot và kiểm website trước khi gỡ.
- scripts/prepare-bookinfo.py --with-access-log: sinh ConfigMap, patch sidecar và workload; baseline không có cờ vẫn hoạt động như trước.
- apps/bookinfo/access_log.py: sidecar ghi nhận HTTP, receiver lưu SQLite trên PVC, chương trình report; Python standard library, dùng lại image Bookinfo.
- scripts/verify-tv3-usecases.py: ST01/ST02 PostgreSQL; SC01 HTTP thật; CJ01/CJ02 và đối chứng receiver lỗi CJ03.
- usecases/uc04-postgres-statefulset.yaml: DB/PVC giữ nguyên. usecases/uc05-cronjob.yaml: receiver/PVC và daily-access-report trong bookinfo.
- tests/test_access_log.py: kiểm HTTP loopback, ngày Việt Nam, retry không đếm trùng, dữ liệu đĩa và ca lỗi.
- [Runbook](tv3-runbook.md), [báo cáo và ôn bảo vệ](tv3-bao-cao.md), [kết quả thật](evidence/TV3-status.md).

## TV1/TV2 nhận việc

TV1 giữ LB/firewall/health check TCP 30080 tới hai worker. Bật sidecar bằng patch theo runbook, chờ rollout xong rồi chuyển targetPort 9081. Giữ Calico/CoreDNS/Rancher/local-path và cả hai PVC. Không đổi vị trí PostgreSQL chỉ vì TV3 phụ trách wk-02. Không chạy migration Istio cũ để bật UC05 vì script đó trỏ Service về 9080.

TV2 không bật injection hoặc apply Gateway/VirtualService cũ. Pod productpage có native sidecar access-logger, không có istio-proxy. Apply manifest HPA mới dùng ContainerResource đo riêng CPU container productpage. Chỉ rollback UC01 về revision có sidecar khi Service vẫn trỏ 9081. Chạy lại UC01–UC03 sau triển khai, giữ bằng chứng cũ dưới nhãn lịch sử; sau thử khôi phục image/replica/strategy.

## Ký nhận và đóng gói

Kết quả kỹ thuật và xác nhận cá nhân độc lập là hai việc riêng. Đọc log thật trước khi ghi người xác nhận/ngày giờ. Codex không tự ký thay thành viên khác. Slide được bỏ qua theo yêu cầu.

UC05 sidecar mới được sửa/kiểm thử trên laptop, chưa triển khai hoặc nghiệm thu cloud. Log doanh thu
04/12/2026 thuộc phiên bản trước. Cần xác minh SC01, CJ01–CJ03, dữ liệu log qua lần thay Pod receiver
và hồi quy UC01–UC03. Receiver dùng local-path; sự kiện còn trong emptyDir có thể mất nếu Pod bị xóa
khi chưa gửi xong. Chưa có HA/backup/dọn log tự động. Cuối phiên giữ hai PVC, dừng VM theo runbook.

Gói source dựa trên main 77de448, không dùng base cũ 17aaed9:

```bash
python3 scripts/tv3.py package --output .generated/tv3-handover-LUOT_MOI
python3 scripts/tv3.py verify-package .generated/tv3-handover-LUOT_MOI/manifest.json
```

Gói chỉ có allowlist source, không có credential vận hành hoặc raw evidence. Manifest PostgreSQL giữ dữ liệu mẫu của lab đã có trong repo, không phải bản export Secret đang chạy. Không chuyển cache gcloud, SSH key, admin.conf hoặc giá trị Secret vận hành. Source cloud được truyền vào /tmp riêng và đối chiếu checksum, không ghi đè checkout của người khác. Thành viên nhận bản đã tích hợp qua main; nếu dùng ZIP thì đối chiếu đúng base commit và manifest trước khi chạy.

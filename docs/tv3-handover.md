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

UC05 sidecar đã triển khai và kiểm chứng cloud: SC01, CJ01–CJ03, log qua lần thay Pod receiver và
hồi quy UC01–UC03 đều đạt; HPA 1 → 5 → 1. Hai worker trả HTTP 200 sau hồi quy. Ba VM đã TERMINATED
lúc 2026-12-22T01:36:25+07:00. Chi tiết/hash nguồn và archive tại [TV3-status](evidence/TV3-status.md).

Giữ Deployment/ConfigMap bookinfo-visits ở 0 replica, bảng/role/Secret/PostgreSQL cũ và hai PVC.
daily-sales-report và daily-bookinfo-visits đã suspend=true. HPA ban đầu được phục hồi với CPU metric
ContainerResource cho productpage. Không chạy installer proxy cũ nếu chưa quyết định rollback.
Snapshot Service/Deployment/ConfigMap/HPA/CronJob nằm ở /var/backups/nt132-uc05/20261221T182044Z
trên cp-01, quyền 0700; bản raw trên laptop nằm trong .generated/tv3-sidecar-cloud-20261221T181815Z.

Nếu rollback, bật proxy cũ và chờ Ready trước khi trả selector/ports Service về snapshot; sau đó phục
hồi template productpage, HPA và giá trị suspend của từng CronJob. Không apply thẳng metadata UID/
resourceVersion cũ lên tài nguyên đã được tạo lại; khôi phục spec với metadata đã làm sạch. Giữ dữ liệu
SQLite mới, không xóa PVC hay bảng cũ. Sự kiện trong emptyDir chưa gửi vẫn có thể mất khi Pod bị xóa;
receiver local-path chưa có HA/backup tự động/dọn log tự động. Ký chéo độc lập còn chờ thành viên xác nhận.

Gói source dựa trên main 77de448, không dùng base cũ 17aaed9:

```bash
python3 scripts/tv3.py package --output .generated/tv3-handover-LUOT_MOI
python3 scripts/tv3.py verify-package .generated/tv3-handover-LUOT_MOI/manifest.json
```

Gói chỉ có allowlist source, không có credential vận hành hoặc raw evidence. Manifest PostgreSQL giữ dữ liệu mẫu của lab đã có trong repo, không phải bản export Secret đang chạy. Không chuyển cache gcloud, SSH key, admin.conf hoặc giá trị Secret vận hành. Source cloud được truyền vào /tmp riêng và đối chiếu checksum, không ghi đè checkout của người khác. Thành viên nhận bản đã tích hợp qua main; nếu dùng ZIP thì đối chiếu đúng base commit và manifest trước khi chạy.

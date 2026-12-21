# Bàn giao TV3 — Calico, UC04 và UC05

## Kiến trúc

Calico cung cấp mạng Pod. Khi cài UC05, HTTP vào NodePort 30080 đi qua `bookinfo-visits` rồi tới Service nội bộ `productpage-origin:9080`. Bộ ghi lưu lượt tải thành công của `/productpage` vào PostgreSQL. Rancher dùng Traefik riêng. metrics-server cấp số liệu cho HPA và local-path cấp volume cho PVC.

## Source và hướng dẫn

- scripts/11-migrate-calico-only.sh: chuyển cụm cũ, lưu snapshot và kiểm website trước khi gỡ.
- scripts/prepare-bookinfo.py: sinh workload không proxy và productpage NodePort.
- scripts/install-bookinfo-visits.py: tạo bảng và tài khoản ghi, cài bộ ghi HTTP, đổi đích của NodePort và cài CronJob.
- scripts/verify-tv3-usecases.py: ST01/ST02/CJ01/CJ02 và đối chứng lỗi DB.
- usecases/uc04-postgres-statefulset.yaml, usecases/bookinfo-visits/, usecases/uc05-cronjob.yaml: DB/PVC, bộ ghi và báo cáo lượt truy cập ngày hôm trước.
- [Runbook](tv3-runbook.md), [báo cáo và ôn bảo vệ](tv3-bao-cao.md), [kết quả thật](evidence/TV3-status.md).

## TV1/TV2 nhận việc

TV1 giữ LB/firewall/health check TCP 30080 tới hai worker. Đích NodePort đổi từ gateway sang productpage. Giữ Calico, CoreDNS, Rancher và local-path. Không đổi vị trí PostgreSQL chỉ vì TV3 phụ trách wk-02: local-path phụ thuộc node thực tế.

TV2 không bật injection hoặc apply Gateway/VirtualService cũ. Kiểm Pod không có istio-proxy trong containers/initContainers. HPA CPU đo Pod không proxy; dùng kết quả hồi quy sau chuyển đổi, giữ nguyên lịch sử bằng chứng cũ. Sau thử, khôi phục image/replica/strategy.

## Ký nhận và đóng gói

Kết quả kỹ thuật và xác nhận cá nhân độc lập là hai việc riêng. Đọc log thật trước khi ghi người xác nhận/ngày giờ. Codex không tự ký thay thành viên khác. Slide được bỏ qua theo yêu cầu.

Gói source dựa trên main 77de448, không dùng base cũ 17aaed9:

```bash
python3 scripts/tv3.py package --output .generated/tv3-handover-LUOT_MOI
python3 scripts/tv3.py verify-package .generated/tv3-handover-LUOT_MOI/manifest.json
```

Gói chỉ có allowlist source, không có credential vận hành hoặc raw evidence. Manifest PostgreSQL giữ dữ liệu mẫu của lab đã có trong repo, không phải bản export Secret đang chạy. Không chuyển cache gcloud, SSH key, admin.conf hoặc giá trị Secret vận hành. Source cloud được truyền vào /tmp riêng và đối chiếu checksum, không ghi đè checkout của người khác. Thành viên nhận bản đã tích hợp qua main; nếu dùng ZIP thì đối chiếu đúng base commit và manifest trước khi chạy.

# Bằng chứng UC05 — Job và CronJob được kích hoạt theo lịch

## Phiên bản sidecar — bằng chứng cloud

Lượt tv3-1221182154-7c2c9bb4 chạy 2026-12-22T01:21:54+07:00 đến 01:23:08+07:00.
Codex thực thi theo yêu cầu trong phiên TV3; người dùng và thành viên kiểm tra chéo cần tự xác nhận.
Kiến trúc: access-logger trong Pod productpage → receiver/PVC riêng → daily-access-report, namespace bookinfo.

| Ca | Kết quả |
|---|---|
| SC01 | 5 GET /productpage thật có nhãn lượt, 2 health check; chỉ đếm 5, cả 5 HTTP 200 |
| CJ01 | Job riêng đặt REPORT_DATE=2026-12-22 và REPORT_RUN_ID của lượt; trả đúng 5 yêu cầu |
| CJ02 | CronJob demo mỗi phút được controller tạo Job có owner UID và scheduled timestamp; báo cáo ngày hôm trước |
| CJ03 | Job gọi receiver URL không dùng được phải Failed, không in hoàn tất |
| Receiver thay Pod | UID 0d30f8c4-6d53-48c0-b86e-0aadb602fc48 → 9ef95f6c-93c8-4685-8ea7-84ab1c1849c4; cùng PVC/PV, báo cáo vẫn có 5 |
| Sau rollout/HPA | 5 sự kiện đã nhận còn nguyên dù Pod ứng dụng bị thay/co giãn |
| Dọn | Không lỗi; chỉ xóa Job/CronJob thử thuộc lượt, giữ log HTTP thật và PVC |

Kết quả SC01/CJ01 từ sidecar-http.json:

```json
{"date":"2026-12-22","timezone":"Asia/Ho_Chi_Minh","scope":"GET /productpage","total_requests":5,"successful_requests":5,"client_errors":0,"server_errors":0}
```

Job theo lịch demo: tv3-1221182154-7c2c9bb4-schedule-29964623, UID
5737135d-f46c-4d1b-83dd-0aa2c29257af; owner CronJob UID 143d4c04-c357-4d0e-9c7e-e38ae8de81ee,
controller=true, scheduled timestamp 2026-12-22T01:23:00+07:00. Lịch gốc giữ 01:00 Việt Nam.
Báo cáo hôm trước trả 0 vì receiver mới chưa có dữ liệu ngày 21/12; không cộng truy cập ngày 22/12
vào ngày 21/12 để có số đẹp. Số yêu cầu HTTP không phải số người truy cập duy nhất.

PVC access-log-data UID 5e6c6f6e-fc9f-4c8e-8a9b-fecd30dd10ac, PV
pvc-5e6c6f6e-fc9f-4c8e-8a9b-fecd30dd10ac. Sự kiện chưa gửi trong emptyDir vẫn có thể mất khi Pod bị xóa.

Raw: .generated/tv3-sidecar-cloud-20261221T181815Z/cloud-evidence.tar.gz, gồm
.cloud-evidence/tv3/result.json, sidecar-http.json, scheduled-job.json, receiver-persistence.json
và after-app-rollouts-report.json. SHA256 và backup/đóng VM tại [TV3-status](TV3-status.md).
Xem [runbook](../tv3-runbook.md) để tái hiện. Không dùng bằng chứng doanh thu phía dưới cho bản sidecar.

## Lịch sử — báo cáo doanh thu trước khi đổi UC05

| Trường | Giá trị |
|---|---|
| Phiên | TV3, Codex thực thi theo yêu cầu; xác nhận cá nhân/chữ ký độc lập còn chờ |
| Lượt / thời gian | tv3-1204155049; 2026-12-04T22:50:49+07:00 đến 2026-12-04T22:52:08+07:00 |
| CJ01 | Đạt: Job thủ công trả đúng ngày, số đơn và tổng tiền |
| CJ02 | Đạt: controller tự tạo Job từ CronJob demo mỗi phút |
| CJ03 bổ sung | Đạt: DB không tồn tại làm Job Failed, không in hoàn tất |
| Dọn | Không lỗi; xóa dữ liệu/Job/CronJob demo, giữ DB/PVC và CronJob gốc |

## Báo cáo đúng ngày

```text
Bắt đầu báo cáo ngày hôm trước theo Asia/Ho_Chi_Minh
ngay | so_don | doanh_thu
2026-12-03 | 6 | 870000
(1 row)
Hoàn tất báo cáo.
```

Báo cáo ngày hôm trước theo Asia/Ho_Chi_Minh. Sáu dòng/870000 gồm ba dòng gốc và ba dòng thử trong ngày báo cáo. Bộ thử còn thêm dữ liệu hôm nay và hai ngày trước; chúng không được cộng. Sau kiểm tra chỉ còn đúng ba dòng gốc, fingerprint như UC04. Lịch gốc vẫn 01:00 giờ Việt Nam; timeZone điều khiển lịch, PGOPTIONS điều khiển múi giờ truy vấn.

## Controller tự kích hoạt

CronJob demo UID: 3dc744d1-69c9-4f6d-b33a-e51450cd5ff9.
Job: tv3-1204155049-schedule-29939992; UID: f57d70e0-5080-41c5-841c-6860e9cd1aa8.
ownerReferences trỏ đúng CronJob UID và controller=true.
scheduled timestamp: 2026-12-04T22:52:00+07:00.
lastScheduleTime: 2026-12-04T15:52:00Z.
Đây là Job do controller tạo, không phải kết quả của lệnh create job --from.

## Đối chứng lỗi

```text
Bắt đầu báo cáo ngày hôm trước theo Asia/Ho_Chi_Minh
psql: error: connection to server at "postgres" (10.244.95.21), port 5432 failed: FATAL:  database "tv3_missing_database" does not exist
```

Job Failed là kỳ vọng cho đối chứng. set -eu và psql ON_ERROR_STOP ngăn báo cáo thành công giả. Không thay Secret hoặc sửa DB gốc để tạo lỗi; Job thử chỉ đổi POSTGRES_DB của chính nó.

Raw evidence trong .generated/tv3-calico-20261204-adopt/cloud-evidence.tar.gz, thư mục evidence-tv3-0. Hash/source ở [trạng thái tổng](TV3-status.md). Hướng dẫn và dọn theo [runbook](../tv3-runbook.md). Chờ TV3 xác nhận và thành viên khác ký chéo.

## Lịch sử 03/12/2026

# Bằng chứng · UC05 — Chạy báo cáo theo lịch (CronJob)

> Phần theo phân công: **TV3**. Chạy theo [runbook-k8s-usecases.md §7](../runbook-k8s-usecases.md). Manifest: [../../usecases/uc05-cronjob.yaml](../../usecases/uc05-cronjob.yaml). «include» UC04 (đọc dữ liệu PostgreSQL).

**Đối chứng kỹ thuật TV1 (CJ01/CJ02):** [biên bản và log ngày 03/12/2026](TV1-crosscheck-20261203.md). TV3 vẫn cần tự chạy và ký tên; TV1 cần xác nhận chữ ký kiểm tra chéo.

| Trường | Giá trị |
|---|---|
| UC / ca | UC05 / K8S-CJ01, K8S-CJ02 |
| Người chạy / kiểm tra chéo | (chạy trên cp-01) / _chờ_ |
| Chạy ngày | 2026-12-03 (cp-01) |
| Namespace | `shop-db` |
| Trạng thái | ✅ Đạt (CJ01 + CJ02) — chờ kiểm tra chéo |

## K8S-CJ02 — CronJob đúng lịch + múi giờ
```text
k -n shop-db get cronjob
NAME                 SCHEDULE    TIMEZONE           SUSPEND   ACTIVE   LAST SCHEDULE   AGE
daily-sales-report   0 1 * * *   Asia/Ho_Chi_Minh   False     0        <none>          8s
```

## K8S-CJ01 — Tạo Job từ CronJob, báo cáo doanh thu
```text
k -n shop-db create job --from=cronjob/daily-sales-report report-manual-001
job.batch/report-manual-001 created

k -n shop-db wait --for=condition=complete job/report-manual-001 --timeout=120s
job.batch/report-manual-001 condition met

k -n shop-db logs job/report-manual-001
[2026-12-03 13:31:11 UTC] Bắt đầu tổng hợp doanh thu ngày...
ngay | so_don | doanh_thu
2026-12-03 | 3 | 435000
(1 row)
[2026-12-03 13:31:11 UTC] Hoàn tất báo cáo.
```

## Kết luận
- K8S-CJ01: ✅ **Đạt** — Job từ CronJob chạy chương trình psql, tổng hợp bảng `sales` (UC04): 3 đơn, doanh thu 435000.
- K8S-CJ02: ✅ **Đạt** — CronJob giữ đúng `schedule 0 1 * * *` + `timeZone Asia/Ho_Chi_Minh`.
- Người kiểm tra chéo + ngày: _chưa điền_

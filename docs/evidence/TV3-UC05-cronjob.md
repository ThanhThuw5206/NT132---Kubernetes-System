# Bằng chứng UC05 — Job và CronJob được kích hoạt theo lịch

## Phiên bản sidecar — chờ nghiệm thu cloud

UC05 hiện dùng access-logger trong Pod productpage, receiver/PVC riêng và daily-access-report trong
bookinfo. Bộ kiểm chứng đã đổi sang SC01 (5 HTTP thật, không đếm health), CJ01 (Job báo cáo truy cập),
CJ02 (controller tự tạo Job mỗi phút và báo cáo ngày hôm trước), CJ03 (receiver lỗi phải Failed).
Xem [runbook](../tv3-runbook.md). Chưa có output cloud cho phiên bản này; không tái sử dụng số đơn,
doanh thu hoặc kết quả 04/12 làm bằng chứng báo cáo lượt truy cập. Khi chạy mới, lưu result.json,
sidecar-http.json, scheduled-job.json, storage.json và logs thật, rồi ghi người chạy/kiểm tra chéo.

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

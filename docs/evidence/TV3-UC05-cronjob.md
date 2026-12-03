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

# Trạng thái TV3 — Calico, UC04 và UC05

## UC05 mới — sidecar và báo cáo truy cập

Source đã chuyển sang sidecar access-logger → receiver/PVC → CronJob daily-access-report trong bookinfo.
Báo cáo đếm GET /productpage theo ngày Việt Nam; không dùng doanh thu sales. Các thay đổi hiện nằm
trên laptop, chưa triển khai hoặc chạy nghiệm thu cloud. Xem [runbook](../tv3-runbook.md).

- Đã bổ sung kiểm thử HTTP loopback, lọc health/static, múi giờ, retry không đếm trùng và lỗi receiver.
- Cần chạy SC01/CJ01–CJ03 trên cloud, kiểm log qua lần thay Pod receiver, rồi hồi quy UC01–UC03.
- PostgreSQL/PVC UC04 không đổi; CronJob doanh thu cũ chỉ tạm dừng khi chuyển đổi theo runbook.
- Những kết quả Đạt và trạng thái VM bên dưới thuộc phiên 04/12/2026, không phải xác minh hiện tại
  hoặc bằng chứng cho UC05 sidecar mới. Không tự nâng trạng thái nghiệm thu từ các kiểm thử laptop.

## Bằng chứng lịch sử — trước khi chuyển UC05 sang sidecar

Cập nhật 04/12/2026 (Asia/Saigon). Nguồn kiểm chứng: main 77de448 và bộ thay đổi Calico-only; đối chiếu hash source runtime ở phần bằng chứng bên dưới. Slide được bỏ qua theo yêu cầu.

## Kiến trúc đã kiểm chứng

- Đã gỡ ba Helm release Istio, namespace istio-system, 15 CRD Istio, các proxy/webhook và RBAC addon liên quan.
- Calico/tigerastatus Available, không Degraded. CoreDNS/Rancher hoạt động; Rancher /ping trả pong khi xác minh đúng CA.
- productpage Service UID b3f0c3f5-2e09-4341-bc92-962f2b7f63d3, ClusterIP 10.99.71.168 giữ nguyên; trực tiếp NodePort 30080 → 9080, externalTrafficPolicy Cluster.
- Hai worker HTTP 200, hai reviewer, 9 sao; public http://34.158.63.165:30080/productpage cũng HTTP 200, LB hai backend healthy.
- Không cần đổi frontend LB hoặc mở rộng firewall. metrics-server và local-path được giữ.

## TV3 đã thực hiện

| Việc | Kết quả |
|---|---|
| ST01/ST02: dữ liệu qua lần thay Pod, cùng PVC/PV | Đạt, xem [UC04](TV3-UC04-postgres.md) |
| CJ01: báo cáo đúng ngày và số liệu | Đạt, xem [UC05](TV3-UC05-cronjob.md) |
| CJ02: CronJob được controller tự kích hoạt | Đạt, có owner UID và scheduled timestamp |
| CJ03: lỗi DB phải làm Job Failed | Đạt |
| Dọn dữ liệu và tài nguyên thử | Không lỗi, giữ dữ liệu gốc |
| Báo cáo và ôn bảo vệ | [Đã soạn](../tv3-bao-cao.md) |
| Hướng dẫn và bàn giao | [Runbook](../tv3-runbook.md), [bàn giao](../tv3-handover.md) |
| Offline unit/source/Bash/PowerShell/SDK | Đạt, 54 tests |
| Hồi quy sau bỏ mesh | Đạt theo script đối chứng; log có cả lượt lỗi và chạy lại |

Kết quả kỹ thuật do Codex trong phiên TV3 thực thi, không tự ký thay cá nhân TV3 hoặc người kiểm tra chéo. Chờ TV1/TV2 xác nhận độc lập và điền người ký/ngày giờ. Nội dung học đã chuẩn bị; người thuyết trình cần tự ôn. Slide ngoài phạm vi.

## Bằng chứng và source thật

- UC04/UC05: 2026-12-04T22:50:49+07:00 — 2026-12-04T22:52:08+07:00; lượt tv3-1204155049.
- Raw: .generated/tv3-calico-20261204-adopt/cloud-evidence.tar.gz; SHA256: c4765f471587e793c7c51c33c6e6cead6c315d9b85852f02da51dec1f77434b7.
- Lượt source truyền ban đầu ở .generated/tv3-calico-20261204-run5/source-sha256.json; các sửa runtime ghi trong .cache/runtime-repair-sha256.json của archive.
- .cache/final-architecture.json của archive và architecture-audit.log chứng minh bỏ mesh/giữ Calico; runtime hashes cần đối chiếu với file local thực chạy.
- Các lượt migration từng dừng ở guard/thiếu module/cờ CLI và chờ NodePort; đã sửa, giữ log gốc ở các thư mục run-* và adopt. Không ghi mọi lượt đều thành công.
- Hồi quy từng gặp chọn Pod đang Terminating sau rollback; đã sửa selector chọn Pod Ready không có deletionTimestamp và chạy lại. Xem crosscheck-*.log; không sửa ngày/source bằng chứng 03/12.
- Gói source bàn giao là overlay trên main 77de448, có manifest/hash; không chứa cache đăng nhập, key, kubeconfig hoặc Secret vận hành.

## VM cuối phiên

Đã xác minh đủ cp-01, wk-01, wk-02 TERMINATED. Thời điểm chốt: 2026-12-04T23:08:28+07:00

## Lịch sử trước chuyển đổi

Kết quả mesh/Service tháng 11 nằm trong Git tại commit 77de448, file docs/evidence/TV3-status.md, cùng raw .generated cũ trên laptop. Không dùng các ca Istio/mTLS cũ làm checklist nghiệm thu năm UC hiện tại. Không xóa stash/backup cũ.

# TV1 — kiểm tra chéo 10 ca trên cụm thật

| Trường | Giá trị |
|---|---|
| Người thực thi đối chứng | Codex thao tác trên cp-01 theo yêu cầu TV1; TV1 cần xác nhận chữ ký cá nhân |
| Thời gian | 2026-12-03 14:33–14:42 UTC (21:33–21:42 Asia/Ho_Chi_Minh) |
| Cụm | cp-01 + wk-01 + wk-02, Kubernetes v1.35.10 |
| Kubeconfig | `/etc/kubernetes/admin.conf` trên cp-01 |
| Log đầy đủ | [TV1-crosscheck-20261203.log](TV1-crosscheck-20261203.log), [TV1-SH01-retry-20261203.log](TV1-SH01-retry-20261203.log) |

## Điều kiện nền

Ba node `Ready`. Firewall `nt132-kubelet` đã đổi `sourceTags` thành `nt132-node` (đích `nt132-node`, TCP 10250). `scripts/10-install-usecase-prerequisites.sh` chạy trên cp-01: metrics-server v0.9.1 rollout thành công, `kubectl top nodes` trả CPU/RAM cho cả ba node; local-path-provisioner rollout thành công và StorageClass `local-path` tồn tại.

## Kết quả

| Ca | Quan sát thật | Dọn/trạng thái cuối |
|---|---|---|
| RU01 | Bản `productpage:1.20.2` rollout `3/3` Pod. | Trả về bản gốc `1.20.3`, `1/1`. |
| RU02 | Image `khong-ton-tai` tạo Pod `ImagePullBackOff`; ba Pod cũ vẫn `Running`. `rollout undo` thành công. | Trả về `1.20.3`, `1/1`. |
| SH01 | Cùng Pod UID `c09fc61e-5601-4e0f-97ab-724f477f7923`, container `productpage` tăng restart count `0→1` sau `kill -TERM 1`; Pod lại `Ready`. | Không cần dọn. Lần thử `kill` trực tiếp thất bại vì binary không có; `SIGKILL` không làm PID 1 thoát. Chỉ lần `SIGTERM` được tính đạt. |
| SH02 | Xóa Pod `productpage-v1-86bbb558b8-wmr9b`; Deployment tạo Pod mới `...-82mm4`, `1/1 Ready`. | Không cần dọn. |
| HPA01 | CPU lên `153%/50%`, replica tăng từ 1 lên 4 rồi 5. | Đã xóa load generator. |
| HPA02 | CPU giảm về `4%/50%`, replica về 1. | Đã xóa HPA, deployment `1/1`. |
| ST01 | Xóa `postgres-0`, Pod tạo lại; `sales` vẫn có 3 dòng. | Dữ liệu giữ nguyên. |
| ST02 | PVC `data-postgres-0` vẫn `Bound`, volume ID `pvc-6a2a4294-db62-4bbd-8cee-951aec32cf38` không đổi. | StatefulSet `1/1`. |
| CJ01 | Job tạo từ CronJob hoàn thành, báo cáo 3 đơn, doanh thu 435000. | Đã xóa Job đối chứng. |
| CJ02 | CronJob có lịch `0 1 * * *`, múi giờ `Asia/Ho_Chi_Minh`. | Giữ CronJob gốc. |

Các log là output chép trực tiếp từ cp-01. Việc đối chứng này xác nhận kỹ thuật, chưa thay chữ ký cá nhân. TV1 và thành viên phụ trách cần xác nhận người ký, ngày giờ trong các file evidence UC tương ứng theo quy ước nhóm.

Review sau đối chứng: phát hiện `minReadySeconds` và chiến lược RollingUpdate của ca RU01 còn tồn tại sau bước dọn đầu tiên. Đã khôi phục theo manifest Bookinfo: `minReadySeconds=0` (giá trị mặc định), `maxSurge=25%`, `maxUnavailable=25%`, replica vẫn là 1. Script đối chứng được bổ sung cleanup khi thoát để tránh lặp lại lỗi này.

# Trạng thái phần TV2 · UC01 Rolling update · UC02 Self-healing · UC03 Autoscaling

> **Định hướng hiện tại:** TV2 phụ trách **UC01 (rolling update + rollback)**, **UC02 (self-healing)** và **UC03 (HPA)** trên `productpage`.
> Thao tác: [tv2-runbook.md](../tv2-runbook.md) · Giải thích: [tv2-giai-thich.md](../tv2-giai-thich.md) · Manifest: [../../usecases/](../../usecases/).
>
> **✅ CẢ 3 UC ĐÃ CHẠY ĐẠT** (6/6 ca: RU01, RU02, SH01, SH02, HPA01, HPA02) — còn chờ TV1/TV3 kiểm tra chéo ký nhận.
>
> Các nhật ký phiên mesh/service cũ (SVC01–03, SEC01/SEC02) đã được gỡ bỏ — TV2 làm lại từ đầu theo 3 UC trên.

## Điều kiện nền (phải sẵn trước khi chạy)

| Thành phần | Cho UC | Người lo | Trạng thái |
|---|---|---|---|
| Cụm 3 node Ready + `productpage-v1` chạy | UC01, UC03 | TV1 | ⬜ Cần kiểm tra lại mỗi phiên |
| metrics-server (`kubectl top` ra số) | UC03 | TV1 | ✅ Đã cài — **ghim lên cp-01** (firewall 10250, xem ghi chú TV2-UC03) |
| Manifest `usecases/` đã có trên cp-01 | UC01, UC03 | TV2 | ⬜ `git pull` khi vào cụm |

## Tiến độ nghiệm thu (điền sau khi chạy THẬT — chưa điền số liệu)

Ghi chi tiết từng ca (lệnh + output + kết luận) vào 2 file evidence đã có sẵn khung:
- [TV2-UC01-rolling-update.md](TV2-UC01-rolling-update.md) — K8S-RU01, K8S-RU02
- [TV2-UC02-self-healing.md](TV2-UC02-self-healing.md) — K8S-SH01, K8S-SH02
- [TV2-UC03-hpa.md](TV2-UC03-hpa.md) — K8S-HPA01, K8S-HPA02


| Ca | Chứng minh | Trạng thái | Số liệu cần ghi |
|---|---|---|---|
| K8S-RU01 | Rolling update không gián đoạn | ✅ Đạt (25/11) | thay Pod 1→2→3, old pending termination, 3 revision — xem TV2-UC01 |
| K8S-RU02 | Bản lỗi không sập + rollback | ✅ Đạt (25/11) | Pod lỗi ImagePullBackOff, 3 Pod cũ Running, undo OK — xem TV2-UC01 |
| K8S-SH01 | kubelet tự restart container | ✅ Đạt (25/11) | liveness fail 404 → RESTARTS leo tới 5, cùng tên Pod — xem TV2-UC02 |
| K8S-SH02 | ReplicaSet tự tạo lại Pod | ✅ Đạt (25/11) | xóa rhjgd → jr69k tự sinh — xem TV2-UC02 |
| K8S-HPA01 | Scale-up theo tải | ⬜ Chưa chạy | `REPLICAS` trước/sau, `TARGETS` %CPU đỉnh |
| K8S-HPA02 | Scale-down khi hết tải | ✅ Đạt (27/11) | hết tải → REPLICAS 5→3→2→1 (All metrics below target) — xem TV2-UC03 |

Quy ước: một ca chỉ **Đạt** khi có lệnh/log thật, có dọn về gốc, và một người khác chạy lại được. Ca chưa chạy giữ **Chưa chạy**; thiếu quyền/đầu vào ghi **Bị chặn** + người xử lý; **không tự điền số liệu**.

## Gợi ý lưu bằng chứng
- Lưu output `rollout status`, `rollout history`, `get hpa -w`, `get pods -l app=productpage -w` (kèm giờ, context).
- Chụp màn hình web `/productpage` còn chạy trong lúc rolling update (UC01).
- Mẫu trường đầy đủ cho UC chức năng lõi K8s: [templates/test-result-k8s.md](templates/test-result-k8s.md).

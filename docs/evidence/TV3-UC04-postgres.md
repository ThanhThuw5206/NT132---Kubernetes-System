# Bằng chứng UC04 — StatefulSet/PVC sau khi bỏ Istio

| Trường | Giá trị |
|---|---|
| Phiên | TV3, Codex thực thi theo yêu cầu; xác nhận cá nhân/chữ ký độc lập còn chờ |
| Lượt | tv3-1204155049 |
| Bắt đầu/kết thúc (UTC+07) | 2026-12-04T22:50:49+07:00 / 2026-12-04T22:52:08+07:00 |
| Kiến trúc | Calico, không Istio; PostgreSQL trong shop-db |
| ST01 | Đạt: Pod UID đổi, dữ liệu trước/sau khớp |
| ST02 | Đạt: PVC UID/PV giữ nguyên, PVC Bound |

Pod UID trước: 7cd88021-44c9-4f95-a90e-2111d0d24c6d. Sau: 6813ed04-ca54-4f8c-9f26-a5cc1b9b09b4.
PVC UID: 6a2a4294-db62-4bbd-8cee-951aec32cf38; PV: pvc-6a2a4294-db62-4bbd-8cee-951aec32cf38.
Node thực tế: wk-01.asia-southeast1-a.c.nt132-kubernetes-513805.internal. Không chuyển DB sang wk-02 để khớp phân công.
Dữ liệu gốc: 3|754c1403898fb23a108308482ac9650d (3 dòng và MD5 của nội dung theo thứ tự id). Bộ kiểm tra đã so sánh trước/sau, và kiểm lại sau khi xóa dữ liệu thử của UC05. Không xóa PVC, PV hoặc namespace.

Source/lệnh: scripts/verify-tv3-usecases.py --output THU_MUC_MOI, theo [runbook](../tv3-runbook.md).
Raw evidence: .generated/tv3-calico-20261204-adopt/cloud-evidence.tar.gz, thư mục evidence-tv3-0/storage.json và commands.log. Xem [trạng thái tổng](TV3-status.md) để lấy hash archive và source runtime.

Kết quả chỉ chứng minh thay Pod khi node/đĩa còn hoạt động; không tuyên bố HA, mất node vẫn chạy hoặc đã backup. Chờ người thực thi TV3 xác nhận và thành viên khác ký chéo.

## Lịch sử 03/12/2026

# Bằng chứng · UC04 — Giữ dữ liệu khi Pod DB tạo lại (StatefulSet + PVC)

> Phần theo phân công: **TV3**. Chạy theo [runbook-k8s-usecases.md §6](../runbook-k8s-usecases.md). Manifest: [../../usecases/uc04-postgres-statefulset.yaml](../../usecases/uc04-postgres-statefulset.yaml).

**Đối chứng kỹ thuật TV1 (ST01/ST02):** [biên bản và log ngày 03/12/2026](TV1-crosscheck-20261203.md). TV3 vẫn cần tự chạy và ký tên; TV1 cần xác nhận chữ ký kiểm tra chéo.

| Trường | Giá trị |
|---|---|
| UC / ca | UC04 / K8S-ST01, K8S-ST02 |
| Người chạy / kiểm tra chéo | (chạy trên cp-01) / _chờ_ |
| Chạy ngày | 2026-12-03 (cp-01) |
| Namespace | `shop-db` (istio-injection: disabled) |
| Trạng thái | ✅ Đạt (ST01 + ST02) — chờ kiểm tra chéo |

## Điều kiện nền — StorageClass cấp phát động
```text
k get storageclass -> No resources found  => cài local-path-provisioner:
storageclass.storage.k8s.io/local-path created
NAME         PROVISIONER             RECLAIMPOLICY   VOLUMEBINDINGMODE      AGE
local-path   rancher.io/local-path   Delete          WaitForFirstConsumer   5s
```

## Triển khai + PVC Bound
```text
k apply -f usecases/uc04-postgres-statefulset.yaml
namespace/shop-db created · secret/postgres-secret created · service/postgres created · statefulset.apps/postgres created

k -n shop-db get pvc,pod -o wide
persistentvolumeclaim/data-postgres-0   Bound   pvc-6a2a4294-db62-4bbd-8cee-951aec32cf38   1Gi   RWO   local-path
pod/postgres-0   1/1   Running   0   84s   10.244.95.19   wk-01
```

## K8S-ST01 + ST02 — dữ liệu bền vững qua lần tạo lại Pod
```text
# tạo bảng + 3 dòng:
CREATE TABLE
INSERT 0 3
# đếm TRƯỚC khi xóa:
 count
-------
     3

# xóa Pod -> StatefulSet tạo lại:
pod "postgres-0" deleted from shop-db namespace
partitioned roll out complete: 1 new pods have been updated...

# PVC VẪN Bound đúng volume cũ (pvc-6a2a4294...):
data-postgres-0   Bound   pvc-6a2a4294-db62-4bbd-8cee-951aec32cf38   1Gi   RWO   local-path

# đếm SAU khi xóa -> VẪN = 3 (dữ liệu còn):
 count
-------
     3
```

## Kết luận
- K8S-ST01: ✅ **Đạt** — xóa `postgres-0`, tạo lại, `count(*)` giữ nguyên = 3 (dữ liệu không mất).
- K8S-ST02: ✅ **Đạt** — PVC `data-postgres-0` giữ `Bound` đúng volume `pvc-6a2a4294` qua lần tạo lại Pod.
- Người kiểm tra chéo + ngày: _chưa điền_

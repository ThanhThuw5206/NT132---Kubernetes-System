> **Kiến trúc hiện tại giữ Calico, bỏ Istio/Kiali.** Website dùng productpage NodePort 30080 hoặc `scripts/09-port-forward.sh app` (8080 → 9080). Cấu hình Calico Ingress Gateway cho Bookinfo được chuẩn bị riêng để thử qua tunnel; xem [runbook TV3](../../docs/tv3-runbook.md#thử-calico-ingress-gateway-cho-bookinfo).

# Bookinfo · Ứng dụng nền cho các UC chức năng lõi Kubernetes (TV2)

TV2 chọn **Bookinfo** từ samples Istio `1.30.7`, đồng bộ [versions.env](../../config/versions.env). Trong định hướng hiện tại, Bookinfo là **app nền** để chứng minh **chức năng của Kubernetes**, không phải để test service mesh:

| Dùng cho | Service dùng | Vì sao hợp |
|---|---|---|
| **UC01** rolling update + rollback | `productpage` | là trang khách truy cập trực tiếp — kịch bản "website bán hàng cập nhật" |
| **UC02** self-healing | `productpage` | đã có `livenessProbe /health` sẵn → minh họa kubelet restart & ReplicaSet |
| **UC03** autoscaling (HPA) | `productpage` | đã có `resources.requests.cpu=100m` → HPA tính được %CPU |

> UC04 dùng PostgreSQL riêng. UC05 mới lấy log `GET /productpage` từ Bookinfo qua sidecar, rồi báo cáo theo lịch; xem [runbook TV3](../../docs/tv3-runbook.md).
> Phần cấu hình mesh/mTLS/AuthorizationPolicy/NetworkPolicy của Bookinfo (file `application.bookinfo.json`, renderer `render-application.py`) thuộc **hướng cũ**, giữ lại làm tham chiếu, không dùng cho 5 UC hiện tại.

## Source và chuẩn bị workload

Source upstream tại [upstream](upstream/), kèm Apache-2.0 và checksum/provenance [source-lock.json](source-lock.json). Chạy từ root repo:

```bash
python3 scripts/prepare-bookinfo.py
```

Lệnh xác minh source/hash rồi sinh thư mục mới `.generated/bookinfo-*`; không tải package, không gọi Kubernetes, không apply. Thêm `--check` để chỉ xác minh. `namespace-baseline.json` tạo namespace `bookinfo`; `workloads.json` chứa Service/ServiceAccount/Deployment kèm probes `/health` và `resources` — chính là nền cho UC01/UC02/UC03.

Thêm `--with-access-log` để sinh cấu hình UC05: ConfigMap chứa `access_log.py`, patch thêm native sidecar
`access-logger` và workload có targetPort 9081. Sidecar chuyển tiếp HTTP tới ứng dụng 9080 và ghi nhận
`GET /productpage`; health/static không được cộng. Không ghi query string, cookie, nội dung đăng nhập
hoặc IP vào sự kiện. Receiver gom log từ các replica vào PVC riêng; CronJob đọc báo cáo qua Service nội bộ.
Các container UC05 dùng lại image productpage 1.20.3 và Python standard library, không sửa source upstream.
Đây là proxy HTTP phục vụ lab; cần kiểm chứng lại UC01–UC03 sau khi triển khai. HPA dùng
`ContainerResource` cho container productpage để sidecar không thay đổi mẫu số CPU request.

Image giữ registry/tag upstream: `registry.istio.io/release/examples-bookinfo-*:1.20.3` (ví dụ `examples-bookinfo-productpage-v1:1.20.3`). UC01 đổi qua lại tag `1.20.3`/`1.20.2` để minh họa phát hành phiên bản.

## Triển khai nhanh (nếu cụm chưa có Bookinfo)

```bash
BOOKINFO_GEN="$(python3 scripts/prepare-bookinfo.py)"
kubectl -n bookinfo apply -f "$BOOKINFO_GEN/namespace-baseline.json"
kubectl -n bookinfo apply -f "$BOOKINFO_GEN/workloads.json"
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
```

Sau đó làm UC01/UC02/UC03 theo [runbook TV2](../../docs/tv2-runbook.md) và [runbook chung](../../docs/runbook-k8s-usecases.md).

## Bảng kê Service/Pod (số đo lịch sử)

[service-inventory.md](service-inventory.md) còn giữ số đo runtime từ giai đoạn mesh trước (ClusterIP, UID, imageID) — là **dữ liệu lịch sử** để tham chiếu digest/image, không phải trạng thái hiện hành.

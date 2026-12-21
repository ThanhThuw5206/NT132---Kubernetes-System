# TV2 · Runbook — UC01 Rolling update & UC03 Autoscaling

> **Định hướng hiện tại:** TV2 chứng minh **3 chức năng lõi của Kubernetes** trên app nền Bookinfo (`productpage`):
> - **UC01** — Cập nhật ứng dụng mà vẫn duy trì dịch vụ (rolling update + rollback của Deployment).
> - **UC02** — Tự phục hồi khi lỗi (liveness restart + ReplicaSet tạo lại Pod).
> - **UC03** — Tự động tăng/giảm số Pod theo tải (Horizontal Pod Autoscaler).
>
> Runbook tổng hợp cả 5 UC: [runbook-k8s-usecases.md](runbook-k8s-usecases.md). Manifest: [../usecases/](../usecases/). Giải thích để bảo vệ: [tv2-giai-thich.md](tv2-giai-thich.md).
> *(Phần SVC01–03 / mTLS / AuthorizationPolicy trong các bản trước là hướng cũ — không còn thuộc phần TV2.)*

UC05 mới thêm native sidecar access-logger vào productpage, không phải Istio. HPA hiện dùng
ContainerResource đo riêng CPU container productpage. Khi TV3 bật UC05, Service targetPort chuyển
9081; chỉ rollback về revision có sidecar hoặc chuyển Service về 9080 trước. Chạy lại UC01–UC03
để kiểm ảnh hưởng của logger, không dùng kết quả lịch sử để kết luận phiên bản mới đã đạt.

## 0. Vào cụm

Trên `cp-01` (qua IAP/SSH, xem [runbook hằng ngày](bat-tat-lab.md)), dùng kubeconfig admin:
```bash
alias k='sudo kubectl --kubeconfig=/etc/kubernetes/admin.conf'
k get nodes -o wide                    # 3 node Ready
k -n bookinfo get deploy productpage-v1 # productpage đang chạy
```
Đồng bộ manifest: `cd ~/NT132---Kubernetes-System && git pull` rồi `ls usecases/`.
(Tùy chọn) mở web để nhìn trực quan: `k -n bookinfo port-forward svc/productpage 9080:9080 --address=127.0.0.1` ở terminal riêng, rồi tunnel từ laptop, mở `http://localhost:9080/productpage`.

---

## 1. UC01 — Rolling update + rollback

**Mục tiêu:** đổi phiên bản `productpage` mà trang web không gián đoạn; bản lỗi thì quay lui.

### 1.1. Bật chiến lược rolling update (3 replica, maxUnavailable=0)
```bash
k -n bookinfo patch deploy productpage-v1 --patch-file usecases/uc01-rolling-update-patch.yaml
k -n bookinfo rollout status deploy/productpage-v1
k -n bookinfo get pods -l app=productpage        # 3 Pod Running
```

### 1.2. Theo dõi (terminal A)
```bash
k -n bookinfo get pods -l app=productpage -w
```

### 1.3. Phát hành phiên bản mới (terminal B) — K8S-RU01
```bash
k -n bookinfo set image deploy/productpage-v1 \
  productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:1.20.2
k -n bookinfo rollout status deploy/productpage-v1
```
**Kỳ vọng:** Pod mới `Running+Ready` **trước**, rồi Pod cũ `Terminating` — luôn còn Pod phục vụ. Refresh web → **không lỗi**.
```bash
k -n bookinfo rollout history deploy/productpage-v1   # nhiều revision
```

### 1.4. Bản lỗi + quay lui — K8S-RU02
```bash
k -n bookinfo set image deploy/productpage-v1 \
  productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:khong-ton-tai
k -n bookinfo get pods -l app=productpage        # Pod mới ImagePullBackOff; Pod cũ VẪN phục vụ
k -n bookinfo rollout undo deploy/productpage-v1
k -n bookinfo rollout status deploy/productpage-v1
```
**Chốt:** `maxUnavailable: 0` giữ dịch vụ không tụt; `rollout undo` về bản chạy được.

### 1.5. Dọn về gốc
```bash
k -n bookinfo set image deploy/productpage-v1 \
  productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:1.20.3
k -n bookinfo scale deploy/productpage-v1 --replicas=1
```

---

## 2. UC02 — Self-healing (tự phục hồi)

**Mục tiêu:** container chết hoặc Pod bị xóa thì Kubernetes **tự phục hồi**, không ai tạo lại thủ công. `productpage` đã có `livenessProbe /health`.

### 2.1. Baseline
```bash
k -n bookinfo get pods -l app=productpage       # ghi cột RESTARTS (thường 0)
```

### 2.2. Liveness → kubelet tự restart — K8S-SH01
```bash
POD=$(k -n bookinfo get pod -l app=productpage -o jsonpath='{.items[0].metadata.name}')
k -n bookinfo exec "$POD" -c productpage -- kill 1
k -n bookinfo get pod "$POD" -w                 # RESTARTS +1, Pod CÙNG TÊN sống lại
```
Nếu `kill 1` không làm chết container: thử `-- sh -c 'kill -9 1'`, hoặc chuyển thẳng SH02.

### 2.3. Xóa Pod → ReplicaSet tạo lại — K8S-SH02
```bash
k -n bookinfo delete pod "$POD"
k -n bookinfo get pods -l app=productpage        # Pod MỚI (UID khác) tự tạo
k -n bookinfo get deploy productpage-v1          # READY về đủ replicas
```
**Chốt:** kubelet restart = giữ Pod, khởi động lại container; ReplicaSet = tạo Pod mới khi thiếu. Không cần dọn.

---

## 3. UC03 — HPA autoscaling

**Mục tiêu:** tải tăng → tự thêm Pod; tải giảm → tự bớt. `productpage` đã có `requests.cpu=100m` nên HPA tính được %.

### 3.1. Điều kiện nền — metrics-server (TV1 cài, hoặc TV2 tự kiểm tra)
```bash
k top nodes && k -n bookinfo top pods     # phải ra số CPU; nếu lỗi -> xem mục cài metrics-server trong runbook chung
```

### 3.2. Áp HPA + baseline
```bash
k -n bookinfo apply -f usecases/uc03-hpa.yaml
k -n bookinfo get hpa productpage -w       # TARGETS <x>%/50% ; REPLICAS 1
```

### 3.3. Bật tải → scale-up (terminal khác) — K8S-HPA01
```bash
k -n bookinfo apply -f usecases/uc03-load-generator.yaml
k -n bookinfo scale deploy/load-generator --replicas=6   # đẩy mạnh hơn nếu cần
```
**Kỳ vọng:** `TARGETS` vượt 50%, `REPLICAS` tăng (2,3,…). Xác nhận: `k -n bookinfo get pods -l app=productpage`.

### 3.4. Tắt tải → scale-down — K8S-HPA02
```bash
k -n bookinfo delete -f usecases/uc03-load-generator.yaml
# chờ ~2 phút (stabilizationWindow) -> REPLICAS về 1
```

### 3.5. Dọn
```bash
k -n bookinfo delete -f usecases/uc03-hpa.yaml
```

---

## 4. Bàn giao & nghiệm thu (phần TV2)

| Ca | Đạt khi | Chạy lại |
|---|---|---|
| K8S-RU01 | `rollout status` xong trong khi web `/productpage` không lỗi | TV1/TV3 |
| K8S-RU02 | thử image lỗi không làm tụt dịch vụ; `rollout undo` về revision cũ | TV1/TV3 |
| K8S-SH01 | `kill 1` → `RESTARTS` tăng, Pod cùng tên sống lại | TV1/TV3 |
| K8S-SH02 | `delete pod` → Pod mới (UID khác) tự tạo, đủ replicas | TV1/TV3 |
| K8S-HPA01 | bật tải → `REPLICAS` tăng; `TARGETS` vượt 50% | TV1/TV3 |
| K8S-HPA02 | tắt tải → `REPLICAS` về `minReplicas=1` | TV1/TV3 |

Chỉ ghi **Đạt** khi có lệnh/log thật, có dọn về gốc, và người khác chạy lại được. Số liệu (replicas, %CPU, revision, giờ, context) điền vào [TV2-status](evidence/TV2-status.md) sau khi chạy thật — **không điền trước**.

**Điều kiện nền cần sẵn:** TV1 cài **metrics-server** (UC03). TV2 phụ thuộc thành phần này; nếu `k top pods` lỗi thì báo TV1 trước khi demo UC03.

# TV2 · Giải thích công việc để ôn và bảo vệ

Tài liệu tự học cho TV2: khái niệm → việc TV2 làm → lệnh dùng để làm gì → slide demo → câu hỏi bảo vệ.
Phần TV2 phụ trách: **UC01 — rolling update**, **UC02 — self-healing** và **UC03 — autoscaling**, trên app nền Bookinfo (`productpage`).
Thao tác từng bước: [tv2-runbook.md](tv2-runbook.md). Manifest: [../usecases/](../usecases/).

## 1. Bạn đang chứng minh điều gì?

Không phải chứng minh "ứng dụng chạy", mà chứng minh **Kubernetes tự lo ba việc** cho dịch vụ:

1. **UC01 — Cập nhật mà vẫn duy trì dịch vụ.** Website bán hàng ra phiên bản mới trong khi khách đang truy cập. Kubernetes làm **rolling update**: thay Pod từng cái, luôn giữ đủ Pod đang phục vụ; lỗi thì **rollback**.
2. **UC02 — Tự phục hồi khi lỗi.** Container treo thì **kubelet restart**; Pod bị xóa thì **ReplicaSet tạo lại** — không ai làm thủ công.
3. **UC03 — Tự co giãn theo tải.** Khuyến mãi làm khách tăng vọt. **HPA** tự thêm Pod lúc cao điểm, tự bớt lúc vắng.

Cả ba dựa trên một ý lõi: **Deployment khai báo trạng thái mong muốn, Kubernetes tự đưa thực tế về khớp** (control loop).

## 2. Khái niệm cốt lõi

| Khái niệm | Giải thích |
|---|---|
| Pod | "gói" chứa container đang chạy; tạm thời, có thể bị thay. |
| Deployment | bản mô tả: cần mấy bản sao (`replicas`), image phiên bản nào. |
| ReplicaSet | bộ phận giữ cho **số Pod luôn bằng** `replicas`. Mỗi lần đổi image, Deployment tạo một ReplicaSet mới. |
| Rolling update | thay Pod **từng phần**: tạo Pod mới, chờ Ready, rồi mới gỡ Pod cũ. |
| `maxUnavailable` / `maxSurge` | số Pod tối đa được phép thiếu / được phép dư trong lúc update. Đặt `maxUnavailable: 0` → không gián đoạn. |
| readinessProbe | bài kiểm tra "Pod đã sẵn sàng nhận request chưa" (`/health`); chỉ Pod Ready mới nhận traffic. |
| livenessProbe | bài kiểm tra "container còn sống không"; fail đủ ngưỡng → **kubelet restart** container (cột `RESTARTS` tăng, Pod giữ nguyên tên). |
| self-healing | kubelet restart container chết + ReplicaSet tạo lại Pod bị xóa → hệ thống tự về trạng thái mong muốn. |
| `rollout undo` | quay lui về revision trước. |
| HPA (HorizontalPodAutoscaler) | tự tăng/giảm `replicas` theo mức sử dụng (CPU). |
| metrics-server | thành phần cấp CPU/RAM thật qua API `metrics.k8s.io`; **HPA cần nó**. |
| `requests.cpu` | lượng CPU Pod xin trước; HPA tính **% sử dụng so với lượng xin này**. |

## 3. Cấu hình của TV2

Hai file manifest nhỏ (trong `usecases/`):

**UC01 — `uc01-rolling-update-patch.yaml`** (patch vào `productpage-v1`):
```yaml
spec:
  replicas: 3
  minReadySeconds: 10
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
```

**UC03 — `uc03-hpa.yaml`**:
```yaml
spec:
  scaleTargetRef: { kind: Deployment, name: productpage-v1 }
  minReplicas: 1
  maxReplicas: 5
  metrics:
    - type: Resource
      resource: { name: cpu, target: { type: Utilization, averageUtilization: 50 } }
```
Manifest `uc03-load-generator.yaml` cho các Pod BusyBox gọi `http://productpage-load-target:9080/productpage`. Service nội bộ đưa tải vào Pod để tăng CPU và giữ lưu lượng thử ngoài báo cáo UC05.

**UC02 không cần manifest mới:** `productpage` đã có sẵn `livenessProbe /health` (từ Bookinfo), chỉ cần thao tác `kill 1` và `delete pod` để minh họa.

## 4. Từng việc TV2 làm + vì sao

### 4.1 UC01 — rolling update
| Lệnh | Làm gì | Vì sao |
|---|---|---|
| `patch deploy ... --patch-file uc01-...yaml` | đặt 3 replica + chiến lược rolling, `maxUnavailable: 0` | để thay Pod dần mà không tụt dịch vụ |
| `set image deploy/productpage-v1 productpage=...:1.20.2` | đổi phiên bản image | mô phỏng phát hành bản mới |
| `rollout status` | theo dõi quá trình thay Pod | xác nhận hoàn tất, dịch vụ không gián đoạn |
| `set image ...:khong-ton-tai` rồi `rollout undo` | thử bản lỗi rồi quay lui | chứng minh bản hỏng không sập dịch vụ, rollback được |

### 4.2 UC02 — self-healing
| Lệnh | Làm gì | Vì sao |
|---|---|---|
| `exec <pod> -c productpage -- kill 1` | giết tiến trình chính → container chết | để liveness fail → kubelet tự restart (RESTARTS tăng) |
| `get pod <pod> -w` | theo dõi | thấy Pod cùng tên sống lại |
| `delete pod <pod>` | xóa một Pod | ReplicaSet lập tức tạo Pod mới (UID khác) để đủ replicas |

### 4.3 UC03 — autoscaling
| Lệnh | Làm gì | Vì sao |
|---|---|---|
| `apply -f uc03-hpa.yaml` | tạo HPA target CPU 50%, 1→5 | để Kubernetes tự điều chỉnh số Pod |
| `apply -f uc03-load-generator.yaml` ; `scale ... --replicas=6` | bật/đẩy tải | làm CPU productpage vượt ngưỡng |
| `get hpa -w` | xem `TARGETS` và `REPLICAS` | quan sát scale-up |
| `delete -f uc03-load-generator.yaml` | tắt tải | quan sát scale-down về 1 |

> Nếu HPA hiện `TARGETS <unknown>/50%`: metrics-server chưa chạy (TV1 cài) hoặc Deployment thiếu `requests.cpu`.

## 5. Từ điển lệnh

| Lệnh | Nghĩa |
|---|---|
| `kubectl -n bookinfo get deploy/pods/hpa [-w]` | liệt kê (`-w` = theo dõi) |
| `kubectl patch deploy X --patch-file f.yaml` | vá cấu hình Deployment |
| `kubectl set image deploy/X c=image:tag` | đổi image → kích rolling update |
| `kubectl rollout status/history/undo deploy/X` | theo dõi / lịch sử / quay lui |
| `kubectl scale deploy/X --replicas=N` | đổi số bản sao thủ công |
| `kubectl top pods` | xem CPU/RAM thật (cần metrics-server) |
| `kubectl apply/delete -f f.yaml` | tạo-cập nhật / xóa đối tượng |

## 6. Ba slide demo

1. **Cập nhật không gián đoạn (UC01/RU01):** `set image` → `rollout status`; màn hình chia đôi: terminal thay Pod từng cái + trang web vẫn mở bình thường.
2. **Bản lỗi vẫn an toàn + rollback (UC01/RU02):** image sai → Pod mới `ImagePullBackOff`, dịch vụ vẫn chạy → `rollout undo`.
3. **Tự phục hồi (UC02):** `kill 1` → `RESTARTS` tăng, Pod cùng tên; `delete pod` → Pod mới UID khác tự sinh.
4. **Tự co giãn (UC03):** `get hpa -w` cạnh bên; bật load → `REPLICAS` 1→3; tắt load → về 1.

## 7. Câu hỏi bảo vệ

1. **Rolling update hoạt động thế nào?** → Deployment tạo ReplicaSet mới, tạo Pod mới chờ readinessProbe Ready rồi mới gỡ Pod cũ; `maxUnavailable: 0` giữ đủ Pod phục vụ.
2. **Bản mới lỗi thì sao?** → Pod mới không Ready nên không nhận traffic; nhờ `maxUnavailable: 0` dịch vụ không tụt; `rollout undo` quay lui revision trước.
3. **Self-healing: kubelet restart và ReplicaSet tạo Pod khác nhau gì?** → kubelet restart giữ nguyên Pod, khởi động lại container fail liveness (RESTARTS tăng); ReplicaSet tạo Pod mới khi Pod bị mất, để đủ replicas.
4. **HPA dựa vào đâu để scale?** → đọc CPU thật từ metrics-server, so với `averageUtilization` mục tiêu (50%); vượt thì thêm Pod tới `maxReplicas`, thấp thì bớt tới `minReplicas`.
5. **Vì sao cần `requests.cpu`?** → HPA tính % sử dụng **so với** lượng CPU đã xin; không có request thì không ra %.
6. **`rollout undo` và `scale` khác gì?** → `undo` đổi phiên bản (image/template) về revision trước; `scale` chỉ đổi số lượng Pod.
7. **Vì sao dùng `productpage`?** → nó là trang khách truy cập trực tiếp, hợp với kịch bản "website bán hàng cập nhật/đông khách"; đã có `/health` probe và `requests.cpu` sẵn.

> TV2 phụ thuộc **metrics-server** (TV1 cài) cho UC03. Khi bảo vệ, nói trung thực ca nào đã chạy thật trên cụm, ca nào mới chuẩn bị.

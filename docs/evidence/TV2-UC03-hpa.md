# Bằng chứng TV2 · UC03 — Horizontal Pod Autoscaler

> Chạy theo [tv2-runbook.md §3](../tv2-runbook.md). Dán output thật vào các khối trống. Mẫu trường đầy đủ: [templates/test-result-k8s.md](templates/test-result-k8s.md).

| Trường | Giá trị |
|---|---|
| UC / ca | UC03 / K8S-HPA01, K8S-HPA02 |
| Người chạy / kiểm tra chéo | TV2 / _(TV1 hoặc TV3)_ |
| Thời gian + múi giờ | _chưa điền_ |
| Context / namespace | _chưa điền_ / `bookinfo` |
| Đối tượng | `hpa/productpage` → `deploy/productpage-v1` |
| Trạng thái | 🟡 HPA01 Đạt · đang chờ HPA02 (scale-down) |
| Chạy ngày | 2026-11-25 (cp-01) |

## Điều kiện nền — metrics-server (TV1 cài)
```bash
k top nodes
k -n bookinfo top pods
```
Kỳ vọng: ra số CPU/RAM (không lỗi). Nếu lỗi → báo TV1, chưa chạy UC03.
```text
# (metrics-server vừa cài trong phiên này: apply components.yaml + patch --kubelet-insecure-tls)
NAME                              CPU(cores)   MEMORY(bytes)
productpage-v1-86bbb558b8-sncw5   10m          298Mi
```

## Áp HPA + baseline
```bash
k -n bookinfo apply -f usecases/uc03-hpa.yaml
k -n bookinfo get hpa productpage
```
Kỳ vọng: `TARGETS <x>%/50%`, `MINPODS 1`, `MAXPODS 5`, `REPLICAS 1`.
```text
NAME          REFERENCE                   TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
productpage   Deployment/productpage-v1   cpu: 4%/50%   1         5         1          109s
```

## K8S-HPA01 — Scale-up theo tải
Mở theo dõi (terminal A): `k -n bookinfo get hpa productpage -w` và `k -n bookinfo get pods -l app=productpage -w`.
Bật tải (terminal B):
```bash
k -n bookinfo apply -f usecases/uc03-load-generator.yaml
k -n bookinfo scale deploy/load-generator --replicas=6
```
Kỳ vọng: `TARGETS` vượt 50%, `REPLICAS` tăng (2,3,…), số Pod productpage tăng.
```text
# sau khi bật 6 Pod load-generator:
NAME          REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
productpage   Deployment/productpage-v1   cpu: 66%/50%   1         5         4          5m15s
```

## K8S-HPA02 — Scale-down khi hết tải
```bash
k -n bookinfo delete -f usecases/uc03-load-generator.yaml
# chờ ~2 phút (stabilizationWindow)
k -n bookinfo get hpa productpage
k -n bookinfo get pods -l app=productpage
```
Kỳ vọng: `REPLICAS` giảm dần về `minReplicas=1`.
```text
(dán output — ghi thời gian từ lúc tắt tải tới khi về 1)
```

## Dọn
```bash
k -n bookinfo delete -f usecases/uc03-hpa.yaml
```
```text
(dán xác nhận đã xóa HPA, load-generator)
```

## Kết luận
- K8S-HPA01: ✅ **Đạt** — tải lên CPU 66%/50% → HPA tự tăng REPLICAS 1→4.
- K8S-HPA02: ⬜ Đạt / ⬜ Chưa đạt — _replicas về min sau bao lâu_
- Người kiểm tra chéo + ngày: _chưa điền_

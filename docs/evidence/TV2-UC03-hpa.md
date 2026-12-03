# Bằng chứng TV2 · UC03 — Horizontal Pod Autoscaler

> Chạy theo [tv2-runbook.md §3](../tv2-runbook.md). Dán output thật vào các khối trống. Mẫu trường đầy đủ: [templates/test-result-k8s.md](templates/test-result-k8s.md).

**Đối chứng kỹ thuật TV1 (HPA01/HPA02):** [biên bản và log ngày 03/12/2026](TV1-crosscheck-20261203.md). Chữ ký cá nhân của người kiểm tra chéo vẫn cần TV1 xác nhận.

| Trường | Giá trị |
|---|---|
| UC / ca | UC03 / K8S-HPA01, K8S-HPA02 |
| Người chạy / kiểm tra chéo | TV2 / _(TV1 hoặc TV3)_ |
| Thời gian + múi giờ | _chưa điền_ |
| Context / namespace | _chưa điền_ / `bookinfo` |
| Đối tượng | `hpa/productpage` → `deploy/productpage-v1` |
| Trạng thái | ✅ Đạt (HPA01 + HPA02) — chờ kiểm tra chéo |
| Chạy ngày | 2026-11-25 (scale-up) · 2026-11-27 (scale-down) · cp-01 |

## Điều kiện nền — metrics-server (TV1 cài)
```bash
k top nodes
k -n bookinfo top pods
```
Kỳ vọng: ra số CPU/RAM (không lỗi). Nếu lỗi → báo TV1, chưa chạy UC03.
```text
# metrics-server cài trong phiên: apply components.yaml + patch --kubelet-insecure-tls.
# LƯU Ý (báo TV1): phải GHIM metrics-server lên cp-01 (nodeName: cp-01 + toleration) vì firewall
# chỉ mở 10250 từ cp-01; chạy ở worker thì không scrape được cp-01/wk-02 -> HPA kẹt không scale-down.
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
# CPU đã thấp (4-5%/50%), REPLICAS giảm dần từng nấc:
cpu: 4%/50%   REPLICAS 3
cpu: 5%/50%   REPLICAS 1

# Events HPA (describe) — scale-down từng bước:
New size: 3; reason: All metrics below target
New size: 2; reason: All metrics below target
New size: 1; reason: All metrics below target
```

## Dọn
```bash
k -n bookinfo delete -f usecases/uc03-hpa.yaml
```
```text
horizontalpodautoscaler.autoscaling "productpage" deleted from bookinfo namespace
NAME             READY   UP-TO-DATE   AVAILABLE   AGE
productpage-v1   1/1     1            1           26d
```

## Kết luận
- K8S-HPA01: ✅ **Đạt** — tải lên CPU 66%/50% → HPA tự tăng REPLICAS 1→4.
- K8S-HPA02: ✅ **Đạt** — hết tải, HPA tự giảm REPLICAS 5→3→2→1 (reason: All metrics below target).
- Người kiểm tra chéo + ngày: _chưa điền_

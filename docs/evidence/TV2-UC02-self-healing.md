# Bằng chứng TV2 · UC02 — Self-healing (tự phục hồi)

> Chạy theo [tv2-runbook.md §2](../tv2-runbook.md). Dán output thật vào các khối trống. Mẫu trường đầy đủ: [templates/test-result-k8s.md](templates/test-result-k8s.md).

**Đối chứng kỹ thuật TV1 (SH01/SH02):** [biên bản và log ngày 03/12/2026](TV1-crosscheck-20261203.md). SH01 đạt ở lần thử `SIGTERM`; chữ ký cá nhân vẫn cần TV1 xác nhận.

| Trường | Giá trị |
|---|---|
| UC / ca | UC02 / K8S-SH01, K8S-SH02 |
| Người chạy / kiểm tra chéo | TV2 / _(TV1 hoặc TV3)_ |
| Thời gian + múi giờ | _chưa điền_ |
| Context / namespace | _chưa điền_ / `bookinfo` |
| Đối tượng | `deploy/productpage-v1` (livenessProbe `/health` có sẵn) |
| Trạng thái | ✅ Đạt (SH01 + SH02) — chờ kiểm tra chéo |
| Chạy ngày | 2026-11-25 (cp-01) |

## Baseline — ghi RESTARTS ban đầu
```bash
k -n bookinfo get pods -l app=productpage
```
Kỳ vọng: cột `RESTARTS` = 0.
```text
NAME                              READY   STATUS    RESTARTS   AGE
productpage-v1-86bbb558b8-rhjgd   2/2     Running   0          3m45s
```

## K8S-SH01 — Liveness probe fail → kubelet tự restart container
> Container `productpage` không có lệnh `kill`, và PID1 được nhân Linux bảo vệ (không giết được từ trong container). Cách đúng bài: cố ý làm **liveness probe fail** để kubelet restart.
```bash
# Bẻ liveness: /health -> /khong-ton-tai
k -n bookinfo patch deploy productpage-v1 --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/livenessProbe/httpGet/path","value":"/khong-ton-tai"}]'
k -n bookinfo rollout status deploy/productpage-v1
k -n bookinfo get pods -l app=productpage
k -n bookinfo describe pod -l app=productpage | grep -iA1 "liveness\|killing"
# phục hồi:
k -n bookinfo patch deploy productpage-v1 --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/livenessProbe/httpGet/path","value":"/health"}]'
```
Kết quả thực tế: `RESTARTS` leo tới 5, kubelet tự restart; Pod GIỮ NGUYÊN tên.
```text
NAME                              READY   STATUS    RESTARTS     AGE
productpage-v1-5bf6f5f7b6-bw8x9   1/2     Running   5 (3s ago)   3m57s

Restart Count: 5
Warning  Unhealthy  55s (x12)  kubelet  Liveness probe failed: HTTP probe failed with statuscode: 404
Normal   Killing    55s (x4)   kubelet  Container productpage failed liveness probe, will be restarted
# -> sau khi sửa probe về /health: deployment "productpage-v1" successfully rolled out (khỏe lại)
```

## K8S-SH02 — Xóa Pod → ReplicaSet tự tạo lại
```bash
k -n bookinfo get pods -l app=productpage          # ghi UID/tên Pod hiện tại
k -n bookinfo delete pod "$POD"
k -n bookinfo get pods -l app=productpage          # Pod MỚI (tên/UID khác) tự xuất hiện
k -n bookinfo get deploy productpage-v1            # READY về đủ replicas
```
Kỳ vọng: Pod bị xóa biến mất; ReplicaSet lập tức tạo Pod mới (UID khác) để đủ `replicas` — không ai tạo thủ công.
```text
# xóa Pod cũ:
pod "productpage-v1-86bbb558b8-rhjgd" deleted from bookinfo namespace
# Pod MỚI tự xuất hiện ngay (tên khác), ReplicaSet tạo lại:
NAME                              READY   STATUS    RESTARTS   AGE
productpage-v1-86bbb558b8-jr69k   1/2     Running   0          11s
```

## Kết luận
- K8S-SH01: ✅ **Đạt** — liveness fail (404) → kubelet restart container 5 lần, Pod giữ nguyên tên; sửa probe là khỏe lại.
- K8S-SH02: ✅ **Đạt** — xóa `rhjgd` → ReplicaSet tự tạo `jr69k` (tên khác) ngay, không ai tạo tay.
- Người kiểm tra chéo + ngày: _chưa điền_

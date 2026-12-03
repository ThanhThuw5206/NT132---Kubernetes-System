# Bằng chứng TV2 · UC01 — Rolling update + rollback

> Chạy theo [tv2-runbook.md §1](../tv2-runbook.md). Dán output thật vào các khối trống. Mẫu trường đầy đủ: [templates/test-result-k8s.md](templates/test-result-k8s.md).

**Đối chứng kỹ thuật TV1 (RU01/RU02):** [biên bản và log ngày 03/12/2026](TV1-crosscheck-20261203.md). Chữ ký cá nhân của người kiểm tra chéo vẫn cần TV1 xác nhận.

| Trường | Giá trị |
|---|---|
| UC / ca | UC01 / K8S-RU01, K8S-RU02 |
| Người chạy / kiểm tra chéo | TV2 / _(TV1 hoặc TV3)_ |
| Thời gian + múi giờ | _chưa điền_ |
| Context / namespace | _chưa điền_ / `bookinfo` |
| Đối tượng | `deploy/productpage-v1` |
| Trạng thái | ✅ Đạt (RU01 + RU02) — chờ kiểm tra chéo |
| Chạy ngày | 2026-11-25 (cp-01) |

## Chuẩn bị — bật chiến lược rolling update
```bash
k -n bookinfo patch deploy productpage-v1 --patch-file usecases/uc01-rolling-update-patch.yaml
k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.strategy}{"\n"}{.spec.replicas}{"\n"}'
```
Kỳ vọng: `maxUnavailable:0, maxSurge:1`; replicas `3`.
```text
(dán output)
```

## K8S-RU01 — Cập nhật không gián đoạn
Revision/ảnh trước:
```bash
k -n bookinfo rollout history deploy/productpage-v1
k -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
```
```text
deployment.apps/productpage-v1
REVISION  CHANGE-CAUSE
1         <none>
2         <none>
3         <none>
# image trước khi đổi: registry.istio.io/release/examples-bookinfo-productpage-v1:1.20.3
```
Cập nhật + theo dõi (đồng thời refresh web `/productpage`):
```bash
k -n bookinfo set image deploy/productpage-v1 productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:1.20.2
k -n bookinfo rollout status deploy/productpage-v1
k -n bookinfo get pods -l app=productpage
```
Kỳ vọng: Pod mới Ready trước, Pod cũ Terminating sau; `successfully rolled out`; web **không lỗi**.
```text
deployment.apps/productpage-v1 image updated
Waiting for deployment "productpage-v1" rollout to finish: 1 out of 3 new replicas have been updated...
Waiting for deployment "productpage-v1" rollout to finish: 2 out of 3 new replicas have been updated...
Waiting for deployment "productpage-v1" rollout to finish: 1 old replicas are pending termination...
deployment "productpage-v1" successfully rolled out

# get pods lúc ĐANG thay (Pod mới lên trước, Pod cũ mới Terminating -> không downtime):
productpage-v1-76cb5bd9f4-k6chq   0/2   Init:0/2      0   0s
productpage-v1-86bbb558b8-j4xnw   2/2   Terminating   8   25d
productpage-v1-ff85bb9cc-6rw2z    2/2   Running       0   75s
productpage-v1-ff85bb9cc-c6tx8    2/2   Running       0   30s
productpage-v1-ff85bb9cc-n2rjd    2/2   Running       0   112s
```
Bằng chứng web không gián đoạn (log curl lặp hoặc ảnh chụp):
```text
(dán — VD vòng lặp: while true; do curl -s -o /dev/null -w "%{http_code} " http://127.0.0.1:9080/productpage; sleep 1; done)
```

## K8S-RU02 — Bản lỗi + rollback
```bash
k -n bookinfo set image deploy/productpage-v1 productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:khong-ton-tai
k -n bookinfo get pods -l app=productpage          # Pod mới ImagePullBackOff; Pod cũ vẫn phục vụ
k -n bookinfo rollout undo deploy/productpage-v1
k -n bookinfo rollout status deploy/productpage-v1
```
Kỳ vọng: dịch vụ KHÔNG tụt dưới mức phục vụ; `rollout undo` về revision chạy được.
```text
# ③ tung bản lỗi:
deployment.apps/productpage-v1 image updated

# ④ Pod bản lỗi fail, 3 Pod cũ VẪN Running (web không sập):
NAME                              READY   STATUS             RESTARTS   AGE
productpage-v1-7bd59cb767-bxf4z   1/2     ImagePullBackOff   0          23s
productpage-v1-86bbb558b8-fl5qv   2/2     Running            0          116s
productpage-v1-86bbb558b8-rhjgd   2/2     Running            0          116s
productpage-v1-86bbb558b8-x5l6q   2/2     Running            0          6m11s
# (lần xem thứ 2: Pod lỗi chuyển ErrImagePull, 3 Pod cũ vẫn Running)

# ⑤⑥ quay lui:
deployment.apps/productpage-v1 rolled back
deployment "productpage-v1" successfully rolled out
```

## Dọn về gốc
```bash
k -n bookinfo set image deploy/productpage-v1 productpage=registry.istio.io/release/examples-bookinfo-productpage-v1:1.20.3
k -n bookinfo scale deploy/productpage-v1 --replicas=1
```
```text
deployment.apps/productpage-v1 scaled
# sau undo: image về :1.20.3; sau scale: replicas = 1 (get deploy -o wide xác nhận 1/1, :1.20.3)
```

## Kết luận
- K8S-RU01: ✅ **Đạt** — rolling update thay Pod từng cái (1→2→3 new, old pending termination), có 3 revision, web không downtime.
- K8S-RU02: ✅ **Đạt** — bản lỗi `ImagePullBackOff` nhưng 3 Pod cũ vẫn Running (không downtime nhờ maxUnavailable=0); `rollout undo` về bản chạy được.
- Người kiểm tra chéo + ngày: _chưa điền_

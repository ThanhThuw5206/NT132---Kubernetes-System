# Trạng thái TV3 — Calico, UC04 và UC05

## Calico Ingress Gateway cho Bookinfo — 22/12/2026

Triển khai commit `05aa8fb` từ nhánh `tv3/uc05-access-log-sidecar` trên cụm Google Cloud NT132. GatewayClass `nt132-bookinfo` có `Accepted=True`, Gateway `bookinfo` có `Programmed=True` và HTTPRoute có `Accepted=True`, `ResolvedRefs=True`.

- Qua port-forward tới Service Envoy, `GET /productpage` trả HTTP 200 và có cả `Reviewer1`, `Reviewer2`.
- UC05 ghi đúng một lượt thành công theo nhãn `gateway-1797952293`.
- NodePort `30080` trên cả hai worker trả HTTP 200. UID và cấu hình của Service `productpage` được giữ nguyên.

Xem [runbook mở đường qua gateway](../tv3-runbook.md#thử-calico-ingress-gateway-cho-bookinfo).

Sau khi kiểm chứng ingress, nhóm áp [NetworkPolicy `ratings-from-reviews`](../../network/policies/bookinfo-ratings.yaml). Trước khi áp policy, Pod `productpage` gọi trực tiếp `ratings:9080` được HTTP 200. Sau khi áp, kết nối đó hết thời gian chờ, còn luồng qua gateway tới `reviews` vẫn nhận được hai mức đánh giá 5 và 4 sao từ `ratings`. Rancher Ready và `tigerastatus/gatewayapi` Available trong phiên thử.

## UC05 sidecar — đã triển khai và kiểm chứng trên cloud

Phiên cloud: 2026-12-22T01:18:15+07:00 đến 01:36:25+07:00, theo session.json (Asia/Ho_Chi_Minh).
Người dùng đã chọn chuyển từ proxy bookinfo-visits sang sidecar và giữ dữ liệu/cấu hình cũ để rollback.
Source tại nhánh tv3/uc05-access-log-sidecar; [runbook](../tv3-runbook.md), [bàn giao](../tv3-handover.md).

| Phần kiểm chứng | Kết quả thực tế |
|---|---|
| ST01/ST02 PostgreSQL | Pod thay mới; cùng PVC/PV; 3 dòng và fingerprint 3\|754c1403898fb23a108308482ac9650d không đổi |
| SC01 | 5 GET /productpage thật và 2 health check cùng nhãn; báo cáo chỉ có 5 yêu cầu, đều HTTP 200 |
| CJ01 | Job báo cáo hôm nay, đúng 5 yêu cầu của nhãn lượt |
| CJ02 | Controller tự tạo Job từ CronJob demo mỗi phút; có owner UID và scheduled timestamp 01:23:00+07:00 |
| CJ03 | Receiver URL lỗi làm Job Failed, không in hoàn tất; đây là lỗi đối chứng có chủ đích |
| PVC log | Receiver đổi Pod UID; giữ PVC/PV và đủ 5 sự kiện đã nhận |
| Sau rollout/HPA | 5 sự kiện có nhãn vẫn giữ nguyên dù các Pod ứng dụng cũ đã bị thay |
| UC01–UC03 hồi quy | Rollout/rollback, restart do SIGTERM, tạo lại Pod và HPA 1 → 5 → 1 đạt |
| Website sau hồi quy | Hai worker :30080 trả HTTP 200, đủ Reviewer1/Reviewer2 |
| Nền tảng | CoreDNS/Rancher rollout Ready; 61 kiểm thử laptop đạt |

Không suy ra zero downtime hoặc số người dùng duy nhất từ các kết quả trên. Kiểm tra SIGTERM chứng minh
restart tiến trình, không tự nó chứng minh liveness probe thất bại. Xác nhận cá nhân và ký chéo độc lập còn chờ.

## Cấu hình giữ lại và nguồn bằng chứng mới

- Service productpage giữ UID/ClusterIP/NodePort 30080; selector chuyển từ app=bookinfo-visits sang
  app=productpage, targetPort 9081 của native sidecar access-logger, chuyển tiếp đến app 9080.
- Receiver lưu trên PVC access-log-data, UID 5e6c6f6e-fc9f-4c8e-8a9b-fecd30dd10ac, Bound.
- Proxy bookinfo-visits còn nguyên Deployment/ConfigMap, replica=0. Giữ PostgreSQL/PVC, bảng, role và Secret cũ.
  Bảng bookinfo_page_views lúc đầu có 0 dòng, sau có 4 dòng phát sinh khi kiểm tra đường web cũ; không bị xóa.
- Hai CronJob cũ daily-sales-report và daily-bookinfo-visits đã suspend=true. Chỉ daily-access-report
  dùng cho UC05 mới. Lịch sử cũ không tự nhập vào SQLite hay trộn với số liệu sidecar.
- HPA ban đầu được phục hồi với min=1, max=5, target CPU 50%; metric chuyển sang ContainerResource
  cho container productpage. Không giữ bộ tạo tải thử. Image ứng dụng về 1.20.3.
- Backup riêng trên cp-01: /var/backups/nt132-uc05/20261221T182044Z, quyền thư mục 0700.
  Có cấu hình Service/Deployment/ConfigMap/HPA/CronJob và bản dữ liệu cũ tại thời điểm kiểm tra;
  Secret vận hành không đưa vào Git. PVC local-path vẫn phụ thuộc node/đĩa, chưa có HA/backup tự động.

Raw lưu trên laptop trong .generated/tv3-sidecar-cloud-20261221T181815Z (ignored):

- cloud-evidence.tar.gz — SHA256 2b8fcfbafbfd5e54db60f693c2b7c211ab8807ef2122ed254fde7cfe4d9611bd.
- source.tar.gz — SHA256 3b7eb885295a6ba013e5897dae08aa66f5d203bab5981900fac845d63251739b; source ban đầu 6c066dd.
- .cloud-evidence/tv3/result.json: lượt tv3-1221182154-7c2c9bb4, 6 kiểm tra true, passed=true, cleanup_errors=[].
- .cloud-evidence/runtime-repair-sha256.json ghi code thực chạy sau sửa baseline HPA về 1 Pod;
  scripts/tv1-crosscheck.sh có SHA256 b903b54e57ee21155b25870007c3f908e0c1842d9e6fcfa67052de0eda7d5b30.
- legacy-cronjobs.json là bằng chứng bổ sung ngoài archive, ghi suspend của cả hai lịch cũ;
  SHA256 567c624fa005e0b962151574c9833c9863b3eb836bbd4e3205c1363d555ab6c2.
- uc01-uc03-regression.log giữ toàn bộ hồi quy. HPA bắt đầu từ 1 Pod, CPU tăng đến 269% so với request,
  desired replicas lên 5; khi tắt tải, CPU về thấp và replicas về 1 sau thời gian ổn định.
- Lượt .generated/tv3-sidecar-cloud-20261221T180918Z dừng ở guard phát hiện proxy khác, chưa đổi ứng dụng,
  và đã tắt VM; không tính là lượt triển khai thành công.

## VM cuối phiên sidecar

Đã xác nhận cp-01, wk-01, wk-02 đều TERMINATED lúc 2026-12-22T01:36:25+07:00.
Đây là mốc xác minh của phiên, không phải cơ chế tự tắt cho các buổi sau. Không xóa PVC để nghỉ lab.
Các phần bên dưới là bằng chứng lịch sử trước khi chuyển UC05 sang sidecar.

## Bằng chứng lịch sử — trước khi chuyển UC05 sang sidecar

Cập nhật 04/12/2026 (Asia/Saigon). Nguồn kiểm chứng: main 77de448 và bộ thay đổi Calico-only; đối chiếu hash source runtime ở phần bằng chứng bên dưới. Slide được bỏ qua theo yêu cầu.

## Kiến trúc đã kiểm chứng

- Đã gỡ ba Helm release Istio, namespace istio-system, 15 CRD Istio, các proxy/webhook và RBAC addon liên quan.
- Calico/tigerastatus Available, không Degraded. CoreDNS/Rancher hoạt động; Rancher /ping trả pong khi xác minh đúng CA.
- productpage Service UID b3f0c3f5-2e09-4341-bc92-962f2b7f63d3, ClusterIP 10.99.71.168 giữ nguyên; trực tiếp NodePort 30080 → 9080, externalTrafficPolicy Cluster.
- Hai worker HTTP 200, hai reviewer, 9 sao; public http://34.158.63.165:30080/productpage cũng HTTP 200, LB hai backend healthy.
- Không cần đổi frontend LB hoặc mở rộng firewall. metrics-server và local-path được giữ.

## TV3 đã thực hiện

| Việc | Kết quả |
|---|---|
| ST01/ST02: dữ liệu qua lần thay Pod, cùng PVC/PV | Đạt, xem [UC04](TV3-UC04-postgres.md) |
| CJ01: báo cáo đúng ngày và số liệu | Đạt, xem [UC05](TV3-UC05-cronjob.md) |
| CJ02: CronJob được controller tự kích hoạt | Đạt, có owner UID và scheduled timestamp |
| CJ03: lỗi DB phải làm Job Failed | Đạt |
| Dọn dữ liệu và tài nguyên thử | Không lỗi, giữ dữ liệu gốc |
| Báo cáo và ôn bảo vệ | [Đã soạn](../tv3-bao-cao.md) |
| Hướng dẫn và bàn giao | [Runbook](../tv3-runbook.md), [bàn giao](../tv3-handover.md) |
| Offline unit/source/Bash/PowerShell/SDK | Đạt, 54 tests |
| Hồi quy sau bỏ mesh | Đạt theo script đối chứng; log có cả lượt lỗi và chạy lại |

Kết quả kỹ thuật do Codex trong phiên TV3 thực thi, không tự ký thay cá nhân TV3 hoặc người kiểm tra chéo. Chờ TV1/TV2 xác nhận độc lập và điền người ký/ngày giờ. Nội dung học đã chuẩn bị; người thuyết trình cần tự ôn. Slide ngoài phạm vi.

## Bằng chứng và source thật

- UC04/UC05: 2026-12-04T22:50:49+07:00 — 2026-12-04T22:52:08+07:00; lượt tv3-1204155049.
- Raw: .generated/tv3-calico-20261204-adopt/cloud-evidence.tar.gz; SHA256: c4765f471587e793c7c51c33c6e6cead6c315d9b85852f02da51dec1f77434b7.
- Lượt source truyền ban đầu ở .generated/tv3-calico-20261204-run5/source-sha256.json; các sửa runtime ghi trong .cache/runtime-repair-sha256.json của archive.
- .cache/final-architecture.json của archive và architecture-audit.log chứng minh bỏ mesh/giữ Calico; runtime hashes cần đối chiếu với file local thực chạy.
- Các lượt migration từng dừng ở guard/thiếu module/cờ CLI và chờ NodePort; đã sửa, giữ log gốc ở các thư mục run-* và adopt. Không ghi mọi lượt đều thành công.
- Hồi quy từng gặp chọn Pod đang Terminating sau rollback; đã sửa selector chọn Pod Ready không có deletionTimestamp và chạy lại. Xem crosscheck-*.log; không sửa ngày/source bằng chứng 03/12.
- Gói source bàn giao là overlay trên main 77de448, có manifest/hash; không chứa cache đăng nhập, key, kubeconfig hoặc Secret vận hành.

## VM cuối phiên

Đã xác minh đủ cp-01, wk-01, wk-02 TERMINATED. Thời điểm chốt: 2026-12-04T23:08:28+07:00

## Lịch sử trước chuyển đổi

Kết quả mesh/Service tháng 11 nằm trong Git tại commit 77de448, file docs/evidence/TV3-status.md, cùng raw .generated cũ trên laptop. Không dùng các ca Istio/mTLS cũ làm checklist nghiệm thu năm UC hiện tại. Không xóa stash/backup cũ.

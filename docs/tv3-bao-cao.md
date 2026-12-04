# TV3 — Lưu trữ bền vững và tác vụ theo lịch

## 1. Mục tiêu và phạm vi

Đồ án kiểm chứng năm chức năng lõi Kubernetes trên ba VM Compute Engine tự dựng bằng kubeadm. Calico cung cấp mạng Pod, CoreDNS cung cấp DNS Service, Rancher hỗ trợ quản trị. Bản triển khai hiện tại chọn Calico và loại bỏ Istio; website Bookinfo đi trực tiếp qua Service NodePort của productpage, không qua service mesh.

TV3 phụ trách UC04 (PostgreSQL chạy bằng StatefulSet và sử dụng PVC/PV) và UC05 (CronJob tạo Job tổng hợp doanh thu). Các tình huống dùng namespace shop-db, không chèn proxy. TV1 cung cấp StorageClass local-path và metrics-server; TV2 dùng Bookinfo cho rolling update, tự phục hồi và HPA.

Bảng sales là dữ liệu mô phỏng do nhóm tạo để kiểm chứng lưu trữ và tác vụ theo lịch. Bookinfo hiện không phát sinh đơn hàng hoặc ghi vào bảng này; không trình bày đây là hệ thống doanh thu thương mại đã tích hợp hoàn chỉnh.

## 2. UC04 — Giữ dữ liệu qua lần thay Pod

Pod là tài nguyên có thể bị xóa và tạo lại. Dữ liệu chỉ ghi trong lớp ghi của container không có bảo đảm tồn tại qua lần thay container; emptyDir tồn tại theo vòng đời Pod và bị mất khi Pod bị loại bỏ. Vì vậy, cơ sở dữ liệu cần một nơi lưu trữ có vòng đời tách khỏi Pod.

PersistentVolume (PV) mô tả tài nguyên lưu trữ. PersistentVolumeClaim (PVC) là yêu cầu sử dụng tài nguyên đó. StorageClass mô tả cách cấp phát; local-path-provisioner tạo lưu trữ trên đĩa của một node trong lab. Khi Pod postgres-0 được tạo lại, StatefulSet gắn lại PVC data-postgres-0 để đọc dữ liệu cũ.

StatefulSet còn cung cấp tên và danh tính ổn định theo thứ tự, ví dụ postgres-0, cùng volumeClaimTemplates để quản lý yêu cầu lưu trữ theo từng Pod. Headless Service postgres hỗ trợ tên DNS ổn định. StatefulSet phù hợp cho ví dụ cơ sở dữ liệu này, nhưng **không phải chỉ StatefulSet mới dùng được PVC**: Deployment cũng có thể gắn PVC. Dữ liệu bền vững đến từ cách cấu hình và giữ PV/PVC, không chỉ từ tên loại workload.

Các thành phần chính:

| Thành phần | Cấu hình |
|---|---|
| Namespace | shop-db |
| Workload | StatefulSet postgres, một replica |
| Pod | postgres-0 |
| Service | Headless Service postgres, TCP 5432 |
| PVC | data-postgres-0, yêu cầu 1 GiB, ReadWriteOnce |
| StorageClass | local-path, WaitForFirstConsumer |

Kiểm chứng ST01 so sánh dữ liệu trước và sau khi xóa Pod, đồng thời kiểm tra Pod UID đã đổi. ST02 kiểm tra PVC UID và tên PV không đổi, PVC vẫn Bound. Bộ kiểm tra mới so sánh số dòng cùng fingerprint của toàn bộ dữ liệu thay vì chỉ thấy tên Pod giống nhau hoặc chỉ đếm một vài dòng.

Giới hạn: local-path phụ thuộc đĩa và node chứa dữ liệu. Thử nghiệm này chứng minh khả năng phục hồi sau khi thay Pod trên hạ tầng lưu trữ còn nguyên, **không chứng minh HA, phục hồi khi mất VM/đĩa, hay thay thế backup**. Không xóa namespace, PVC hoặc PV để mô phỏng xóa Pod.

## 3. UC05 — Báo cáo doanh thu theo lịch

Job quản lý một lần chạy đến khi hoàn thành. CronJob quản lý lịch tạo những Job đó. CronJob daily-sales-report chạy lúc 01:00 theo Asia/Ho_Chi_Minh, đọc bảng sales và tổng hợp **ngày hôm trước theo giờ Việt Nam**. Job chạy trong shop-db và gọi PostgreSQL bằng tên Service postgres.

SQL dùng khoảng thời gian nửa kín: từ 00:00 ngày báo cáo, có bao gồm mốc đầu, đến trước 00:00 ngày tiếp theo. Cách này tránh lấy lẫn dữ liệu ngày khác và tránh đếm trùng mốc cuối. PGOPTIONS đặt múi giờ phiên PostgreSQL thành Asia/Ho_Chi_Minh; timeZone của CronJob chỉ điều khiển lịch tạo Job, không tự thay đổi múi giờ truy vấn SQL.

concurrencyPolicy: Forbid tránh các lần theo lịch của cùng CronJob chạy chồng nhau. backoffLimit giới hạn số lần thử lại; activeDeadlineSeconds giới hạn thời gian một Job. Script dùng set -eu và psql -X -v ON_ERROR_STOP=1 để lỗi truy vấn làm tác vụ thất bại, thay vì bị dòng thông báo thành công ở cuối che mất.

Các ca kiểm chứng:

| Ca | Cách chứng minh |
|---|---|
| CJ01 | Tạo Job thủ công từ mẫu CronJob; kiểm tra ngày, số đơn và tổng tiền đúng với dữ liệu đối chứng |
| CJ02 | Tạo CronJob demo tên riêng, lịch mỗi phút; đợi controller tự tạo Job, kiểm tra owner UID, lastScheduleTime và scheduled timestamp |
| CJ03 bổ sung | Dùng Job đối chứng riêng gọi database không tồn tại; Job phải Failed và không in thông báo hoàn tất |
| Lọc ngày | Thêm dữ liệu thử ngày hôm trước, hôm nay và hai ngày trước; báo cáo chỉ cộng đúng ngày hôm trước |

Dữ liệu thử có tiền tố riêng cho mỗi lượt. Sau kiểm tra, bộ chạy xóa đúng dữ liệu và tài nguyên do lượt đó tạo, rồi so sánh lại fingerprint dữ liệu ban đầu. CronJob gốc, StatefulSet, PVC và dữ liệu có sẵn được giữ lại. Kết quả chạy tay chỉ chứng minh chương trình của Job; chỉ CJ02 mới bổ sung bằng chứng controller thực sự tạo Job theo lịch.

## 4. Vì sao giữ Calico và bỏ Istio

Calico đang triển khai mạng Pod giữa các VM, là nền cho kết nối website và cơ sở dữ liệu. Istio bổ sung service mesh, mTLS và điều khiển lưu lượng, nhưng không phải điều kiện để kiểm chứng năm chức năng Kubernetes đã chọn. Loại bỏ mesh giúp quy kết kết quả cho Deployment, kubelet, HPA, StatefulSet/PVC và CronJob rõ hơn, giảm thành phần cần vận hành và giải thích.

Bookinfo vẫn sử dụng image từ nguồn upstream Istio. Tên registry và ISTIO_VERSION trong source lock chỉ ghi nguồn gốc ứng dụng, không đồng nghĩa cụm đang chạy Istio. metrics-server được giữ vì HPA cần Resource Metrics API; Kiali và bộ Prometheus addon chỉ phục vụ mesh cũ được loại khỏi kiến trúc hiện tại. Rancher sử dụng ingress Traefik riêng, độc lập với gateway Istio đã bỏ.

## 5. Câu hỏi bảo vệ

**Xóa Pod thì dữ liệu còn vì StatefulSet hay PVC?** PV/PVC tách vòng đời dữ liệu khỏi Pod; StatefulSet giúp gắn đúng yêu cầu lưu trữ theo danh tính Pod ổn định.

**Deployment có chạy DB được không?** Có thể gắn PVC, nhưng StatefulSet thể hiện danh tính và lưu trữ gắn với từng Pod rõ hơn. Không dùng ví dụ Deployment + emptyDir để kết luận mọi Deployment đều mất dữ liệu.

**Tại sao tên postgres-0 giống nhau vẫn chưa đủ chứng minh?** Tên có thể được tái sử dụng. Cần thấy Pod UID đổi, PVC/PV giữ nguyên và dữ liệu trước/sau khớp.

**CronJob khác Job thế nào?** CronJob đặt lịch; Job là một lần chạy cụ thể. Tạo Job thủ công từ CronJob không chứng minh bộ lập lịch đã kích hoạt.

**01:00 giờ Việt Nam có làm SQL dùng giờ Việt Nam không?** Không. Lịch dùng timeZone; truy vấn dùng múi giờ phiên PostgreSQL, được đặt riêng bằng PGOPTIONS.

**Job Complete có đủ chứng minh báo cáo đúng không?** Chưa. Cần kiểm tra nội dung, số liệu, ngày báo cáo và ca lỗi để tránh thành công giả.

**Có phải dữ liệu đã được backup hoặc có HA?** Chưa. local-path và một replica chỉ đáp ứng phạm vi thử thay Pod khi node/đĩa còn hoạt động.

## 6. Tái hiện và bằng chứng

Lệnh, điều kiện chạy, dọn tài nguyên: [runbook TV3](tv3-runbook.md). Kết quả thật ghi tại [UC04](evidence/TV3-UC04-postgres.md), [UC05](evidence/TV3-UC05-cronjob.md) và [trạng thái TV3](evidence/TV3-status.md). Không dùng phần mô tả thiết kế này thay output cloud hoặc chữ ký kiểm tra chéo.

Tham khảo: [StatefulSet](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/), [PersistentVolume](https://kubernetes.io/docs/concepts/storage/persistent-volumes/), [CronJob](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/), [psql](https://www.postgresql.org/docs/16/app-psql.html).

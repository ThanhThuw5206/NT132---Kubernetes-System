# TV3 — Lưu trữ bền vững và tác vụ theo lịch

## 1. Mục tiêu và phạm vi

Đồ án kiểm chứng năm chức năng lõi Kubernetes trên ba VM Compute Engine tự dựng bằng kubeadm. Calico cung cấp mạng Pod, CoreDNS cung cấp DNS Service, Rancher hỗ trợ quản trị. Bản triển khai hiện tại chọn Calico và loại bỏ Istio; website Bookinfo đi trực tiếp qua Service NodePort của productpage, không qua service mesh.

TV3 phụ trách UC04 (PostgreSQL StatefulSet/PVC trong shop-db) và UC05 (sidecar ghi nhận truy cập Bookinfo, CronJob báo cáo trong bookinfo). TV1 cung cấp local-path và metrics-server; TV2 dùng Bookinfo cho rolling update, tự phục hồi và HPA. UC05 đã được triển khai/kiểm chứng cloud cùng hồi quy UC01–UC03; bằng chứng và trạng thái ký chéo tại TV3-status.

Bảng sales là dữ liệu mô phỏng cho lưu trữ UC04. Bookinfo không phát sinh đơn hàng vào bảng này. UC05 mới lấy sự kiện HTTP thật tới GET /productpage thay cho dữ liệu doanh thu; số yêu cầu HTTP không phải số người dùng duy nhất.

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

## 3. UC05 — Sidecar và báo cáo truy cập theo lịch

Khi bật UC05, Service productpage chuyển yêu cầu đến cổng 9081 của sidecar access-logger, rồi sidecar
chuyển tiếp đến ứng dụng localhost:9080 trong cùng Pod. Sidecar ghi nhận GET /productpage gồm thời điểm,
HTTP status, Pod và event ID; không lưu cookie, query string, IP hay nội dung đăng nhập. Health check và
static không được cộng. Đây là sidecar của nhóm, không phải Istio.

Sidecar nằm trong initContainers với restartPolicy Always, khởi động trước và dừng sau container ứng dụng.
Sự kiện được xếp hàng trên emptyDir và gửi tới Service access-log-store. Receiver gom log từ các replica,
ghi SQLite trên PVC riêng access-log-data. Event ID tránh đếm trùng khi gửi lại. Các container dùng lại
image productpage có Python và chỉ dùng standard library; không sửa source upstream hay schema PostgreSQL.

CronJob daily-access-report chạy 01:00 Asia/Ho_Chi_Minh. Mỗi Job đọc báo cáo ngày hôm trước từ receiver,
in JSON ra log: tổng yêu cầu, số HTTP 2xx/3xx, lỗi 4xx, lỗi 5xx và số yêu cầu theo Pod. Ngày được tính
theo UTC+7 trong chương trình; timeZone của CronJob chỉ điều khiển lịch. REPORT_DATE cho phép Job riêng
kiểm tra hoặc chạy lại một ngày cụ thể. Báo cáo là thao tác đọc, chạy lại không nhân đôi sự kiện.

concurrencyPolicy Forbid hạn chế chạy chồng; backoffLimit giới hạn thử lại; activeDeadlineSeconds giới hạn
thời gian Job. Receiver lỗi hoặc báo cáo sai định dạng/ngày làm chương trình thoát lỗi, không in hoàn tất.
Deadline chạy trễ là 1 giờ, không bảo đảm chạy bù mọi lịch khi cụm tắt dài ngày.

| Ca | Cách kiểm chứng đã thực hiện trên cloud |
|---|---|
| SC01 | Gửi 5 yêu cầu thật tới productpage và 2 health check cùng nhãn lượt; receiver chỉ đếm 5 |
| CJ01 | Job riêng đặt ngày hôm nay/nhãn lượt, báo cáo khớp các yêu cầu SC01 |
| CJ02 | CronJob demo mỗi phút; kiểm owner UID, lastScheduleTime, scheduled timestamp và ngày hôm trước |
| CJ03 | Job riêng gọi receiver URL lỗi phải Failed, không in hoàn tất |

Fixtures laptop kiểm ranh giới 00:00 Việt Nam, ngày không có dữ liệu, nhiều Pod, retry và đọc lại đĩa;
không thay bằng chứng truy cập thật. Bộ kiểm chứng cloud chỉ dọn Job/CronJob thuộc lượt thử, giữ log HTTP
thật có run_id và không thay dữ liệu PostgreSQL UC04.

Giới hạn: sự kiện chưa gửi trong emptyDir có thể mất khi Pod bị xóa hoặc VM hỏng. PVC local-path của
receiver phụ thuộc node/ổ đĩa, chưa có HA, backup hay dọn log tự động. Cần đo lại ảnh hưởng của sidecar
tới website bằng số liệu hiệu năng riêng nếu cần đánh giá định lượng. Các thao tác UC01–UC03 đã được hồi quy trên cụm; chưa có kết quả đo liên tục về p95 hoặc tỷ lệ lỗi của lần rollout.

## 4. Vì sao giữ Calico và bỏ Istio

Calico cung cấp mạng Pod giữa các VM cho website, cơ sở dữ liệu và gửi log UC05. Istio không phải điều kiện để kiểm chứng các chức năng đã chọn. Sidecar logging UC05 không đưa Istio/mTLS/Kiali trở lại cụm. HPA dùng ContainerResource để đo riêng CPU container productpage, tránh tài nguyên logger làm thay đổi ngưỡng ứng dụng.

Bookinfo vẫn sử dụng image từ nguồn upstream Istio. Tên registry và ISTIO_VERSION trong source lock chỉ ghi nguồn gốc ứng dụng, không đồng nghĩa cụm đang chạy Istio. metrics-server được giữ vì HPA cần Resource Metrics API; Kiali và bộ Prometheus addon chỉ phục vụ mesh cũ được loại khỏi kiến trúc hiện tại. Rancher sử dụng ingress Traefik riêng, độc lập với gateway Istio đã bỏ.

## 5. Câu hỏi bảo vệ

**Xóa Pod thì dữ liệu còn vì StatefulSet hay PVC?** PV/PVC tách vòng đời dữ liệu khỏi Pod; StatefulSet giúp gắn đúng yêu cầu lưu trữ theo danh tính Pod ổn định.

**Deployment có chạy DB được không?** Có thể gắn PVC, nhưng StatefulSet thể hiện danh tính và lưu trữ gắn với từng Pod rõ hơn. Không dùng ví dụ Deployment + emptyDir để kết luận mọi Deployment đều mất dữ liệu.

**Tại sao tên postgres-0 giống nhau vẫn chưa đủ chứng minh?** Tên có thể được tái sử dụng. Cần thấy Pod UID đổi, PVC/PV giữ nguyên và dữ liệu trước/sau khớp.

**CronJob khác Job thế nào?** CronJob đặt lịch; Job là một lần chạy cụ thể. Tạo Job thủ công từ CronJob không chứng minh bộ lập lịch đã kích hoạt.

**01:00 giờ Việt Nam có tự làm chương trình dùng giờ Việt Nam không?** Không. CronJob dùng timeZone cho lịch; chương trình UC05 tự chuyển thời điểm sự kiện và tính ngày báo cáo theo UTC+7.

**Job Complete có đủ chứng minh báo cáo đúng không?** Chưa. Cần kiểm tra nội dung, số liệu, ngày báo cáo và ca lỗi để tránh thành công giả.

**HPA giảm Pod có làm mất log không?** Sự kiện receiver đã xác nhận nằm trên PVC riêng. Sự kiện chưa gửi còn trong Pod có thể mất nếu Pod bị xóa trước khi chuyển thành công; không tuyên bố giữ được mọi log trong mọi sự cố.

**Có phải dữ liệu đã được backup hoặc có HA?** Chưa. local-path và một replica chỉ đáp ứng phạm vi thử thay Pod khi node/đĩa còn hoạt động.

## 6. Tái hiện và bằng chứng

Lệnh, điều kiện chạy, dọn tài nguyên: [runbook TV3](tv3-runbook.md). Kết quả thật ghi tại [UC04](evidence/TV3-UC04-postgres.md), [UC05](evidence/TV3-UC05-cronjob.md) và [trạng thái TV3](evidence/TV3-status.md). Không dùng phần mô tả thiết kế này thay output cloud hoặc chữ ký kiểm tra chéo.

Tham khảo: [StatefulSet](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/), [PersistentVolume](https://kubernetes.io/docs/concepts/storage/persistent-volumes/), [CronJob](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/), [sidecar](https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/), [HPA ContainerResource](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/#container-resource-metrics).

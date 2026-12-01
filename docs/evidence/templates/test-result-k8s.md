# Mẫu kết quả kiểm thử — UC chức năng lõi Kubernetes

Đây là mẫu chung cho các ca UC01–UC05 (rolling update, self-healing, HPA, StatefulSet, CronJob). Sao chép sang file evidence của UC tương ứng rồi điền. **Không** đưa Secret/token/kubeconfig vào bằng chứng.

| Trường | Giá trị |
|---|---|
| UC / mã ca | VD: UC01 / K8S-RU01 |
| Trạng thái | Chưa chạy / Đạt / Chưa đạt / Bị chặn |
| Người chạy / người kiểm tra chéo | Chưa điền / Chưa điền |
| Commit source / thay đổi local | Chưa điền |
| Thời gian bắt đầu–kết thúc + múi giờ | Chưa điền (UTC+07:00 hoặc ghi rõ UTC) |
| Context / namespace | Chưa điền |
| Đối tượng K8s thao tác | VD: deploy/productpage-v1, hpa/productpage |
| Trạng thái "mong muốn" trước ca | VD: replicas=3, image :1.20.3, revision N |
| Lệnh đã chạy | Chưa điền |
| Kết quả mong đợi | Chưa điền |
| Kết quả thực tế (stdout/stderr/exit) | Chưa chạy |
| Số đo then chốt | replicas trước→sau · revision cũ→mới · %CPU đỉnh · RESTARTS · count(*) — tùy UC |
| Bằng chứng dịch vụ không gián đoạn | VD: web `/productpage` trả 200 suốt quá trình (log/ảnh) |
| Hoàn tác / phục hồi | Lệnh dọn + kết quả về gốc |
| Người khác chạy lại / khác biệt | Chưa chạy |

Chỉ đổi sang **Đạt** khi có kết quả thực và người thứ hai chạy lại được. Ghi **Bị chặn** kèm đầu vào còn thiếu; ghi **Chưa đạt** kèm log lỗi và cách khôi phục.

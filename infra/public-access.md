# Đường web Calico-only — NodePort và Cloud LB

## Thông số hiện tại

| Thành phần | Giá trị |
|---|---|
| Service | productpage, namespace bookinfo |
| Selector | app=productpage ở baseline, app=bookinfo-visits sau khi cài UC05 |
| Service port / targetPort | 9080 / 9080 |
| NodePort / externalTrafficPolicy | 30080 / Cluster |
| ClusterIP / UID giữ nguyên | 10.99.71.168 / b3f0c3f5-2e09-4341-bc92-962f2b7f63d3 |
| Hai worker | 10.20.0.11, 10.20.0.12 |
| Frontend | nt132-web-forward, 34.158.63.165:30080 |
| Backend / instance group | nt132-web-backend / nt132-workers |
| Trang kiểm tra | /productpage |

Trình duyệt đi qua cloud LB TCP 30080 đến NodePort productpage trên worker. Khi cài UC05, NodePort chuyển tiếp đến bộ ghi lượt, rồi qua Service nội bộ productpage-origin đến Pod Bookinfo. TV1 tiếp tục quản lý Terraform, LB và giới hạn nguồn truy cập.

## Kiểm chứng ngày 04/12/2026

Hai worker trả HTTP 200, đủ hai reviewer và 9 sao. Từ laptop, http://34.158.63.165:30080/productpage trả HTTP 200 và cả hai backend HEALTHY. Các kết quả này ghi khi VM đang chạy; sau khi tắt VM, web không phục vụ cho đến lần bật cụm tiếp theo.

TCP healthy chỉ chứng minh nhận kết nối; phải kiểm nội dung HTTP riêng. Không dùng cổng 9080 thay cổng frontend 30080: 9080 là cổng Service/Pod trong cluster.

## Dựng mới và chuyển cụm cũ

Dựng mới bằng scripts/prepare-bookinfo.py, apply namespace-baseline.json và workloads.json từ đúng thư mục kết quả. Với cụm có Istio, theo [runbook TV3](../docs/tv3-runbook.md) và scripts/11-migrate-calico-only.sh; nhả cổng gateway cũ trước khi gán NodePort 30080 cho productpage. Không đặt hai Service cùng một NodePort.

LB hiện có có thể giữ nguyên vì vẫn nhắm TCP 30080 trên hai worker. Nếu dựng hạ tầng mới, TV1 dùng cấu hình Terraform đã review, kiểm health check và CIDR nguồn trước apply. Không mở Rancher hoặc PostgreSQL ra Internet để sửa lỗi web.

## Laptop dùng tunnel

Trên cp-01 chạy bash scripts/09-port-forward.sh app (8080 → productpage:9080). Laptop mở tunnel TCP 8080 qua IAP/SSH và truy cập http://localhost:8080/productpage. Rancher tiếp tục dùng tunnel 8443 và Traefik riêng.

Bằng chứng và source runtime: [TV3-status](../docs/evidence/TV3-status.md). Số đo gateway trước đây lưu trong Git commit 77de448.

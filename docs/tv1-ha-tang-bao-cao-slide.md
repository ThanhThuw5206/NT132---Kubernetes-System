# TV1 — Hạ tầng Kubernetes và nội dung trình bày

## Phần báo cáo

Nhóm triển khai Kubernetes bằng `kubeadm` trên ba máy ảo Google Compute Engine thay vì dùng dịch vụ Kubernetes được quản lý. `cp-01` (10.20.0.10) giữ control plane gồm API server, scheduler, controller manager và etcd; `wk-01` (10.20.0.11) và `wk-02` (10.20.0.12) chạy workload. Ba VM cùng subnet `10.20.0.0/24`. Cấu hình này chứng minh được quá trình tự dựng và quản trị cụm, nhưng một control plane không có tính sẵn sàng cao.

Terraform tạo VPC, subnet, địa chỉ nội bộ cố định, VM và firewall. SSH quản trị đi qua Google Cloud IAP, API server TCP 6443 chỉ nhận từ các node trong lab. TCP 10250 mở từ node đến node để metrics-server liên lạc với kubelet; VXLAN UDP 4789 phục vụ mạng Pod giữa các VM. Public load balancer là tùy chọn và không cần cho các ca kiểm thử chức năng lõi.

Script bootstrap cài containerd, kubelet, kubeadm, kubectl, khởi tạo control plane rồi join hai worker. Calico cấp mạng Pod trên dải `10.244.0.0/16` qua VXLAN và cho phép kiểm thử NetworkPolicy. Sau khi ba node Ready, TV1 cài metrics-server để HPA lấy CPU từ Metrics API; chứng chỉ kubelet của lab cần `--kubelet-insecure-tls`. Metrics-server được ghim ở cp-01 và có toleration cho taint control plane. Local-path-provisioner tạo StorageClass `local-path` cho PVC của PostgreSQL. PV local nằm trên đĩa của node, nên đây là bằng chứng về tính bền vững qua vòng đời Pod, không phải giải pháp chịu mất node.

Các lệnh kiểm tra nền: `kubectl get nodes -o wide`, `kubectl get tigerastatus`, `kubectl top nodes`, `kubectl get sc local-path`, và `kubectl -n local-path-storage get deploy`. Lưu output thật cùng commit triển khai, ngày giờ, người chạy; tránh chụp token join hoặc Secret.

## Dàn ý slide TV1

1. **Kiến trúc:** 3 VM, IP/role, subnet, Pod/Service CIDR; dùng sơ đồ `usecases/diagrams/deployment-architecture.puml` sau khi render.
2. **Dựng cụm:** Terraform → containerd/kubeadm → join worker → Calico → ba node Ready.
3. **Firewall:** IAP 22, API 6443, kubelet 10250 node→node, VXLAN 4789; nêu phạm vi nguồn và đích.
4. **Điều kiện nền UC:** metrics-server/`kubectl top` cho HPA; `local-path`/PVC cho StatefulSet.
5. **Đối chứng:** ảnh hoặc output ba node Ready, `top nodes`, StorageClass và kết quả ký chéo các ca UC. Chỉ thêm slide kết quả khi đã chạy lại thật.

## Phiếu đối chứng TV1

Thực hiện theo [runbook 5 UC](runbook-k8s-usecases.md) và các file `docs/evidence/TV2-UC*.md`, `docs/evidence/TV3-UC*.md`. Trước mỗi ca ghi commit, context, namespace, trạng thái ban đầu. Chạy đúng thao tác, lưu lệnh và output từ cụm, dọn về trạng thái ban đầu, rồi điền người kiểm tra chéo và giờ `Asia/Ho_Chi_Minh` vào evidence tương ứng. Không ký “Đạt (đã ký chéo)” nếu chưa tự tái hiện hoặc thiếu bước dọn.

# Triển khai NT132 trên ba VM Google Cloud

Đây là hướng dẫn chạy bộ config trong repository. Dùng tài liệu này khi thực hành; `tv1-setup.md` và `plan.md` cung cấp phần giải thích và kế hoạch. Không chạy xen kẽ các lệnh tạo hạ tầng thủ công trong tài liệu cũ với Terraform dưới đây.

## 1. Kết quả và phạm vi

Bạn tự cài containerd, kubeadm, kubelet, Kubernetes và các thành phần mạng trên Compute Engine. Không sử dụng GKE. Terraform chỉ tạo hạ tầng Google Cloud, không thay bạn cài Kubernetes.

| Thành phần | Cấu hình và chức năng |
|---|---|
| cp-01 | 10.20.0.10, e2-standard-2, 2 vCPU/8 GiB RAM, boot disk 30 GB. API server, scheduler, controller manager, etcd. |
| wk-01 | 10.20.0.11, e2-standard-2, 2 vCPU/8 GiB RAM, boot disk 40 GB. Chạy workload. |
| wk-02 | 10.20.0.12, cùng cấu hình wk-01. Chạy workload và kiểm chứng giao tiếp khác node. |
| VPC/subnet | nt132-vpc, subnet 10.20.0.0/24. Pod CIDR 10.244.0.0/16; Service CIDR 10.96.0.0/12. |
| Calico | VXLAN giữa node, cấp mạng Pod và thực thi NetworkPolicy. Không bật BGP. |
| Kubernetes Service | ClusterIP/DNS/EndpointSlice; productpage trực tiếp NodePort 30080 → 9080. |
| Rancher | Một replica, quản lý cluster qua giao diện; Traefik riêng có Service ClusterIP, HTTPS với CA của lab. |
| Metrics/storage | metrics-server cho HPA; local-path-provisioner cho PVC. |
| Dashboard | Rancher xem tài nguyên; không cài Istio/Kiali. |
| Cloud LB | Tùy chọn, mặc định tắt; external passthrough TCP port 30080 đến hai worker. |

Tổng boot disk là **110 GB trên cloud**. Laptop chỉ cần Git, Google Cloud CLI, trình duyệt và bản source; không cần VM local. Đây là cụm lab một control plane, không HA. Rancher đặt cùng cụm kubeadm là lựa chọn thực nghiệm, không tuyên bố đây là cấu hình hosting được SUSE chứng nhận. Prometheus/Kiali lấy từ addon lab của Istio; chưa có lưu metrics lâu dài hoặc backup tự động. StorageClass `local-path` phục vụ UC04, lưu trên đĩa node và không bảo vệ dữ liệu nếu mất node.

VM có external IP phục vụ tải package/image, nhưng không có luật mở SSH trực tiếp từ Internet. SSH dùng IAP. Firewall giới hạn API server và kubelet trong cụm. Không mở Rancher/Kiali công khai. Cấu hình mặc định dùng 8 GiB mỗi VM để có dư địa cho dashboard và mesh; theo dõi RAM sau khi TV2 đưa ứng dụng vào. Google Cloud tính phí VM, disk, external IP, traffic và LB nếu bật. Tạo budget alert trong Billing trước khi triển khai; alert không tự dừng chi phí.

## 2. Chuẩn bị tài khoản và môi trường

Các khối `bash` ở phần tạo cloud chạy tại **Google Cloud Shell**. Các khối cài cluster chạy trong **SSH vào đúng VM**, thư mục `~/NT132---Kubernetes-System`. Các khối `powershell` chạy trên **laptop Windows**. Không chạy script Linux trong PowerShell.

Tạo/chọn project, liên kết Billing, mở Cloud Shell. Tài khoản triển khai cần quyền tạo Compute/VPC/firewall/LB, bật API (Service Usage Admin). Tài khoản SSH cần `roles/compute.viewer`, `roles/compute.osAdminLogin`, `roles/iap.tunnelResourceAccessor`. Nhờ người quản trị cấp các quyền này nếu bạn không quản lý IAM. Nếu điền `ssh_members` để Terraform tự cấp quyền, tài khoản chạy Terraform còn cần quyền sửa IAM project. Tổ chức có policy chặn external IP hoặc OS Login cần quản trị viên xử lý phù hợp trước.

```bash
export PROJECT_ID='THAY_PROJECT_ID_THAT'
export ZONE='asia-southeast1-a'
gcloud config set project "$PROJECT_ID"
gcloud auth list
gcloud projects describe "$PROJECT_ID" --format='value(projectId)'
terraform version
git clone --branch main https://github.com/ThanhThuw5206/NT132---Kubernetes-System.git
cd NT132---Kubernetes-System
git rev-parse HEAD
```

Terraform cần >=1.9 và <2. Nếu Cloud Shell chưa có phiên bản phù hợp, cài từ hướng dẫn HashiCorp chính thức trước khi tiếp tục. Nếu repository private, đăng nhập GitHub bằng `gh auth login` và `gh auth setup-git`; không chèn token vào URL clone hoặc file config. Ghi commit đang triển khai vào inventory để ba thành viên cùng dùng một phiên bản.

## 3. Tạo ba VM bằng Terraform — TV1

```bash
cd infra/gcp
cp terraform.tfvars.example terraform.tfvars
nano terraform.tfvars
```

Thay `project_id` bằng ID thật. Giữ region/zone mặc định nếu không có lý do thay đổi; zone phải thuộc region. Giữ `enable_public_lb = false` trong giai đoạn đầu. `ssh_members = []` nghĩa là IAM do bạn/quản trị viên cấp ngoài Terraform. Có thể điền `["user:email-cua-ban@example.com"]` khi bạn có quyền sửa IAM. File `.tfvars` được Git bỏ qua.

```bash
terraform init
terraform fmt -check
terraform validate
terraform test
terraform plan -out=nt132.tfplan
terraform show nt132.tfplan
terraform apply nt132.tfplan
terraform output
```

Đọc plan trước apply: phải có đúng cp-01/wk-01/wk-02, subnet mới, không xóa tài nguyên có sẵn. `terraform test` dùng mock provider, không tạo VM. `terraform apply` mới tạo tài nguyên tính phí. Nếu credential lỗi, thực hiện `gcloud auth application-default login` theo luồng của Cloud Shell rồi chạy lại plan.

State hiện lưu local trong `infra/gcp/terraform.tfstate`; giữ nguyên thư mục Cloud Shell này để quản lý vòng đời. Sao lưu state ở nơi riêng có kiểm soát truy cập, không commit Git. Chỉ TV1 apply và không chạy đồng thời từ máy khác. Không xóa state để chữa lỗi; nếu resource trùng tên, xác định nguồn sở hữu trước khi import hoặc đổi cấu hình. Chưa cài remote backend/locking cho nhóm.

```bash
gcloud compute instances list --filter='name=(cp-01 wk-01 wk-02)'
gcloud compute ssh cp-01 --zone="$ZONE" --tunnel-through-iap
```

Nếu IAP báo 403, kiểm tra ba IAM role và API IAP. Nếu timeout, kiểm tra VM đã chạy và firewall TCP22 từ 35.235.240.0/20. Không mở port22 cho 0.0.0.0/0 để xử lý lỗi này.

## 4. Chuyển source và chuẩn bị từng node

Để tránh đăng nhập GitHub trên cả ba VM, tại Cloud Shell, từ thư mục gốc repository, đóng gói **commit đã lưu** và gửi qua IAP:

```bash
cd ~/NT132---Kubernetes-System
git archive --format=tar.gz --output=/tmp/nt132-source.tar.gz HEAD
for node in cp-01 wk-01 wk-02; do
  gcloud compute scp /tmp/nt132-source.tar.gz "$node:~/nt132-source.tar.gz" \
    --zone="$ZONE" --tunnel-through-iap
  gcloud compute ssh "$node" --zone="$ZONE" --tunnel-through-iap \
    --command='mkdir -p ~/NT132---Kubernetes-System && tar -xzf ~/nt132-source.tar.gz -C ~/NT132---Kubernetes-System'
done
```

Archive không có `.git`, không chứa file chưa commit. Mỗi lần cập nhật phải tạo archive từ commit mới và chuyển lại; không ghi đè các file vận hành riêng mà không kiểm tra. Các bí mật nằm ngoài thư mục source.

**Khi nhận phần TV3:** lấy branch `tv3/istio-network` theo [hướng dẫn bàn giao](tv3-handover.md) trước khi tạo archive, ghi lại `git rev-parse HEAD`. Archive của commit TV3 chứa các file đã commit; archive từ branch TV1 hoặc commit nền `17aaed9` chưa chứa phần bổ sung TV3. Nếu có sửa đổi local mới chưa commit, chuyển thêm overlay theo hướng dẫn và kiểm tra manifest/checksum; `git archive HEAD` luôn bỏ thay đổi chưa commit.

Mở SSH lần lượt vào **cả ba node**, thực hiện trên mỗi node:

```bash
cd ~/NT132---Kubernetes-System
hostname
sudo bash scripts/01-prepare-node.sh
sudo systemctl is-active containerd
kubelet --version
```

Script kiểm tra Ubuntu24.04/amd64 và hostname, tắt swap, nạp overlay/br_netfilter, bật IP forwarding, cấu hình containerd với systemd cgroup, cài đúng phiên bản Kubernetes trong `config/versions.env`, giữ package bằng apt hold. Kubelet có thể chưa hoạt động ổn định trước init/join vì chưa có kubeconfig; không reset node vì lý do này. Script dừng nếu máy không đúng môi trường, và không tự nâng cấp package trên node đã join.

## 5. Init control plane, join hai worker

Trên **cp-01**, dùng tài khoản OS Login thường, không mở toàn bộ shell bằng root:

```bash
cd ~/NT132---Kubernetes-System
bash scripts/02-init-control-plane.sh
kubectl get nodes -o wide
sudo kubeadm token create --print-join-command --ttl 2h
```

Lệnh cuối trả về `kubeadm join 10.20.0.10:6443 --token ... --discovery-token-ca-cert-hash sha256:...`. Đây là thông tin nhạy cảm: sao chép trực tiếp sang terminal worker, không chụp vào báo cáo hoặc lưu Git. Trên **wk-01 và wk-02**, chạy lệnh được cấp với `sudo` ở đầu. Không tự viết token/hash minh họa. Token hết hạn thì tạo token mới ở cp-01.

Trở lại **cp-01**:

```bash
kubectl get nodes -o wide
bash scripts/03-install-calico.sh
kubectl get nodes -o wide
kubectl -n kube-system get pods
kubectl get tigerastatus
```

Phải thấy đủ ba node Ready, CoreDNS Running, Calico Available. Node NotReady trước khi cài CNI là trạng thái dự kiến. Giữ taint control plane, không đưa ứng dụng lên cp-01 để chữa thiếu tài nguyên. Nếu join thất bại, kiểm tra `sudo journalctl -u kubelet -n 80 --no-pager` trên worker và kết nối API nội bộ; không chạy `kubeadm reset` tùy tiện.

Tên Kubernetes Node của worker trên GCE có thể là tên đầy đủ `wk-01.<zone>.c.<project>.internal`. Đây không phải lỗi join. Script nhận diện ba node theo InternalIP 10.20.0.10–12; không cần reset hoặc đổi hostname. Bài test Service gán label `nt132.lab/worker` cho hai worker trước khi đặt Pod lên đúng máy.

### Điều kiện nền cho UC03 và UC04 — TV1

Terraform mở TCP 10250 giữa các VM có tag `nt132-node` để metrics-server đọc kubelet trên cả ba node. Trên Cloud Shell, chạy `terraform plan` và xem thay đổi firewall trước `terraform apply`; trên cp-01 sau khi ba node Ready:

```bash
cd ~/NT132---Kubernetes-System
bash scripts/10-install-usecase-prerequisites.sh
kubectl -n kube-system get deployment metrics-server -o wide
kubectl -n local-path-storage get deployment local-path-provisioner
kubectl get storageclass local-path
kubectl top nodes
```

Script ghim metrics-server lên cp-01 với toleration, thêm `--kubelet-insecure-tls` cho chứng chỉ kubelet của lab, và cài local-path-provisioner. Nếu `kubectl top nodes` chưa có số ngay sau rollout, chờ metrics API thu mẫu rồi thử lại. Kiểm tra pod metrics-server ở cp-01, provisioner Available, và cả ba node xuất hiện trong `top nodes` trước khi chạy HPA/StatefulSet.

## 6. Kiểm chứng mạng và Kubernetes Service trước dashboard

Trên **cp-01**:

```bash
bash scripts/test-cross-node.sh
kubectl -n network-check get pods -o wide
kubectl -n network-check get svc,endpointslice
```

Bài kiểm tra tạm thời đặt server ở wk-01 và client ở wk-02, truy cập qua ClusterIP và DNS của Service. Cả hai phải HTTP200. Đây là probe hạ tầng để xác nhận CNI/Service, không phải website đồ án và không thay lựa chọn của TV2. Chụp kết quả khác node cùng EndpointSlice; sau đó dọn:

```bash
kubectl delete -f tests/service/network-check.yaml
```

Nếu timeout, kiểm tra Calico, UDP4789 giữa node và endpoint của Service. Nếu IP chạy mà DNS lỗi, kiểm tra CoreDNS. Sửa mạng nền trước khi kiểm workload.

## 7. Cài Rancher và chuẩn bị truy cập — TV1

Trên **cp-01**:

```bash
bash scripts/04-install-helm.sh
helm version
bash scripts/06-install-rancher.sh
kubectl -n rancher-ingress get svc
kubectl -n cattle-system get pods,ingress
```

Traefik của Rancher phải là ClusterIP. Script tạo CA/certificate trong `~/.nt132-private/tls`, tạo Secret TLS, thêm CoreDNS rewrite cho `rancher.nt132.test` đến Service Traefik nội bộ, cài Rancher một replica. CA và certificate có hạn 90 ngày. Giữ bản sao bảo mật của thư mục private; script không tự xoay CA khi phát hiện file thiếu hoặc không khớp.

Có hai đường độc lập: agent trong cluster dùng `https://rancher.nt132.test` port443 qua CoreDNS; trình duyệt laptop dùng cùng hostname port8443 qua tunnel. **Rancher server-url phải là `https://rancher.nt132.test`, không thêm :8443**, vì agent không đi qua laptop. Khi đăng nhập lần đầu, kiểm tra/sửa ô server URL đúng giá trị này trước khi lưu.

Kiểm tra DNS từ Pod và kiểm tra TLS/backend từ cp-01 trước khi mở trình duyệt:

```bash
kubectl run nt132-dns-check --image=busybox:1.37.0 --restart=Never --rm -i \
  --pod-running-timeout=120s -- nslookup rancher.nt132.test
TRAEFIK_IP="$(kubectl -n rancher-ingress get svc rancher-ingress -o jsonpath='{.spec.clusterIP}')"
curl --fail --cacert "$HOME/.nt132-private/tls/ca.crt" \
  --resolve "rancher.nt132.test:443:$TRAEFIK_IP" https://rancher.nt132.test/ping
```

DNS phải trả IP Service Traefik, `/ping` trả `pong`, curl không báo lỗi chứng chỉ. CoreDNS reload có thể cần khoảng một phút sau patch; nếu chưa phân giải được, xem `kubectl -n kube-system logs deployment/coredns --tail=80` rồi thử lại. Không dùng `curl -k` để coi như đã kiểm chứng CA.

Trên **laptop**, cài Google Cloud CLI, chạy PowerShell:

```powershell
gcloud auth login
$ProjectId = 'THAY_PROJECT_ID_THAT'
gcloud config set project $ProjectId
gcloud compute scp 'cp-01:~/.nt132-private/tls/ca.crt' '.\nt132-lab-ca.crt' --zone=asia-southeast1-a --tunnel-through-iap
Import-Certificate -FilePath '.\nt132-lab-ca.crt' -CertStoreLocation Cert:\CurrentUser\Root
```

Chỉ import CA công khai bạn vừa tạo trong project của mình; không chuyển `ca.key`, `tls.key` về repo. Mở Notepad bằng quyền Administrator, mở `C:\Windows\System32\drivers\etc\hosts`, thêm một dòng nếu chưa tồn tại:

```text
127.0.0.1 rancher.nt132.test
```

Trên **cp-01**, mở terminal riêng và giữ chạy:

```bash
cd ~/NT132---Kubernetes-System
bash scripts/09-port-forward.sh rancher
```

Trên **laptop**, tại thư mục repo, mở terminal riêng và giữ chạy:

```powershell
.\scripts\windows-tunnel.ps1 -ProjectId $ProjectId
```

Nếu Windows chặn script, có thể chạy trực tiếp lệnh tương đương, không cần thay execution policy toàn máy:

```powershell
gcloud compute ssh cp-01 --project=$ProjectId --zone=asia-southeast1-a --tunnel-through-iap -- -N -L 8443:127.0.0.1:8443 -L 8080:127.0.0.1:8080
```

Mở `https://rancher.nt132.test:8443`. Lấy bootstrap password tại terminal cp-01:

```bash
kubectl -n cattle-system get secret bootstrap-secret -o jsonpath='{.data.bootstrapPassword}' | base64 -d
echo
```

Đặt mật khẩu riêng, lưu server-url như trên. Không đưa mật khẩu/token vào ảnh. Dashboard cần thấy cluster local, ba node, namespaces và workloads. Port-forward có thể ngắt khi Pod bị thay; chạy lại terminal forwarding nếu trình duyệt mất kết nối.

## 8. Bookinfo trực tiếp qua NodePort

Kiến trúc giữ Calico, bỏ Istio/Kiali. Không chạy bộ cài script 05/07 cũ. Chuyển cụm mesh theo [runbook TV3](tv3-runbook.md); nhả cổng gateway trước khi productpage nhận NodePort 30080.

Dựng mới: chạy python3 scripts/prepare-bookinfo.py, apply namespace-baseline.json và workloads.json từ đúng thư mục in ra. Chờ bốn Deployment details-v1, ratings-v1, reviews-v2, productpage-v1 Ready. Dùng scripts/check-bookinfo-pods.py --baseline với JSON Pod để kiểm không có proxy.

productpage: Service port/targetPort 9080, NodePort 30080, externalTrafficPolicy Cluster. Kiểm /productpage qua 10.20.0.11:30080 và 10.20.0.12:30080 có cả nhận xét và sao. Các Service khác giữ ClusterIP. Laptop mở bash scripts/09-port-forward.sh app trên cp-01 và tunnel 8080; xem http://localhost:8080/productpage.

## 9. Năm UC và TV3

Theo [runbook chung](runbook-k8s-usecases.md), TV2 kiểm rolling update, self-healing, HPA; TV3 kiểm PostgreSQL/StatefulSet/PVC UC04 và sidecar/CronJob UC05. TV1 giữ metrics-server/local-path từ script 10. Theo [runbook TV3](tv3-runbook.md) để bật sidecar/receiver/PVC riêng, chuyển selector/targetPort Service sau rollout, kiểm HTTP thật, lịch tự động và ca receiver lỗi. HPA đo riêng container productpage. UC05 đã có bằng chứng cloud và hồi quy tại TV3-status; kết quả doanh thu cũ là lịch sử.

## 10. LB và kết thúc

Cloud LB tùy chọn vẫn passthrough TCP 30080 tới hai worker, health check cùng cổng. Bỏ gateway không yêu cầu đổi frontend hoặc mở rộng firewall. TCP healthy chưa đủ, phải kiểm nội dung /productpage. Thông số tại [infra/public-access.md](../infra/public-access.md).

Rancher tiếp tục dùng CA/hostname/Traefik/tunnel như mục 7. Tải bằng chứng, dừng worker rồi control plane, xác nhận cả ba TERMINATED theo [bat-tat-lab](bat-tat-lab.md). Không xóa DB/PVC/namespace shop-db hoặc terraform destroy để nghỉ lab. Giữ state, kubeconfig, key và Secret ngoài Git.

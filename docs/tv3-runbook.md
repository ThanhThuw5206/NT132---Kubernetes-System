# TV3 — UC04/UC05 trên kiến trúc Calico

## Phạm vi

Giữ Calico; bỏ Istio/Kiali và addon Prometheus mesh. TV3 phụ trách StatefulSet/PVC và CronJob. [Báo cáo và ôn bảo vệ](tv3-bao-cao.md), [bàn giao](tv3-handover.md), [kết quả](evidence/TV3-status.md). Không làm slide trong đợt này.

## Kiểm tra laptop

PowerShell tại root repo:

```powershell
$Python = '.\.cache\gcloud-592.0.0\google-cloud-sdk\platform\bundledpython\python.exe'
& $Python scripts/check-tv3-local.py
& $Python scripts/prepare-bookinfo.py --check
```

Máy khác dùng Python >=3.10. Không dùng alias Microsoft Store. Checker offline không thay nghiệm thu cloud.

Chạy `node --test tests/bookinfo-visits.test.mjs` bằng Node.js 22 trở lên để kiểm bộ ghi HTTP cục bộ.

## Chuyển cụm đã có Istio

Đồng bộ source đã review lên thư mục riêng trên cp-01. Cụm có ba node Ready, không ai đang chạy HPA/rollout. Dùng kubeconfig tại VM; không chép admin.conf xuống laptop:

```bash
export KUBECONFIG=/etc/kubernetes/admin.conf
bash scripts/11-migrate-calico-only.sh --apply
```

Nếu tài khoản thường không đọc được admin.conf, chạy bằng sudo -n env KUBECONFIG=/etc/kubernetes/admin.conf. Script kiểm đúng cluster, người sở hữu NodePort, namespace mesh lạ và thí nghiệm HPA. Snapshot mode 0700 nằm trong .cache/calico-only-backup.*. Nó tắt injection, tạo lại Pod không proxy, kiểm ClusterIP rồi chuyển NodePort 30080 sang productpage. Chỉ sau khi cả hai worker trả website đúng mới gỡ Helm/namespace/CRD Istio.

Nếu script dừng, đọc đúng log và snapshot tại bước lỗi. Trước khi gỡ control plane, có thể phục hồi namespace/Deployment và Service gateway/productpage theo snapshot; phải nhả NodePort hiện tại trước khi gắn lại cổng cũ. Không xóa PVC/namespace DB hoặc cài lại CNI để chữa lỗi web. Sau khi gỡ mesh, ưu tiên sửa đường Service trực tiếp theo thiết kế mới.

## Dựng mới và dữ liệu

Sau bootstrap Calico/Rancher và script 10 cài metrics-server/local-path:

```bash
GEN=$(python3 scripts/prepare-bookinfo.py)
kubectl apply -f "$GEN/namespace-baseline.json"
kubectl apply -f "$GEN/workloads.json"
for name in details-v1 ratings-v1 reviews-v2 productpage-v1; do
  kubectl -n bookinfo rollout status deployment/$name --timeout=300s
done
kubectl -n bookinfo get pods -o json | python3 scripts/check-bookinfo-pods.py --baseline
kubectl apply -f usecases/uc04-postgres-statefulset.yaml
kubectl -n shop-db rollout status statefulset/postgres --timeout=300s
python3 scripts/install-bookinfo-visits.py
```

Không apply lại replica trong lúc demo. Với DB có sẵn, không apply Secret mẫu để đổi mật khẩu. Không chuyển PostgreSQL sang node khác chỉ để khớp tên thành viên vì local-path gắn với node lưu dữ liệu.

Script cài tạo bảng `bookinfo_page_views`, tài khoản chỉ có quyền chèn lượt truy cập và Secret tương ứng. Pod bộ ghi lấy thư viện PostgreSQL từ npm theo lockfile lúc khởi tạo. Script đợi bộ ghi sẵn sàng và thử ghi DB trong giao dịch rollback trước khi đổi selector của Service `productpage`. CronJob doanh thu cũ được tạm dừng nếu vẫn còn trên cụm. Nếu apply lại manifest Bookinfo baseline, chạy lại script cài để khôi phục đường ghi lượt.

```text
Trình duyệt → productpage:30080 → bookinfo-visits → productpage-origin → Bookinfo
                                       ↓
                            PostgreSQL bookinfo_page_views ← Job lúc 01:00
```

Một lượt là một phản hồi thành công cho `GET /productpage` qua Service ghi lượt, kể cả khi có query string. Làm mới trang được tính thêm một lượt. Bộ ghi lưu ID sự kiện và thời điểm, không lưu IP hay người dùng. Tải thử UC03 đi qua Service nội bộ riêng. Nếu PostgreSQL tạm gián đoạn, Bookinfo vẫn có thể phục vụ và lượt không ghi được xuất hiện trong log bộ ghi.

## Kiểm chứng và dọn

```bash
python3 scripts/verify-tv3-usecases.py --output .generated/tv3-uc04-uc05-LUOT_MOI
```

Output phải chưa tồn tại. Bộ kiểm gửi HTTP qua NodePort, lấy ID từ header `X-Bookinfo-Visit-Id` rồi xác minh sự kiện trong PostgreSQL. ST01/ST02 kiểm dữ liệu của lượt đó, UID Pod và PVC/PV qua lần thay Pod. CJ01 kiểm phạm vi ngày báo cáo bằng dữ liệu đối chứng ở hai mốc ngày. CJ02 đợi controller tạo Job từ CronJob demo chạy mỗi phút và kiểm owner UID cùng scheduled timestamp. CJ03 xác minh lỗi DB làm Job chuyển sang `Failed`.

Giữ `result.json`, `visit.json`, `storage.json` và log. Bộ chạy xóa các dòng theo ID của phép thử và tài nguyên theo nhãn lượt riêng.

### Demo lượt mở trang ngay trong ngày

Mở `/productpage` vài lần. Lịch chính vẫn báo cáo ngày hôm trước. Để xem dữ liệu hôm nay, tạo một Job thủ công với ngày báo cáo lấy theo giờ Việt Nam:

```bash
report_day=$(TZ=Asia/Ho_Chi_Minh date +%F)
kubectl -n shop-db create job --from=cronjob/daily-bookinfo-visits visit-demo --dry-run=client -o yaml |
  kubectl set env --local -f - REPORT_DATE="$report_day" -o yaml |
  kubectl create -f -
kubectl -n shop-db wait --for=condition=complete job/visit-demo --timeout=150s
kubectl -n shop-db logs job/visit-demo
kubectl -n shop-db delete job visit-demo
```

Kết quả gồm hai cột `ngay` và `luot_truy_cap`. Mỗi Job cộng tổng lượt của cả ngày được chọn.

Để tạm đưa web về đường truy cập trực tiếp khi cần khôi phục, đổi selector Service và tạm dừng lịch báo cáo:

```bash
kubectl -n bookinfo patch service productpage --type=json \
  -p '[{"op":"replace","path":"/spec/selector","value":{"app":"productpage"}}]'
kubectl -n shop-db patch cronjob daily-bookinfo-visits --type=merge -p '{"spec":{"suspend":true}}'
```

Chạy lại script cài để nối bộ ghi và bật lại lịch.

## Website và kết thúc

Trong VPC: http://10.20.0.11:30080/productpage và http://10.20.0.12:30080/productpage. Laptop mở bash scripts/09-port-forward.sh app trên cp-01 rồi tunnel 8080; xem http://localhost:8080/productpage. LB tùy chọn vẫn dùng TCP 30080, không cần đổi frontend chỉ vì bỏ gateway.

Tải bằng chứng, chờ hết rollout/Job thử, dừng worker rồi control plane và xác nhận đủ ba VM TERMINATED theo [bat-tat-lab](bat-tat-lab.md). Không xóa namespace shop-db hoặc PVC để nghỉ lab.

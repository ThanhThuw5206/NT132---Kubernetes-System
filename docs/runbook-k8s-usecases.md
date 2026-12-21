# Demo 5 use case Kubernetes của NT132

Cụm gồm một control plane và hai worker. UC01–UC03 dùng Deployment `productpage-v1` để kiểm cập nhật, tự phục hồi và co giãn. UC04–UC05 dùng lượt mở trang Bookinfo làm dữ liệu thực tế để kiểm lưu trữ và báo cáo theo lịch.

| Ca | Thao tác minh họa | Bằng chứng chính |
|---|---|---|
| UC01 | Đổi image, thử image sai, rollback | Tiến trình thay Pod, image sau rollback và log HTTP trong lúc cập nhật |
| UC02 | Làm container thoát rồi xóa một Pod | Cùng Pod UID khi restart container, UID mới khi ReplicaSet tạo Pod |
| UC03 | Bật và tắt bộ tạo tải | CPU, số replica HPA yêu cầu, số Pod Ready và sự kiện scale |
| UC04 | Mở Bookinfo rồi xóa Pod PostgreSQL | Cùng ID và thời điểm lượt truy cập, Pod UID mới, PVC/PV giữ nguyên |
| UC05 | Xem báo cáo lượt truy cập và đợi lịch tự kích hoạt | Ngày và số lượt trong log, Job Complete, owner và dấu thời gian theo lịch |

## 0. Chuẩn bị trên cp-01

Dùng Bash trên `cp-01`, tại root của bản repo chứa UC05 mới. Giữ ít nhất hai terminal khi demo. Terminal A chạy thao tác. Terminal B theo dõi. Nếu mở các terminal khác nhau, khai báo lại kubeconfig và các biến dùng trong lệnh theo dõi.

~~~bash
export KUBECONFIG=/etc/kubernetes/admin.conf
kubectl get nodes
kubectl -n bookinfo get deployment,svc,pods
kubectl top nodes
kubectl -n bookinfo top pods
kubectl get storageclass local-path
kubectl -n bookinfo get deployment productpage-v1
~~~

Kỳ vọng ba node `Ready`, Bookinfo có các Pod Ready, `kubectl top` trả CPU/RAM và StorageClass `local-path` tồn tại. Nếu máy thiếu metrics-server hoặc StorageClass, cài từ `bash scripts/10-install-usecase-prerequisites.sh`. Nếu chưa có Bookinfo, dựng theo [hướng dẫn triển khai](deploy-cloud.md#8-bookinfo-trực-tiếp-qua-nodeport).

Mở thử trang qua NodePort nội bộ:

~~~bash
WEB='http://10.20.0.11:30080/productpage'
curl --fail --silent --show-error --output /dev/null --write-out '%{http_code}\n' "$WEB"
~~~

Kỳ vọng HTTP `200`. Từ laptop có thể dùng tunnel `localhost:8080` hoặc frontend Cloud Load Balancer nếu đang bật. Xem [đường truy cập](../infra/public-access.md).

Chạy UC01, UC02 rồi UC03. Kết thúc UC03 và dọn HPA/load generator trước khi ghi số liệu UC04/UC05. Bộ tạo tải UC03 có Service nội bộ riêng để lưu lượng thử không đi vào báo cáo lượt truy cập.

## UC01. Rolling update và rollback

**Mục tiêu:** cho thấy đội vận hành có thể cập nhật Bookinfo đang phục vụ khách và quay về phiên bản chạy được nếu image mới có lỗi.

### 1. Lưu cấu hình gốc và theo dõi HTTP

Terminal A:

~~~bash
mkdir -p .generated
kubectl -n bookinfo get hpa
ORIGINAL_IMAGE=$(kubectl -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.template.spec.containers[?(@.name=="productpage")].image}')
kubectl -n bookinfo get deploy productpage-v1 -o json | python3 -c '
import json, sys
spec = json.load(sys.stdin)["spec"]
print(json.dumps({"spec": {"strategy": spec["strategy"], "replicas": spec["replicas"], "minReadySeconds": spec.get("minReadySeconds", 0)}}))
' > .generated/uc01-original-settings.json
kubectl -n bookinfo patch deploy productpage-v1 --patch-file usecases/uc01-rolling-update-patch.yaml
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
~~~

Xác nhận HPA của `productpage` đã dừng. Cấu hình demo yêu cầu 3 replica, `maxUnavailable: 0`, `maxSurge: 1` và `minReadySeconds: 10`.

Terminal B, giữ vòng lặp chạy qua cả hai lần thử bên dưới:

~~~bash
WEB='http://10.20.0.11:30080/productpage'
mkdir -p .generated
while true; do
  code=$(curl --silent --output /dev/null --max-time 5 --write-out '%{http_code}' "$WEB" || true)
  printf '%s %s\n' "$(date -Iseconds)" "$code"
  sleep 1
done | tee .generated/uc01-http.log
~~~

Nếu có terminal thứ ba, chạy `kubectl -n bookinfo get pods -l app=productpage -w` để thấy Pod cũ và mới.

### 2. Cập nhật thành công rồi thử image sai

Terminal A:

~~~bash
case "$ORIGINAL_IMAGE" in
  *:1.20.2) NEXT_TAG=1.20.3 ;;
  *) NEXT_TAG=1.20.2 ;;
esac
NEXT_IMAGE="registry.istio.io/release/examples-bookinfo-productpage-v1:$NEXT_TAG"
kubectl -n bookinfo set image deploy/productpage-v1 "productpage=$NEXT_IMAGE"
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
kubectl -n bookinfo get rs,pods -l app=productpage
kubectl -n bookinfo rollout history deploy/productpage-v1

kubectl -n bookinfo set image deploy/productpage-v1 "productpage=$NEXT_IMAGE-khong-ton-tai"
kubectl -n bookinfo get pods -l app=productpage -w
~~~

Ở lần đầu, quan sát Pod phiên bản mới xuất hiện dần và Deployment đạt 3 replica khả dụng. Ở lần hai, đợi Pod mới hiện `ErrImagePull` hoặc `ImagePullBackOff`, quan sát các Pod cũ còn Ready và nhấn Ctrl+C để thoát lệnh theo dõi. Kubernetes tiếp tục thử tải image. Người vận hành ra lệnh quay về revision vừa chạy được:

~~~bash
kubectl -n bookinfo rollout undo deploy/productpage-v1
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
kubectl -n bookinfo get deploy productpage-v1 -o wide
~~~

Dừng vòng lặp HTTP ở Terminal B sau khi rollback xong. Đếm các mẫu ngoài 200, gồm `000` khi không nhận được HTTP:

~~~bash
awk '{ total++; if ($2 != 200) errors++ } END { print "samples=" total+0, "non_200=" errors+0 }' .generated/uc01-http.log
~~~

Chỉ kết luận các request đo được thành công nếu log thực tế ghi `non_200=0` và có mẫu trong cả hai lần thử. Khôi phục image, số replica và chiến lược gốc:

~~~bash
kubectl -n bookinfo set image deploy/productpage-v1 "productpage=$ORIGINAL_IMAGE"
kubectl -n bookinfo patch deploy productpage-v1 --type=merge --patch-file .generated/uc01-original-settings.json
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
~~~

## UC02. Kubelet restart container và ReplicaSet thay Pod

**Mục tiêu:** quan sát cụm tự phản ứng với lỗi ở hai cấp, từ một container đến cả Pod.

Terminal A:

~~~bash
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
kubectl -n bookinfo get pods -l app=productpage -o wide
~~~

Chọn một Pod `Running` và `Ready` của Deployment. Điền đúng tên thay cho `TEN_POD`:

~~~bash
POD='TEN_POD'
BEFORE_UID=$(kubectl -n bookinfo get pod "$POD" -o jsonpath='{.metadata.uid}')
kubectl -n bookinfo get pod "$POD" -o jsonpath='{.metadata.uid}{"\t"}{.status.containerStatuses[?(@.name=="productpage")].restartCount}{"\n"}'
kubectl -n bookinfo exec "$POD" -c productpage -- sh -c 'kill -TERM 1'
~~~

Trong Terminal B, theo dõi `kubectl -n bookinfo get pod TEN_POD -w`. Chờ `RESTARTS` tăng rồi kiểm:

~~~bash
kubectl -n bookinfo wait --for=condition=Ready "pod/$POD" --timeout=180s
kubectl -n bookinfo get pod "$POD" -o jsonpath='{.metadata.uid}{"\t"}{.status.containerStatuses[?(@.name=="productpage")].restartCount}{"\n"}'
~~~

Kỳ vọng cùng UID, số lần restart tăng và Pod trở lại Ready. Phép thử này làm tiến trình thoát. Nếu trình bày riêng liveness probe, dùng [ca liveness trả 404](evidence/TV2-UC02-self-healing.md#k8s-sh01--liveness-probe-fail--kubelet-tự-restart-container) và chỉ vào sự kiện `Liveness probe failed`.

Tiếp theo, xóa Pod để chứng minh cơ chế ở cấp ReplicaSet:

~~~bash
printf 'Pod UID trước khi xóa: %s\n' "$BEFORE_UID"
kubectl -n bookinfo delete pod "$POD"
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
kubectl -n bookinfo get pods -l app=productpage -o custom-columns='NAME:.metadata.name,UID:.metadata.uid,OWNER:.metadata.ownerReferences[0].name,READY:.status.containerStatuses[0].ready'
~~~

Kỳ vọng Pod khác UID và Ready, với ReplicaSet là owner. Ứng dụng có một replica có thể gián đoạn ngắn trong lúc chờ Pod mới.

## UC03. HPA tăng và giảm replica theo CPU

**Mục tiêu:** quan sát cụm tự bổ sung năng lực xử lý khi tải tăng và giải phóng tài nguyên khi tải giảm.

Terminal A:

~~~bash
BASE_REPLICAS=$(kubectl -n bookinfo get deploy productpage-v1 -o jsonpath='{.spec.replicas}')
kubectl -n bookinfo scale deploy/productpage-v1 --replicas=1
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
kubectl -n bookinfo top pods -l app=productpage
kubectl apply -f usecases/uc03-hpa.yaml
kubectl -n bookinfo get hpa productpage
~~~

Khi HPA bắt đầu có số liệu, giải thích mục tiêu `50%` là tỷ lệ CPU trung bình so với CPU request. Manifest `productpage` đặt request `100m` cho container ứng dụng. HPA giữ số replica trong khoảng 1–5.

Terminal B theo dõi `kubectl -n bookinfo get hpa productpage -w`. Nếu có terminal thứ ba, theo dõi `kubectl -n bookinfo get pods -l app=productpage -w`.

Terminal A bật tải:

~~~bash
kubectl apply -f usecases/uc03-load-generator.yaml
kubectl -n bookinfo scale deploy/load-generator --replicas=6
kubectl -n bookinfo get deploy load-generator,productpage-v1
kubectl -n bookinfo describe hpa productpage
~~~

Chờ CPU vượt mục tiêu đủ lâu để HPA ghi sự kiện `SuccessfulRescale`. Đối chiếu replica mong muốn của Deployment và số Pod thực sự Ready. Giá trị đỉnh phụ thuộc tải của lần chạy.

Tắt tải. Tiếp tục theo dõi qua cửa sổ ổn định scale-down 120 giây:

~~~bash
kubectl delete -f usecases/uc03-load-generator.yaml --ignore-not-found
kubectl -n bookinfo get hpa productpage -w
~~~

Khi replica về 1, dừng watch rồi dọn:

~~~bash
kubectl delete -f usecases/uc03-hpa.yaml --ignore-not-found
kubectl -n bookinfo scale deploy/productpage-v1 --replicas="$BASE_REPLICAS"
kubectl -n bookinfo rollout status deploy/productpage-v1 --timeout=300s
kubectl -n bookinfo get deploy productpage-v1
~~~

Nếu `TARGETS` hiện `<unknown>`, kiểm `kubectl top` và CPU request. Nếu replica mong muốn tăng nhưng Pod mới `Pending`, xem Events của Pod để xác định vướng điều kiện lập lịch nào.

## UC04. Giữ lượt truy cập khi Pod PostgreSQL được tạo lại

**Mục tiêu:** cho thấy lượt truy cập đã ghi vẫn đọc được khi Pod PostgreSQL được Kubernetes thay thế.

Nếu lab chưa có PostgreSQL, cài bằng `kubectl apply -f usecases/uc04-postgres-statefulset.yaml`. Với DB hiện hữu, dùng Secret đang có. Sau đó cài đường ghi và kiểm NodePort:

~~~bash
kubectl -n shop-db rollout status statefulset/postgres --timeout=300s
python3 scripts/install-bookinfo-visits.py
kubectl -n bookinfo get svc productpage,productpage-origin
kubectl -n shop-db get pvc data-postgres-0
~~~

Một phản hồi thành công cho `GET /productpage` đi qua bộ ghi sẽ có header `X-Bookinfo-Visit-Id`. Tạo một lượt truy cập, lấy ID và đọc đúng bản ghi. Lệnh chờ ngắn vì collector ghi sau khi gửi trang:

~~~bash
WEB='http://10.20.0.11:30080/productpage'
mkdir -p .generated
curl --fail --silent --show-error --dump-header .generated/uc04-headers.txt --output /dev/null "$WEB"
VISIT_ID=$(awk 'tolower($1)=="x-bookinfo-visit-id:" { sub(/\r$/, "", $2); print $2 }' .generated/uc04-headers.txt)
[[ "$VISIT_ID" =~ ^[a-f0-9-]{36}$ ]] && printf 'Lượt kiểm chứng: %s\n' "$VISIT_ID"
~~~

Chỉ tiếp tục khi có ID. Nếu không có header, kiểm Service `productpage` chọn `app=bookinfo-visits` và Deployment bộ ghi đã Ready.

~~~bash
visit_row() {
  kubectl -n shop-db exec postgres-0 -- psql -X -v ON_ERROR_STOP=1 -U shop -d shop -Atc \
    "SELECT id, visited_at FROM public.bookinfo_page_views WHERE id = '$VISIT_ID';"
}
BEFORE=$(visit_row)
printf '%s\n' "$BEFORE"
kubectl -n shop-db get pod postgres-0 -o custom-columns='NAME:.metadata.name,UID:.metadata.uid,NODE:.spec.nodeName'
kubectl -n shop-db get pvc data-postgres-0 -o custom-columns='NAME:.metadata.name,UID:.metadata.uid,PV:.spec.volumeName,STATUS:.status.phase'
~~~

Nếu chưa có dòng, chờ vài giây rồi gán lại `BEFORE=$(visit_row)`. Sau khi thấy đúng bản ghi, xóa **chỉ Pod PostgreSQL**:

~~~bash
kubectl -n shop-db delete pod postgres-0 --wait=true --timeout=120s
kubectl -n shop-db rollout status statefulset/postgres --timeout=300s
kubectl -n shop-db wait --for=condition=Ready pod/postgres-0 --timeout=300s
kubectl -n shop-db get pod postgres-0 -o custom-columns='NAME:.metadata.name,UID:.metadata.uid,NODE:.spec.nodeName'
kubectl -n shop-db get pvc data-postgres-0 -o custom-columns='NAME:.metadata.name,UID:.metadata.uid,PV:.spec.volumeName,STATUS:.status.phase'
AFTER=$(visit_row)
printf '%s\n' "$AFTER"
[[ -n "$BEFORE" && "$AFTER" == "$BEFORE" ]] && echo 'Dữ liệu lượt truy cập đã được giữ lại'
~~~

Kỳ vọng `postgres-0` có UID mới, PVC vẫn Bound vào PV cũ, và cùng ID/thời điểm lượt truy cập. PV `local-path` gắn với đĩa của một worker. Giữ lượt vừa tạo để dùng ở UC05.

## UC05. Báo cáo lượt truy cập bằng CronJob

**Mục tiêu:** dùng dữ liệu từ chính website để tự động lập báo cáo mở trang theo ngày.

### 1. Xem lịch chính và xem ngay dữ liệu vừa tạo

~~~bash
kubectl -n shop-db get cronjob daily-bookinfo-visits
kubectl -n shop-db get cronjob daily-bookinfo-visits \
  -o jsonpath='{.spec.schedule}{"\t"}{.spec.timeZone}{"\t"}{.spec.startingDeadlineSeconds}{"\n"}'
~~~

Lịch chính là 01:00 mỗi ngày theo `Asia/Ho_Chi_Minh` và cho phép tạo Job trễ tối đa 1 giờ. Job mặc định đếm lượt ngày hôm trước. Để xem lượt vừa tạo trong UC04, chỉ đặt `REPORT_DATE` trên Job demo:

~~~bash
REPORT_DAY=$(TZ=Asia/Ho_Chi_Minh date +%F)
MANUAL_JOB="visit-demo-$(date +%s)"
kubectl -n shop-db create job --from=cronjob/daily-bookinfo-visits "$MANUAL_JOB" --dry-run=client -o yaml |
  kubectl set env --local -f - REPORT_DATE="$REPORT_DAY" -o yaml |
  kubectl create -f -
kubectl -n shop-db wait --for=condition=complete "job/$MANUAL_JOB" --timeout=150s
kubectl -n shop-db logs "job/$MANUAL_JOB"
~~~

Kỳ vọng dòng `ngay | luot_truy_cap` và kết quả gồm tổng lượt trong ngày, kể cả lượt từ UC04. Có thể mở thêm trang rồi tạo một Job mới để thấy tổng tăng. Nếu muốn xem kết quả mặc định của ngày hôm qua, tạo Job mới trực tiếp bằng `kubectl -n shop-db create job --from=cronjob/daily-bookinfo-visits TEN_JOB_MOI`. Báo cáo 0 lượt là hợp lệ khi hôm qua chưa có dữ liệu.

### 2. Cho thấy controller tự tạo Job, rồi kiểm đối chứng lỗi

Chạy bộ kiểm để có các ca ST01/ST02 và CJ01/CJ02/CJ03 trong một lượt. Bộ kiểm sẽ thay Pod PostgreSQL một lần để kiểm UC04, tạo CronJob demo có lịch mỗi phút, chạy thử lỗi kết nối DB và dọn tài nguyên thử theo ID. Chạy trong cùng cửa sổ demo đã chuẩn bị, khi nhóm không dùng DB cho thao tác khác.

Ở Terminal B, chạy `kubectl -n shop-db get jobs -w` để quan sát Job tự xuất hiện. Bắt đầu bộ kiểm ở Terminal A:

~~~bash
DEMO_OUT=".generated/tv3-visits-$(date +%s)"
python3 scripts/verify-tv3-usecases.py --output "$DEMO_OUT"
ls "$DEMO_OUT"
~~~

| Ca kiểm | Mở gì để giải thích |
|---|---|
| ST01/ST02 | `visit.json` và `storage.json` cho thấy request thật, UID Pod thay đổi và volume giữ nguyên |
| CJ01 | Log Job thủ công đếm dữ liệu đúng ngày và loại các mốc ngoài ngày báo cáo |
| CJ02 | `scheduled-cronjob.json` có `lastScheduleTime`. `scheduled-job.json` có owner UID trỏ về CronJob demo và annotation `batch.kubernetes.io/cronjob-scheduled-timestamp` |
| CJ03 | Log đối chứng có lỗi DB, Job `Failed` và không in thông báo hoàn tất |
| Kết quả | `result.json` ghi kết quả từng ca và lỗi dọn nếu có |

Câu giải thích ngắn khi chiếu log: **CronJob quyết định khi nào chạy. Job quản lý một lần thực thi. SQL trong Pod đếm số lượt mà Bookinfo đã ghi vào PostgreSQL.**

Dọn Job thủ công ở bước 1:

~~~bash
kubectl -n shop-db delete job "$MANUAL_JOB" --ignore-not-found
~~~

Nếu Job báo lỗi, xem `kubectl -n shop-db describe job TEN_JOB` và `kubectl -n shop-db logs job/TEN_JOB`. Nếu trang mở được nhưng không có bản ghi, kiểm `kubectl -n bookinfo logs deploy/bookinfo-visits`. Nếu không có Job theo lịch, kiểm trạng thái CronJob, múi giờ và độ trễ so với lịch.

## Kết thúc buổi demo

Lưu ảnh hoặc log đã ghi ở từng ca, cùng commit, thời điểm và tên người chạy. Kiểm tra `productpage-v1` về mức replica ban đầu, HPA và bộ tạo tải đã dọn, CronJob chính vẫn giữ lịch 01:00 và PVC còn Bound. Xem [quy trình tắt lab](bat-tat-lab.md) khi đã tải bằng chứng.

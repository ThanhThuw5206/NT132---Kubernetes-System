# Việc còn lại của các thành viên — NT132 (5 UC chức năng lõi Kubernetes)

> Cập nhật **04/12/2026** (phần TV3). Định hướng: 5 UC test **chức năng lõi của Kubernetes** (không còn mesh/security).
>
> UC01–UC04 có bằng chứng lịch sử trên cụm. **UC05 đã đổi từ doanh thu sang sidecar/báo cáo truy cập trên laptop; cần triển khai và nghiệm thu cloud lại**, không dùng kết quả bản doanh thu cho bản mới.

## Tình trạng 5 UC

| UC | Chức năng | Phụ trách | Chạy thật | Bằng chứng |
|---|---|---|---|---|
| UC01 | Rolling update + rollback | TV2 | ✅ Đạt | [evidence/TV2-UC01-rolling-update.md](evidence/TV2-UC01-rolling-update.md) |
| UC02 | Self-healing | TV2 | ✅ Đạt | [evidence/TV2-UC02-self-healing.md](evidence/TV2-UC02-self-healing.md) |
| UC03 | HPA autoscaling | TV2 | ✅ Đạt | [evidence/TV2-UC03-hpa.md](evidence/TV2-UC03-hpa.md) |
| UC04 | StatefulSet + PVC | TV3 | ✅ Đạt* | [evidence/TV3-UC04-postgres.md](evidence/TV3-UC04-postgres.md) |
| UC05 | Sidecar + CronJob báo cáo truy cập | TV3 | Chờ cloud bản mới | [evidence/TV3-UC05-cronjob.md](evidence/TV3-UC05-cronjob.md) |

\* UC04/UC05 chạy hộ trên cụm ngày 03/12; **TV3 đã chạy lại bằng Codex ngày 04/12; chờ xác nhận cá nhân và ký chéo** (xem dưới).

---

## TV1 · cp-01 · Hạ tầng
- [x] **Sửa firewall mở cổng 10250 node→node**; đã cập nhật luật cloud `nt132-kubelet` và Terraform, `kubectl top nodes` trả số liệu cả ba node.
- [x] **Đưa 2 điều kiện nền vào script/tài liệu dựng cụm**; đã chạy script trên cp-01 ngày 03/12:
  - metrics-server (cho UC03) — kèm cờ `--kubelet-insecure-tls` + ghim cp-01.
  - StorageClass `local-path` (cho UC04) — `local-path-provisioner`.
- [x] **Chạy đối chứng kỹ thuật** cả 10 ca qua Codex trên cp-01; xem [evidence/TV1-crosscheck-20261203.md](evidence/TV1-crosscheck-20261203.md).
- [ ] **Ký chéo chính thức:** TV1 xác nhận các lần chạy, rồi điền người kiểm tra chéo và ngày giờ vào evidence UC01–UC05; log tự động chưa thay chữ ký cá nhân.
- [x] Đã viết phần báo cáo và **nội dung** slide hạ tầng (kubeadm, Calico, 3 VM, firewall): [tv1-ha-tang-bao-cao-slide.md](tv1-ha-tang-bao-cao-slide.md).
- [x] Deck trình bày TV1 riêng: [tv1-slides.html](tv1-slides.html) (mở trong trình duyệt, in ra PDF nếu cần).
- [ ] Chèn các slide TV1 vào deck tổng và duyệt bản cuối; deck chung chưa có trong repo.

## TV2 · wk-01 · UC01, UC02, UC03
- [x] Chạy thật UC01/UC02/UC03 + ghi bằng chứng (xong, đã push git).
- [ ] **Viết phần báo cáo** cho UC01 (rolling update), UC02 (self-healing), UC03 (HPA).
- [ ] **Làm slide demo** UC01–03 (dàn ý sẵn ở [tv2-giai-thich.md](tv2-giai-thich.md) §6).
- [ ] **Ôn bảo vệ** — câu hỏi + đáp án ở [tv2-giai-thich.md](tv2-giai-thich.md) §7.
- [ ] Nhờ TV1/TV3 **chạy lại 6 ca** của mình (RU01/RU02/SH01/SH02/HPA01/HPA02) để ký chéo.

## TV3 · UC04, UC05 · cập nhật 04/12/2026

- [x] Giữ Calico, bỏ Istio; chuyển web sang productpage NodePort, giữ Rancher/metrics-server/local-path.
- [x] Chạy lại kỹ thuật ST01/ST02, CJ01/CJ02 và đối chứng DB lỗi; có bằng chứng controller thực sự kích hoạt lịch.
- [x] Sửa báo cáo ngày hôm trước, múi giờ SQL và xử lý lỗi; dọn dữ liệu/tài nguyên thử về ban đầu.
- [x] Soạn [báo cáo và nội dung ôn bảo vệ](tv3-bao-cao.md), cập nhật [runbook](tv3-runbook.md)/[bàn giao](tv3-handover.md). Người thuyết trình tự ôn nội dung.
- [x] Hồi quy các UC sau khi bỏ mesh; kết quả tại [TV3-status](evidence/TV3-status.md).
- [ ] Cá nhân TV3 xác nhận lần chạy; TV1/TV2 ký chéo độc lập trên kiến trúc mới. Log Codex không thay chữ ký.
- Slide UC04/UC05: bỏ qua theo yêu cầu, không đánh dấu đã làm.

UC05 chuyển sang sidecar (những ô hoàn thành phía trên thuộc phiên bản doanh thu cũ):

- [x] Sửa source, manifest, bộ kiểm chứng và hướng dẫn theo log GET /productpage; giữ riêng UC04.
- [ ] Triển khai receiver/PVC/sidecar, chuyển Service targetPort 9081, tạm dừng CronJob doanh thu cũ.
- [ ] Chạy SC01/CJ01–CJ03, kiểm log sau khi thay Pod receiver, thu bằng chứng thật và ký chéo.
- [ ] Hồi quy UC01–UC03; HPA phải dùng ContainerResource đo container productpage.

---

## Cả nhóm (chung)
- [ ] **Kiểm tra chéo toàn bộ 10 ca** (RU01, RU02, SH01, SH02, HPA01, HPA02, ST01, ST02, CJ01, CJ02) — quy ước: 1 ca chỉ "Đạt" khi người khác tái hiện được.
- [ ] **Báo cáo + slide tổng** cho 5 UC.
- [ ] **Hoàn thiện 3 tài liệu deliverable** (đang giữ ngoài repo): đặc tả use case, hướng dẫn demo, prompt/sơ đồ kiến trúc; **render sơ đồ PlantUML/Mermaid ra ảnh** để chèn báo cáo (nguồn: [../usecases/diagrams/](../usecases/diagrams/)).

---

## Quy ước ký nhận
Một ca đổi sang **Đạt (đã ký chéo)** khi: có lệnh + output thật, có dọn về trạng thái gốc, và **một thành viên khác chạy lại được**. Ghi rõ người chạy, người kiểm tra chéo, ngày giờ vào file evidence tương ứng.

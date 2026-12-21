# Sơ đồ cho 5 UC — chức năng lõi Kubernetes

Hai sơ đồ dạng **code** (dễ sửa, render ra ảnh cho báo cáo):

| File | Loại | Dùng cho |
|---|---|---|
| [use-case-diagram.puml](use-case-diagram.puml) | UML Use Case | Slide/báo cáo phần "Mô hình use case" |
| [deployment-architecture.puml](deployment-architecture.puml) | Deployment Architecture | Phần "Kiến trúc triển khai" |

### Cách render ra ảnh PNG/SVG
- **Nhanh nhất:** mở https://www.plantuml.com/plantuml → dán nội dung `.puml` → tải PNG/SVG.
- **VS Code:** cài extension *PlantUML* (jebbs) → mở file → `Alt+D` xem trước → chuột phải *Export*.
- **CLI:** `java -jar plantuml.jar deployment-architecture.puml` (ra PNG cùng thư mục).

> Prompt tạo ảnh kiến trúc (bản K8s) nhóm giữ riêng ngoài repo.

---

## Xem nhanh trên GitHub/Markdown (Mermaid)

### Use case → cơ chế Kubernetes
```mermaid
flowchart LR
  Dev([Kỹ sư DevOps])
  Ops([Đội vận hành])
  subgraph K8S[Kubernetes System · 3 VM GCP · kubeadm + Calico + Rancher]
    UC1[UC01 Rolling update + rollback<br/>Deployment]
    UC2[UC02 Self-healing<br/>kubelet + ReplicaSet]
    UC3[UC03 Autoscaling<br/>HPA + metrics-server]
    UC4[UC04 Persistent storage<br/>StatefulSet + PVC]
    UC5[UC05 Báo cáo lượt mở Bookinfo<br/>CronJob -> Job]
  end
  Dev --> UC1
  Dev --> UC3
  Ops --> UC3
  Ops --> UC4
  Ops --> UC5
  UC5 -. include .-> UC4
```

### Kiến trúc triển khai (rút gọn)
```mermaid
flowchart TB
  Admin([DevOps / Vận hành]) -->|kubectl / Rancher| API

  subgraph CP[VM1 cp-01 · Control Plane · NoSchedule]
    API[kube-apiserver :6443]
    KCM[controller-manager<br/>Deployment/ReplicaSet UC01-02<br/>CronJob UC05]
    HPAC[HPA controller UC03]
    API --- KCM
    API --- HPAC
  end

  subgraph WK1[VM2 wk-01 · Worker]
    PP1[productpage Pods<br/>UC01/02/03]
    LG[load-generator UC03]
    MS[metrics-server UC03]
    KL1[kubelet: restart container<br/>fail liveness UC02]
  end

  subgraph WK2[VM3 wk-02 · Worker]
    PG[postgres-0 StatefulSet UC04]
    JOB[report Pod · Job UC05]
    VISITS[bookinfo-visits Pod]
    PV[(PV local-path<br/>PVC data-postgres-0 UC04)]
  end

  HPAC -. đọc CPU .-> MS
  HPAC -. scale .-> PP1
  KCM -. giữ replicas / rollout .-> PP1
  KCM -. tạo Job theo lịch .-> JOB
  PG --> PV
  Reader([Người đọc]) --> WEB[Service productpage NodePort 30080]
  WEB --> VISITS
  VISITS --> ORIGIN[Service productpage-origin 9080]
  ORIGIN --> PP1
  VISITS -->|Ghi sự kiện tải trang| PG
  JOB -->|Đếm lượt truy cập hôm trước| PG
```

# Architecture

```mermaid
flowchart LR
  Dev[Developer] -->|git push| GH[GitHub Actions]
  GH -->|test, scan, push| REG[(GHCR)]
  User[User] -->|port 30080| NG[Nginx]
  subgraph VM [RHEL VM]
    RUN[Self-hosted runner]
    subgraph K3S [k3s, namespace netq]
      NG --> API[FastAPI, 2 replicas]
      API -->|load champion model| ML[(MLflow)]
      PROM[Prometheus] -->|scrape metrics| API
      GRAF[Grafana] -->|query| PROM
      API -->|OTLP traces| JAE[Jaeger]
    end
    RUN -->|deploy.sh| API
  end
  GH -->|deploy job| RUN
  REG -->|image pull| API
```

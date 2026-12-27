# Network Quality Insights

A small ML service that predicts whether a network session will drop, with the platform around it: container, CI/CD, Kubernetes, monitoring and tracing. Runs on k3s on a single RHEL VM.

- [Architecture](docs/architecture.md)
- [Runbook](docs/runbook.md)

## What is in the repo

| Path | Content |
|---|---|
| `ml/train.py` | Synthetic data (50k rows), training, MLflow logging, model promotion |
| `app/main.py` | FastAPI: `/predict`, `/stats`, `/health`, `/metrics` |
| `tests/` | Unit tests with a fake model |
| `Dockerfile` | Slim Python image, non-root user |
| `.github/workflows/ci.yaml` | Lint, test, build, scan, push, deploy |
| `k8s/`, `nginx/`, `monitoring/` | Manifests and configuration |
| `deploy.sh`, `load.sh` | Deployment and load generation |

## How to run

Prerequisites: RHEL with k3s, `kubectl`, Python 3.12, a GitHub repo with GHCR.

1. Create the namespace and secrets (never committed):
   ```bash
   kubectl create namespace netq
   kubectl config set-context --current --namespace=netq
   kubectl create secret docker-registry ghcr-pull --docker-server=ghcr.io \
     --docker-username=<user> --docker-password=<token with read:packages>
   kubectl create secret generic grafana-admin --from-literal=password=<password>
   ```
2. Start MLflow and train the first model:
   ```bash
   kubectl apply -f k8s/mlflow.yaml
   kubectl rollout status deploy/mlflow
   kubectl port-forward svc/mlflow 5000:5000 &
   python3.12 -m venv .venv && source .venv/bin/activate
   pip install -r requirements-dev.txt
   python -m ml.train
   ```
3. Start tracing and monitoring:
   ```bash
   kubectl apply -f k8s/jaeger.yaml
   kubectl create configmap prometheus-conf --from-file=monitoring/prometheus.yml --from-file=monitoring/alerts.yml
   kubectl create configmap grafana-ds --from-file=monitoring/datasource.yml
   kubectl create configmap grafana-provider --from-file=monitoring/dashboards.yml
   kubectl create configmap grafana-json --from-file=monitoring/netq.json
   kubectl apply -f k8s/monitoring.yaml
   ```
4. Deploy the API and Nginx with an image that CI has pushed: `./deploy.sh <git-sha>`
5. Open `http://<vm-ip>:30080`. Reach Grafana (3000), Prometheus (9090), Jaeger (16686) and MLflow (5000) with `kubectl port-forward` and an SSH tunnel.

Automated deployment needs a self-hosted runner labelled `k3s`, a `runner` user and the restricted account in `k8s/deployer.yaml`.

## Design decisions

| Decision | Reason | Trade-off |
|---|---|---|
| k3s and plain YAML | Small and easy to explain | No templating for several environments |
| MLflow with SQLite on a volume | Simple registry on one node | Single point of failure |
| `champion` alias | Change model without rebuilding the image | Pods must restart |
| Model loaded at startup | Predictable request latency | New pods cannot start if MLflow is down |
| Image tagged with commit SHA | Traceable releases, easy rollback | Old tags accumulate |
| Self-hosted runner | No inbound access needed from GitHub | The runner host must be protected |

## Security

- Secrets are created in the cluster by command and are not in Git.
- Containers built here run as a non-root user.
- CI fails on fixable HIGH and CRITICAL vulnerabilities (Trivy, pinned by commit).
- The deploy account is limited to the `netq` namespace and cannot manage secrets.

## Limitations

- One VM, so this is not highly available.
- Synthetic data: the model only demonstrates the pipeline.
- Prometheus, Grafana and Jaeger lose their data on restart.
- Alerts appear in Prometheus only; there is no Alertmanager.
- The runner's Kubernetes token expires after 30 days.

## Screenshots

### MLflow registry
![MLflow registry](docs/screenshots/mlflow-registry.png)

### Grafana under load
![Grafana under load](docs/screenshots/grafana-load.png)

### Jaeger trace
![Jaeger trace](docs/screenshots/jaeger-trace.png)

# Runbook

Run commands from the repo root. The default namespace is `netq`.

## Deploy

Push to `main`. CI tests, builds, scans, pushes and deploys.
Manual deploy: `./deploy.sh <git-sha>`

Verify: `kubectl get pods` and `curl -s localhost:30080/health`

## Roll back the application

```bash
kubectl rollout history deploy/api
kubectl rollout undo deploy/api
kubectl rollout status deploy/api
```

Then `git revert` the bad commit, or the next pipeline run deploys it again.

## Roll back the model

With `kubectl port-forward svc/mlflow 5000:5000` running and the virtual environment active, replace `1` with the good version:

```bash
MLFLOW_TRACKING_URI=http://localhost:5000 python -c "from mlflow import MlflowClient; MlflowClient().set_registered_model_alias('netq-drop','champion','1')"
kubectl rollout restart deploy/api
```

## When an alert fires

View alerts with `kubectl port-forward svc/prometheus 9090:9090`, then open `http://localhost:9090/alerts`.

| Alert | Meaning | Check | Fix |
|---|---|---|---|
| ApiDown | No API pod is being scraped | `kubectl get pods`, `kubectl describe pod -l app=api`, `kubectl logs deploy/api` | Restore MLflow, or roll back the application |
| HighErrorRate | Over 5% of requests return 5xx | API logs, Jaeger traces, recent deploys | Roll back the application or model |
| HighLatencyP95 | p95 latency over 0.5 s | Jaeger span timings, `kubectl top pod` | Raise CPU limits or add replicas |

## Common problems

| Symptom | Check |
|---|---|
| `ImagePullBackOff` | The tag exists in GHCR and the `ghcr-pull` secret is valid |
| Deploy job stays queued | Runner service: `systemctl status 'actions.runner.*'` |
| Deploy fails with `Unauthorized` | Renew the token in `/home/runner/.kube/config` |
| No traces | Jaeger pod is running and `/predict` has been called |

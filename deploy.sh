#!/usr/bin/env bash
set -euo pipefail
TAG=${1:?usage: ./deploy.sh <git-sha>}
sed "s/IMAGE_TAG/$TAG/" k8s/api.yaml | kubectl apply -f -
kubectl -n netq create configmap nginx-conf --from-file=nginx/default.conf \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n netq create configmap nginx-web --from-file=nginx/index.html \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/nginx.yaml
kubectl -n netq rollout restart deploy/nginx
kubectl -n netq rollout status deploy/api --timeout=5m
kubectl -n netq rollout status deploy/nginx --timeout=2m

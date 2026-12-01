#!/usr/bin/env bash
# Secret is created from the command line: it is never written to Git.
set -euo pipefail
cd "$(dirname "$0")"
kubectl apply -f namespace.yaml
kubectl -n devsecops create secret generic app-secret \
  --from-literal=FLASK_SECRET_KEY="$(openssl rand -hex 32)" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f deployment.yaml
kubectl -n devsecops rollout status deploy/devsecops-app --timeout=120s

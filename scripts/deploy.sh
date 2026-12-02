#!/usr/bin/env bash
# Deploy: secret decrypted by SOPS at deploy time, image tag set from the CI commit SHA.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${REGISTRY:?}" "${IMAGE_TAG:?}"
sops -d k8s/secret.enc.yaml | kubectl apply -f -
sed "s#REGISTRY/devsecops-app:IMAGE_TAG.*#${REGISTRY}/devsecops-app:${IMAGE_TAG}#" k8s/deployment.yaml | kubectl apply -f -
kubectl -n devsecops rollout status deploy/devsecops-app --timeout=120s

#!/usr/bin/env bash
# Scenarios T1..T3 (T4 = the green pipeline + deploy). Run from repo root.
set -u
echo "== T1: fake AWS key must be rejected =="
echo 'AWS_KEY="AKIAIOSFODNN7EXAMPLE"; aws_secret="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"' > leak.txt
git add -f leak.txt && gitleaks protect --staged -v; echo "exit=$? (expected non-zero)"
git reset -q leak.txt; rm -f leak.txt
echo "== T2: privileged: true must fail IaC scan =="
sed 's/allowPrivilegeEscalation: false/privileged: true/' k8s/deployment.yaml > /tmp/bad-deploy.yaml
mkdir -p /tmp/t2 && cp /tmp/bad-deploy.yaml /tmp/t2/ && trivy config --severity HIGH,CRITICAL --exit-code 1 /tmp/t2; echo "exit=$? (expected 1)"
echo "== T3: unsigned image must be blocked by Kyverno =="
kubectl -n devsecops run unsigned --image="${REGISTRY:?}/devsecops-app:unsigned"; echo "exit=$? (expected non-zero)"

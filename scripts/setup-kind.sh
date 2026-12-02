#!/usr/bin/env bash
# Step 4: local cluster + Kyverno + policies.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${REGISTRY:?e.g. REGISTRY=ghcr.io/<user>}"
kind get clusters | grep -qx devsecops || kind create cluster --name devsecops
helm repo add kyverno https://kyverno.github.io/kyverno/ >/dev/null
helm upgrade --install kyverno kyverno/kyverno --version 3.9.2 --set admissionController.container.extraArgs.allowInsecureRegistry=true -n kyverno --create-namespace --wait
kubectl apply -f k8s/namespace.yaml
PUB="$(sed 's/^/                      /' cosign.pub)"
for f in kyverno/*.yaml; do
  REGISTRY="$REGISTRY" PUB="$PUB" python3 - "$f" <<'PY' | kubectl apply -f -
import os,sys,re
t=open(sys.argv[1]).read().replace("REGISTRY",os.environ["REGISTRY"])
t=re.sub(r"^ *COSIGN_PUBLIC_KEY_PLACEHOLDER",os.environ["PUB"],t,flags=re.M)
print(t)
PY
done
kubectl apply -f k8s/networkpolicy.yaml

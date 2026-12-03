# TP 4 — Sécurisation de la supply chain et Policy-as-Code

Chaîne Zero-Trust : aucun artefact ne s'exécute sur le cluster s'il n'a pas été analysé et signé par le pipeline.

```
commit ─► secret-scan ─► iac-scan ─► build + scan image + SBOM + signature ─► registre
(Gitleaks)  (Gitleaks)    (Trivy config)   (Trivy, Syft, Cosign)                 │
                                                                                 ▼
                                          kubectl apply ─► Kyverno : signature + durcissement
```

| Étape | Outil | Fichiers |
|---|---|---|
| 1. Secrets | Gitleaks (hook pre-commit + CI, historique complet), SOPS + Age | `.pre-commit-config.yaml`, `.gitleaks.toml`, `.gitleaksignore`, `.sops.yaml`, `k8s/secret.enc.yaml` |
| 2. IaC | Trivy `config` (échec sur HIGH/CRITICAL), manifestes durcis, NetworkPolicy | `k8s/deployment.yaml`, `k8s/networkpolicy.yaml` |
| 3. Supply chain | Syft (SBOM CycloneDX), Cosign (signature par digest) | `.github/workflows/supply-chain.yml`, `cosign.pub` |
| 4. Policy-as-Code | Kyverno (`ClusterPolicy` en `Enforce`) sur Kind | `kyverno/verify-images.yaml`, `kyverno/restrict-pods.yaml` |

### Pipeline (`.github/workflows/supply-chain.yml`)

`secret-scan` → `iac-scan` → `build-sign`. Secrets GitHub requis : `COSIGN_PRIVATE_KEY`, `COSIGN_PASSWORD`. L'image est poussée sur GHCR avec le SHA du commit comme tag, scannée, accompagnée d'un SBOM (artefact du build + attestation), puis signée.

### Secrets (SOPS + Age)

La valeur est chiffrée dans Git ; la clé privée Age (`age.key`) et la clé Cosign (`cosign.key`) restent hors dépôt (`.gitignore`).

```bash
age-keygen -o age.key                     # puis mettre la clé publique dans .sops.yaml
sops -e -i k8s/secret.enc.yaml            # chiffrer
SOPS_AGE_KEY_FILE=age.key sops -d k8s/secret.enc.yaml
cosign generate-key-pair                  # cosign.key (CI) / cosign.pub (versionnée)
```

### Environnement local de démonstration (Kind + Kyverno)

Pré-requis : `docker`, `kind`, `kubectl`, `helm`, `cosign`, `syft`, `trivy`, `gitleaks`, `sops`, `age`.

```bash
# cluster Kind + registre local (kind-registry:5000) + Kyverno 3.9.2 + politiques + NetworkPolicies
REGISTRY=kind-registry:5000 ./scripts/setup-kind.sh

# construire, pousser et signer une image
docker build -f Dockerfile.secure -t localhost:5001/devsecops-app:1.0.0 .
docker push localhost:5001/devsecops-app:1.0.0
DIG=$(docker inspect --format '{{index .RepoDigests 0}}' localhost:5001/devsecops-app:1.0.0 | cut -d@ -f2)
COSIGN_PASSWORD=... cosign sign --yes --key cosign.key --allow-insecure-registry \
  --use-signing-config=false --new-bundle-format=false --tlog-upload=false localhost:5001/devsecops-app@$DIG

# déployer (secret déchiffré par SOPS, tag injecté)
SOPS_AGE_KEY_FILE=age.key REGISTRY=kind-registry:5000 IMAGE_TAG=1.0.0 ./scripts/deploy.sh
```

Notes de version : Kyverno est figé en 1.19.2 (la 1.20 refuse de créer des `ClusterPolicy`) ; Cosign 3 signe par défaut dans un format que Kyverno 1.19 ne lit pas, d'où `--new-bundle-format=false`. Le registre local est en HTTP (`allowInsecureRegistry`) : pour la démonstration uniquement.

### Scénarios de validation

| Test | Action | Résultat attendu |
|---|---|---|
| T1 | Indexer une fausse clé AWS | Gitleaks rejette (exit 1) |
| T2 | `privileged: true` dans le manifeste | `trivy config` échoue (KSV-0017) |
| T3 | `kubectl apply -f demo/pod-unsigned.yaml` | Refusé par Kyverno : `no signatures found` |
| T4 | `kubectl apply -f demo/pod-signed.yaml` / pipeline complet | Pod `Running`, image réécrite en `@sha256:…`, SBOM généré |

`./scripts/validate.sh` exécute T1 à T3 (nécessite `REGISTRY` pour T3). Les journaux de la session de validation sont dans `evidence/`. Pour que le hook local bloque les commits : `pip install pre-commit && pre-commit install`.

### Limites

- Signature à clé (et non *keyless* Sigstore) ; mot de passe de démonstration à régénérer pour un usage réel.
- La règle `disallow-latest-tag` n'est pas démontrée isolément (la vérification de signature refuse le Pod en premier).
- Étape 5 (bonus, DefectDojo) non réalisée.

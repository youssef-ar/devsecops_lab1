# TP 1 — SAST et SCA (état initial volontairement vulnérable)

Ce dépôt fournit une application Flask minimale et son infrastructure Docker pour réaliser le TP. **Cette version est l'état avant corrections** : les vulnérabilités sont présentes volontairement afin que les scans produisent un rapport exploitable.

## Pré-requis

- Git
- Docker avec le plugin Docker Compose

## 1. Démarrer l'application

Définir les secrets avant de démarrer les conteneurs lorsque cela est possible. Ne jamais les committer dans Git :

```bash
export FLASK_SECRET_KEY="$(openssl rand -hex 32)"
export NVD_API_KEY="votre_cle_nvd"
```

`FLASK_SECRET_KEY` est recommandé pour conserver la même clé entre les redémarrages. Si elle n'est pas définie, l'application génère une clé aléatoire au démarrage ; les commandes Docker comme `docker compose down` restent ainsi utilisables sans variable d'environnement.

```bash
docker compose build
docker compose up -d app
```

L'application est disponible sur <http://localhost:5000>.

Endpoints de démonstration :

- `/health` : contrôle de santé
- `/users?name=Alice` : recherche utilisateur (construction SQL non sûre et rendu HTML non sûr)
- `/diagnostics?command=echo%20hello` : exécution de diagnostic non sûre

Pour observer les logs :

```bash
docker compose logs -f app
```

## 2. Scan SAST avec SonarQube

Le service `sonarqube` démarre le serveur SonarQube sur <http://localhost:9000>. Le premier démarrage peut prendre une à deux minutes :

```bash
docker compose --profile scan up -d sonarqube
```

Ouvrir SonarQube, se connecter avec `admin` / `admin`, changer le mot de passe si demandé, puis créer un token utilisateur dans **My Account → Security**. Exporter ensuite ce token dans le terminal :

```bash
export SONAR_TOKEN="votre_token_sonarqube"
```

Lancer l'analyse depuis le conteneur scanner :

```bash
docker compose --profile scan run --rm sonar-scanner
```

Consulter le projet `devsecops-tp1` dans SonarQube et relever au minimum deux problèmes de sécurité. Dans le compte-rendu, noter la règle, la gravité, le fichier, la ligne et le risque. Les règles exactes dépendent de la version de SonarQube et de son analyseur Python.

## 3. Scan SCA avec OWASP Dependency-Check

Dependency-Check est l'outil SCA utilisé pour ce TP. La version actuelle nécessite une clé API NVD pour télécharger une nouvelle base CVE. Créer une clé gratuite sur <https://nvd.nist.gov/developers/request-an-api-key>, puis l'exporter :

```bash
export NVD_API_KEY="votre_cle_nvd"
```

La configuration refuse maintenant de démarrer si cette variable n'est pas définie, au lieu de lancer un téléchargement avec une clé vide.

```bash
docker compose --profile scan run --rm dependency-check
```

Les rapports HTML, JSON et XML sont créés dans `reports/dependency-check/`. Le premier lancement peut être long car la base CVE est téléchargée.

Si une première tentative a échoué pendant la mise à jour de la base, supprimer uniquement le volume de cache Dependency-Check puis relancer :

```bash
docker compose down
docker volume rm devsecops_dependency-check-data 2>/dev/null || true
mkdir -p reports/dependency-check
docker compose --profile scan run --rm dependency-check
```

La dépendance `requests==2.19.1` est volontairement ancienne. Le service scanne directement `/src/requirements.txt` et active l'analyseur Python expérimental ; cela est nécessaire pour éviter un rapport indiquant `Dependencies Scanned: 0`. Vérifier dans le rapport les CVE associées et expliquer pourquoi une version corrigée doit être utilisée plutôt que de masquer le résultat.

## 4. Corrections SAST appliquées

- La protection CSRF est activée globalement avec `Flask-WTF` et une clé secrète fournie par `FLASK_SECRET_KEY`.
- La base SQLite n'est plus créée dans `/tmp` ; elle est stockée dans `/data` dans le conteneur, ou dans `data/` en exécution locale.
- L'application utilise `127.0.0.1` par défaut. Le service Docker fournit explicitement `HOST=0.0.0.0` afin que le port publié soit accessible depuis l'hôte ; cette exception est limitée au déploiement conteneurisé.

Reconstruire après modification :

```bash
docker compose down
docker compose build --no-cache app
docker compose up -d app
```

## 5. Démonstration attendue avant correction

1. Montrer l'état initial du dépôt et les versions de `requirements.txt`.
2. Démarrer l'application et présenter les endpoints.
3. Exécuter les deux scans et conserver les rapports dans `reports/`.
4. Sélectionner au moins deux problèmes SAST SonarQube et une dépendance vulnérable.
5. **Ne pas appliquer les corrections dans cette étape** : elles constituent la suite du TP.

## Structure

- `app.py` : application Flask volontairement vulnérable
- `requirements.txt` : dépendances volontairement obsolètes
- `Dockerfile` : image de l'application
- `docker-compose.yml` : application, SonarQube, scanner et SCA
- `reports/` : rapports Dependency-Check générés localement (ignorés par Git)

## Nettoyage

```bash
docker compose down -v
```

## TP3 — Sécurité des conteneurs et monitoring runtime

1. **Scan d'image (Trivy)** : `trivy image devsecops-app:before` → 229 vulnérabilités dont 54 HIGH (base Debian). Rapports : `reports/tp3/trivy-*.txt|json`.
2. **Dockerfile durci** (`Dockerfile.secure`) : multi-stage, base Chainguard minimale (sans shell ni gestionnaire de paquets), utilisateur `nonroot`, venv copié seul, gunicorn, aucun secret dans l'image. Résultat : 128 Mo → 92 Mo, 3 vulnérabilités restantes (1 HIGH : setuptools de l'image de base, non importable au runtime).
   ```bash
   docker build -f Dockerfile.secure -t devsecops-app:after .
   trivy image devsecops-app:after
   ```
3. **Secrets Kubernetes** : `k8s/deploy.sh` crée le Secret `app-secret` en ligne de commande (jamais dans Git) et le monte via `secretKeyRef`. Le Pod tourne avec `runAsNonRoot`, `readOnlyRootFilesystem`, `drop ALL`, Pod Security `restricted`. Preuve : `GET /secret-check` → `{"secret_injected": true}` (`reports/tp3/secrets-demo.txt`).
4. **Falco** (`helm install falco falcosecurity/falco -f k8s/falco-rules.yaml`, driver `modern_ebpf`) : règle personnalisée *Shell spawned in app container*. Simulation : `kubectl exec legacy-app -- sh` → alerte dans `reports/tp3/falco-alert.txt`. L'image durcie, sans shell, refuse l'exécution (`exec: "sh": executable file not found`).

## TP4 — Sécurisation de la supply chain et Policy-as-Code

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

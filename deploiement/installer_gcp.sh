#!/usr/bin/env bash
# =============================================================================
#  CarbuScope – installation complète sur Google Cloud
#
#  À lancer dans Cloud Shell, depuis le dossier carbuscope :
#      bash deploiement/installer_gcp.sh <ID_DU_PROJET>
#
#  Le script peut être relancé sans risque : ce qui existe déjà est conservé.
# =============================================================================
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Donne l'ID de ton projet, par exemple : bash deploiement/installer_gcp.sh carbuscope-481203"
  exit 1
fi
PROJET="$1"
REGION="europe-west1"          # Belgique : proche de la France, toutes les briques disponibles
BUCKET_BRUT="${PROJET}-brut"
BUCKET_CHAOS="${PROJET}-chaos"
SA_NOM="collecte"
SA="${SA_NOM}@${PROJET}.iam.gserviceaccount.com"
export CLOUDSDK_CORE_DISABLE_PROMPTS=1

etape() { printf '\n\033[1;35m▶ %s\033[0m\n' "$*"; }
ok()    { printf '  \033[32m✔ %s\033[0m\n' "$*"; }

etape "1/11 Projet ${PROJET}"
gcloud config set project "${PROJET}" >/dev/null
NUMERO_PROJET="$(gcloud projects describe "${PROJET}" --format='value(projectNumber)')"
ok "projet sélectionné (n° ${NUMERO_PROJET})"

etape "2/11 Activation des services Google Cloud (1 à 2 minutes)"
gcloud services enable \
  run.googleapis.com cloudscheduler.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com firestore.googleapis.com bigquery.googleapis.com \
  secretmanager.googleapis.com storage.googleapis.com logging.googleapis.com \
  iam.googleapis.com
ok "services activés"

etape "3/11 Zone brute et zone chaos (Cloud Storage)"
for BUCKET in "${BUCKET_BRUT}" "${BUCKET_CHAOS}"; do
  if gcloud storage buckets describe "gs://${BUCKET}" >/dev/null 2>&1; then
    ok "gs://${BUCKET} existe déjà"
  else
    # Accès uniforme par IAM + accès public interdit. Le chiffrement est automatique.
    gcloud storage buckets create "gs://${BUCKET}" --location="${REGION}" \
      --uniform-bucket-level-access --public-access-prevention
    ok "gs://${BUCKET} créé"
  fi
done
if ! gcloud storage objects describe "gs://${BUCKET_CHAOS}/switches.json" >/dev/null 2>&1; then
  gcloud storage cp chaos/switches.json "gs://${BUCKET_CHAOS}/switches.json"
fi
for SOURCE in carburants eia_brent frankfurter jours_feries; do
  echo "Déposer ici un faux fichier de réponse pour la source ${SOURCE}." \
    | gcloud storage cp - "gs://${BUCKET_CHAOS}/${SOURCE}/LISEZ-MOI.txt" >/dev/null
done
ok "zone chaos prête (switches.json + un dossier par source)"

etape "4/11 Base NoSQL (Firestore)"
if gcloud firestore databases describe --database='(default)' >/dev/null 2>&1; then
  ok "Firestore existe déjà"
else
  gcloud firestore databases create --location="${REGION}" --type=firestore-native
  ok "Firestore créé"
fi

etape "5/11 Entrepôt (BigQuery) : couches brut, nettoyé, métier"
for COUCHE in brut nettoye metier supervision; do
  if bq --project_id="${PROJET}" show --dataset "${PROJET}:${COUCHE}" >/dev/null 2>&1; then
    ok "dataset ${COUCHE} existe déjà"
  else
    bq --project_id="${PROJET}" --location="${REGION}" mk --dataset "${PROJET}:${COUCHE}" >/dev/null
    ok "dataset ${COUCHE} créé"
  fi
done

etape "6/11 Clé EIA dans le coffre à secrets (Secret Manager)"
if gcloud secrets describe eia-api-key >/dev/null 2>&1; then
  ok "le secret eia-api-key existe déjà"
else
  read -rsp "  Colle ta clé EIA puis appuie sur Entrée (elle ne s'affiche pas) : " CLE_EIA; echo
  printf '%s' "${CLE_EIA}" | gcloud secrets create eia-api-key --data-file=- >/dev/null
  unset CLE_EIA
  ok "clé enregistrée dans Secret Manager (jamais dans le code)"
fi

etape "7/11 Compte de service « collecte » et droits minimum"
if ! gcloud iam service-accounts describe "${SA}" >/dev/null 2>&1; then
  gcloud iam service-accounts create "${SA_NOM}" --display-name="CarbuScope – collecte"
  sleep 10   # laisse le temps au compte d'être visible partout
fi
for BUCKET in "${BUCKET_BRUT}" "${BUCKET_CHAOS}"; do
  gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" \
    --member="serviceAccount:${SA}" --role=roles/storage.objectAdmin >/dev/null
done
gcloud secrets add-iam-policy-binding eia-api-key \
  --member="serviceAccount:${SA}" --role=roles/secretmanager.secretAccessor >/dev/null
for ROLE in roles/datastore.user roles/run.invoker roles/bigquery.jobUser roles/bigquery.dataEditor; do
  gcloud projects add-iam-policy-binding "${PROJET}" --condition=None \
    --member="serviceAccount:${SA}" --role="${ROLE}" >/dev/null
done
# Le compte qui construit l'image Docker a besoin de ce rôle dans les projets récents.
gcloud projects add-iam-policy-binding "${PROJET}" --condition=None \
  --member="serviceAccount:${NUMERO_PROJET}-compute@developer.gserviceaccount.com" \
  --role=roles/run.builder >/dev/null
ok "droits donnés (seulement ce qui est nécessaire)"

etape "8/11 Construction et déploiement des jobs (Cloud Run Jobs, 5 à 8 minutes)"
COMMUN=(--region="${REGION}" --service-account="${SA}"
        --set-env-vars="CARBUSCOPE_MODE=gcp,GCP_PROJECT_ID=${PROJET},BUCKET_BRUT=${BUCKET_BRUT},BUCKET_CHAOS=${BUCKET_CHAOS}"
        --set-secrets="EIA_API_KEY=eia-api-key:latest"
        --max-retries=1 --task-timeout=1200 --memory=1Gi)
gcloud run jobs deploy collecte-carburants --source=. "${COMMUN[@]}" --args=collecte,carburants
IMAGE="$(gcloud run jobs describe collecte-carburants --region="${REGION}" \
          --format='value(spec.template.spec.template.spec.containers[0].image)')"
gcloud run jobs deploy collecte-quotidienne --image="${IMAGE}" "${COMMUN[@]}" --args=collecte,quotidien
# Transformation : chargement dans BigQuery + dbt (couches nettoyé et métier + tests qualité).
gcloud run jobs deploy transformation --image="${IMAGE}" "${COMMUN[@]}" \
  --command=bash --args=/app/transformer.sh
ok "3 jobs déployés : collecte-carburants, collecte-quotidienne, transformation"

etape "9/11 Planification (Cloud Scheduler)"
planifier() {  # nom, horaire, job
  local URI="https://run.googleapis.com/v2/projects/${PROJET}/locations/${REGION}/jobs/$3:run"
  local OPTIONS=(--location="${REGION}" --schedule="$2" --time-zone="Europe/Paris"
                 --uri="${URI}" --http-method=POST --oauth-service-account-email="${SA}")
  if gcloud scheduler jobs describe "$1" --location="${REGION}" >/dev/null 2>&1; then
    gcloud scheduler jobs update http "$1" "${OPTIONS[@]}" >/dev/null
  else
    gcloud scheduler jobs create http "$1" "${OPTIONS[@]}" >/dev/null
  fi
  ok "$1 : $2"
}
planifier planif-carburants "*/15 * * * *" collecte-carburants   # toutes les 15 minutes
planifier planif-quotidienne "30 17 * * *" collecte-quotidienne  # 17h30, après la publication BCE
planifier planif-transformation "5 * * * *" transformation       # toutes les heures

etape "10/11 Deux rôles d'accès : ingénierie et lecture métier"
# Rôle ingénierie = compte « collecte » (écrit partout). Rôle lecture métier = compte
# « lecture-metier » : lit seulement le dataset metier (utilisé par l'API et le tableau de bord).
SA_LECTURE="lecture-metier@${PROJET}.iam.gserviceaccount.com"
if ! gcloud iam service-accounts describe "${SA_LECTURE}" >/dev/null 2>&1; then
  gcloud iam service-accounts create lecture-metier --display-name="CarbuScope – lecture métier"
  sleep 10
fi
gcloud projects add-iam-policy-binding "${PROJET}" --condition=None \
  --member="serviceAccount:${SA_LECTURE}" --role=roles/bigquery.jobUser >/dev/null
# Droit de lecture sur le seul dataset metier (instruction SQL GRANT de BigQuery).
bq query --project_id="${PROJET}" --use_legacy_sql=false --quiet \
  "GRANT \`roles/bigquery.dataViewer\` ON SCHEMA \`${PROJET}.metier\` TO 'serviceAccount:${SA_LECTURE}'"
# Et sur le dataset supervision, pour l'onglet « Santé de la plateforme » du tableau de bord.
bq query --project_id="${PROJET}" --use_legacy_sql=false --quiet \
  "GRANT \`roles/bigquery.dataViewer\` ON SCHEMA \`${PROJET}.supervision\` TO 'serviceAccount:${SA_LECTURE}'"
ok "lecture-metier : lecture seule sur les datasets metier et supervision"

etape "11/11 API (Cloud Run, documentation Swagger sur /docs)"
gcloud run deploy carbuscope-api --image="${IMAGE}" --region="${REGION}" \
  --service-account="${SA_LECTURE}" --set-env-vars="GCP_PROJECT_ID=${PROJET}" \
  --command=uvicorn --args=carbuscope.api:app,--host,0.0.0.0,--port,8080 \
  --allow-unauthenticated --max-instances=2 --memory=512Mi >/dev/null
URL_API="$(gcloud run services describe carbuscope-api --region="${REGION}" --format='value(status.url)')"
ok "API en ligne : ${URL_API}/docs"
ok "Tableau de bord : ${URL_API}/tableau-de-bord"

etape "Premier lancement, pour vérifier"
gcloud run jobs execute collecte-carburants --region="${REGION}" --wait
gcloud run jobs execute collecte-quotidienne --region="${REGION}" --wait || \
  echo "  ⚠ La collecte quotidienne a une erreur : regarde les logs (commande plus bas)."
gcloud run jobs execute transformation --region="${REGION}" --wait || \
  echo "  ⚠ La transformation a une erreur : regarde les logs (commande plus bas)."

printf '\n\033[1;32m✔ Installation terminée. La collecte tourne toute seule.\033[0m\n\n'
echo "Fichiers bruts collectés :"
gcloud storage ls -r "gs://${BUCKET_BRUT}/**" | tail -n 10
cat <<FIN

API : ${URL_API}/docs

Commandes utiles :
  • Voir les derniers logs :
      gcloud logging read 'resource.type="cloud_run_job"' --limit=20 --format='value(jsonPayload.message,jsonPayload.source,jsonPayload.lot_id)'
  • Donner à ta prof l'accès à la zone chaos (et à rien d'autre) :
      gcloud storage buckets add-iam-policy-binding gs://${BUCKET_CHAOS} --member=user:EMAIL_DE_LA_PROF --role=roles/storage.objectAdmin
FIN

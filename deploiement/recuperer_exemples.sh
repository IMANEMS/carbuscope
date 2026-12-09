#!/usr/bin/env bash
# Copie la dernière réponse brute de chaque source dans exemples/ (à lancer dans Cloud Shell).
# La clé EIA est déjà masquée par le connecteur : ces fichiers peuvent aller sur GitHub.
set -euo pipefail
if [ $# -lt 1 ]; then echo "Usage : bash deploiement/recuperer_exemples.sh <ID_DU_PROJET>"; exit 1; fi
BUCKET="gs://$1-brut"
mkdir -p exemples
for SOURCE in carburants eia_brent frankfurter jours_feries; do
  DERNIER="$(gcloud storage ls -r "${BUCKET}/${SOURCE}/**" 2>/dev/null | grep -v '/$' | sort | tail -n 1 || true)"
  if [ -z "${DERNIER}" ]; then echo "⚠ aucun fichier pour ${SOURCE}"; continue; fi
  EXT="${DERNIER##*.}"
  gcloud storage cp "${DERNIER}" "exemples/${SOURCE}_exemple.${EXT}" >/dev/null
  echo "✔ exemples/${SOURCE}_exemple.${EXT}"
done
if grep -rqi "api_key=[A-Za-z0-9]\{20,\}" exemples/ 2>/dev/null; then
  echo "⚠ Une clé semble présente dans exemples/ : ne pas envoyer sur GitHub !"
fi

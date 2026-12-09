#!/usr/bin/env bash
# Job « transformation » (toutes les heures) :
#   1. charge les nouveaux fichiers bruts dans BigQuery (couche brut, sans doublon) ;
#   2. dbt construit les couches nettoyé et métier, puis lance les tests de qualité.
# Si un test bloquant échoue, le job se termine en erreur : c'est une alerte technique.
set -euo pipefail
export DBT_TARGET_PATH=/tmp/dbt-target DBT_LOG_PATH=/tmp/dbt-logs
carbuscope charger
cd /app/dbt
dbt build --profiles-dir . --fail-fast

-- Résumé : part des heures où le SLA a été respecté (7 derniers jours,
-- depuis la mise en service). Objectif : ≥ 95 %.
select
    count(*) as nb_heures,
    countif(sla_respecte) as nb_heures_ok,
    safe_divide(countif(sla_respecte), count(*)) as taux_respect_sla,
    safe_divide(countif(sla_respecte), count(*)) >= 0.95 as objectif_atteint
from {{ ref('sla_fraicheur_horaire') }}

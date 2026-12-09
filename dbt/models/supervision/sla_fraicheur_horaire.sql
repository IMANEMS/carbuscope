{#
  Mesure du SLA de fraîcheur, heure par heure, sur les 7 derniers jours :
  à chaque heure, quel âge avait le prix le plus récent des carburants ?
  SLA respecté si l'âge est ≤ 45 minutes. Objectif : 95 % des heures.
#}
with heures as (
    select heure
    from unnest(generate_timestamp_array(
        timestamp_trunc(timestamp_sub(current_timestamp(), interval 7 day), hour),
        timestamp_trunc(current_timestamp(), hour),
        interval 1 hour
    )) as heure
),

lots as (
    select collecte_utc
    from {{ source('brut', 'lots_charges') }}
    where source = 'carburants' and nb_lignes > 0
        and collecte_utc > timestamp_sub(current_timestamp(), interval 8 day)
),

ages as (
    select
        heure,
        (select max(collecte_utc) from lots where lots.collecte_utc <= heures.heure)
            as dernier_lot_utc
    from heures
)

select
    heure,
    dernier_lot_utc,
    timestamp_diff(heure, dernier_lot_utc, minute) as age_minutes,
    coalesce(timestamp_diff(heure, dernier_lot_utc, minute) <= 45, false) as sla_respecte
from ages

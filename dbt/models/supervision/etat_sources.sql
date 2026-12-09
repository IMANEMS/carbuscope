-- Tableau de santé : pour chaque source, dernier lot collecté, âge, volumes et lots en erreur (24 h).
with lots as (
    select
        source,
        lot_id,
        collecte_utc,
        nb_lignes
    from {{ source('brut', 'lots_charges') }}
    where collecte_utc > timestamp_sub(current_timestamp(), interval 7 day)
)

select
    source,
    max(collecte_utc) as dernier_lot_utc,
    timestamp_diff(current_timestamp(), max(collecte_utc), minute) as age_minutes,
    case source
        when 'carburants' then timestamp_diff(current_timestamp(), max(collecte_utc), minute) <= 45
        else timestamp_diff(current_timestamp(), max(collecte_utc), hour) <= 26
    end as sla_respecte,
    countif(collecte_utc > timestamp_sub(current_timestamp(), interval 24 hour)) as nb_lots_24h,
    sum(if(collecte_utc > timestamp_sub(current_timestamp(), interval 24 hour), nb_lignes, 0))
        as nb_lignes_24h,
    countif(nb_lignes = 0 and collecte_utc > timestamp_sub(current_timestamp(), interval 24 hour))
        as nb_lots_illisibles_24h
from lots
group by source

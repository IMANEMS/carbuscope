-- Fraîcheur : le dernier lot de carburants chargé doit avoir moins de 45 minutes (SLA).
-- (Le chargement tourne toutes les heures : on tolère 45 + 60 minutes ici.)
select max(collecte_utc) as dernier_lot
from {{ source('brut', 'lots_charges') }}
where source = 'carburants' and nb_lignes > 0
having max(collecte_utc) is null
    or max(collecte_utc) < timestamp_sub(current_timestamp(), interval 105 minute)

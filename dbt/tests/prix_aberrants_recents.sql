{{ config(severity='error', warn_if='>0', error_if='>500') }}
-- Bornes : prix hors de [prix_min ; prix_max] collectés dans les dernières 24 h.
-- Quelques-uns = avertissement ; beaucoup = erreur (ex. prix × 100 un jour de chaos).
select station_id, code_produit, prix_eur_litre, lot_id
from {{ ref('stg_prix_carburants') }}
where not prix_plausible
    and collecte_utc > timestamp_sub(current_timestamp(), interval 24 hour)

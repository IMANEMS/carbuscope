{{ config(severity='warn') }}
-- Complétude : un lot de carburants normal donne environ 41 600 lignes (31 800 prix + 9 800 stations).
-- Bien moins = fichier tronqué ou source en panne partielle.
select lot_id, nb_lignes
from {{ source('brut', 'lots_charges') }}
where source = 'carburants'
    and collecte_utc > timestamp_sub(current_timestamp(), interval 24 hour)
    and nb_lignes between 1 and 30000

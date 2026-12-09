{#
  Prix à la pompe nettoyés.
  Grain : un prix publié par une station, pour un produit, à une heure de mise à jour.
  Incrémental : à chaque passage, on ne traite que les lignes collectées depuis le dernier passage.
#}
{{ config(
    materialized='incremental',
    incremental_strategy='merge',
    unique_key=['station_id', 'code_produit', 'maj_utc'],
    partition_by={'field': 'maj_utc', 'data_type': 'timestamp', 'granularity': 'day'},
    cluster_by=['code_produit', 'station_id'],
    on_schema_change='append_new_columns'
) }}

with brut as (
    select *
    from {{ source('brut', 'prix_carburants') }}
    {% if is_incremental() %}
    where collecte_utc > (select coalesce(max(collecte_utc), timestamp('2000-01-01')) from {{ this }})
    {% endif %}
),

typees as (
    select
        brut.station_id,
        produits.code_produit,
        brut.carburant_id,
        safe_cast(brut.valeur as float64) as prix_eur_litre,
        -- Le flux donne l'heure de Paris sans fuseau : on la convertit en UTC.
        timestamp(safe.parse_datetime('%Y-%m-%d %H:%M:%S', brut.maj), 'Europe/Paris') as maj_utc,
        brut.lot_id,
        brut.collecte_utc
    from brut
    left join {{ ref('produits') }} as produits
        on produits.id_flux_carburants = brut.carburant_id
)

select
    *,
    coalesce(prix_eur_litre between {{ var('prix_min') }} and {{ var('prix_max') }}, false)
        as prix_plausible
from typees
where maj_utc is not null
qualify row_number() over (
    partition by station_id, code_produit, maj_utc order by collecte_utc, lot_id
) = 1

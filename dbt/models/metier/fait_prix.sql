{#
  Table de faits des prix.
  GRAIN : un prix publié par une source, pour un produit, en un lieu, à un horodatage.
    - pompe : station × produit × heure de mise à jour ;
    - Brent : produit PETROLE_BRUT × jour, lieu « SANS_LIEU ».
  Tous les prix sont aussi exprimés en euros par litre pour être comparables.
  Partitionnée par jour et regroupée par produit et station : une requête sur quelques jours
  et un produit ne lit qu'une petite partie de la table.
#}
{{ config(
    partition_by={'field': 'date_prix', 'data_type': 'date', 'granularity': 'day'},
    cluster_by=['code_produit', 'station_id']
) }}

with pompe as (
    select
        'carburants' as code_source,
        prix.code_produit,
        prix.station_id,
        station.cle_station,
        date(prix.maj_utc, 'Europe/Paris') as date_prix,
        prix.maj_utc as horodatage_utc,
        prix.prix_eur_litre as prix_origine,
        'EUR par litre' as unite_origine,
        cast(null as float64) as eur_pour_1_usd,
        prix.prix_eur_litre,
        prix.prix_plausible,
        prix.lot_id
    from {{ ref('stg_prix_carburants') }} as prix
    -- La version de la station valable au moment où le prix a été collecté (SCD2).
    left join {{ ref('dim_station') }} as station
        on station.station_id = prix.station_id
        and prix.collecte_utc >= station.valide_depuis
        and prix.collecte_utc < coalesce(station.valide_jusqua, timestamp('9999-12-31'))
    where prix.code_produit is not null
),

brent as (
    select
        'eia_brent',
        'PETROLE_BRUT',
        'SANS_LIEU',
        'SANS_LIEU',
        date_prix,
        timestamp(date_prix, 'UTC'),
        prix_usd_baril,
        'USD par baril',
        eur_pour_1_usd,
        prix_eur_litre,
        coalesce(prix_usd_baril between 10 and 300, false),
        lot_id
    from {{ ref('brent_eur_litre') }}
)

select * from pompe
union all
select * from brent

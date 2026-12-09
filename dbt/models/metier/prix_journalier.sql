{#
  Prix en vigueur à la fin de chaque jour, pour chaque station et produit.
  Un prix reste valable tant que la station n'en publie pas un nouveau : on « propage »
  le dernier prix connu jour après jour. On démarre au premier jour de collecte.
#}
{{ config(
    partition_by={'field': 'date_jour', 'data_type': 'date', 'granularity': 'day'},
    cluster_by=['code_produit', 'station_id']
) }}

with debut as (
    select min(date(collecte_utc, 'Europe/Paris')) as premier_jour
    from {{ ref('stg_prix_carburants') }}
),

dernier_par_jour as (
    select
        prix.station_id,
        prix.code_produit,
        greatest(date(prix.maj_utc, 'Europe/Paris'), debut.premier_jour) as date_jour,
        array_agg(
            struct(prix.prix_eur_litre as prix, date(prix.maj_utc, 'Europe/Paris') as date_maj)
            order by prix.maj_utc desc limit 1
        )[offset(0)] as dernier
    from {{ ref('stg_prix_carburants') }} as prix
    cross join debut
    where prix.prix_plausible and prix.code_produit is not null
    group by 1, 2, 3
),

grille as (
    select station_id, code_produit, date_jour
    from (
        select station_id, code_produit, min(date_jour) as premier
        from dernier_par_jour
        group by 1, 2
    ),
    unnest(generate_date_array(premier, current_date('Europe/Paris'))) as date_jour
),

propage as (
    select
        grille.station_id,
        grille.code_produit,
        grille.date_jour,
        last_value(dernier_par_jour.dernier.prix ignore nulls) over fenetre as prix_eur_litre,
        last_value(dernier_par_jour.dernier.date_maj ignore nulls) over fenetre as date_derniere_maj
    from grille
    left join dernier_par_jour
        on dernier_par_jour.station_id = grille.station_id
        and dernier_par_jour.code_produit = grille.code_produit
        and dernier_par_jour.date_jour = grille.date_jour
    window fenetre as (
        partition by grille.station_id, grille.code_produit order by grille.date_jour
    )
)

select
    *,
    date_diff(date_jour, date_derniere_maj, day) as age_jours,
    date_diff(date_jour, date_derniere_maj, day) <= {{ var('age_max_jours') }} as prix_recent
from propage

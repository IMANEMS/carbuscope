{#
  Q5 – Est-ce que le prix du gazole monte de façon anormale ?
  Définition : prix moyen du gazole en Île-de-France par jour, variation par rapport à la
  veille, et volatilité = écart-type des variations des 30 jours précédents.
  z-score = variation ÷ volatilité ; anomalie si |z| > 3.
#}
with moyennes as (
    select jour.date_jour, avg(jour.prix_eur_litre) as prix_moyen
    from {{ ref('prix_journalier') }} as jour
    join {{ ref('dim_station') }} as station
        on station.station_id = jour.station_id and station.est_version_courante
    where jour.code_produit = 'GAZOLE' and jour.prix_recent and station.est_ile_de_france
    group by jour.date_jour
),

variations as (
    select
        date_jour,
        prix_moyen,
        safe_divide(prix_moyen, lag(prix_moyen) over (order by date_jour)) - 1 as variation_pct
    from moyennes
),

avec_volatilite as (
    select
        *,
        stddev(variation_pct) over (
            order by date_jour rows between 30 preceding and 1 preceding
        ) as volatilite_30j
    from variations
)

select
    *,
    safe_divide(variation_pct, volatilite_30j) as z_score,
    coalesce(abs(safe_divide(variation_pct, volatilite_30j)) > 3, false) as est_anormal
from avec_volatilite

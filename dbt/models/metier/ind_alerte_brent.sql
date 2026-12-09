{#
  Alerte amont : le Brent (en €/L) a-t-il pris 5 % ou plus sur les 5 derniers jours ouvrés ?
  Calculée une fois par jour, après la conversion en euros (voir schéma d'architecture).
#}
with brent as (
    select
        date_prix,
        prix_eur_litre,
        lag(prix_eur_litre, 5) over (order by date_prix) as prix_5_jours_ouvres_avant
    from {{ ref('brent_eur_litre') }}
    where prix_eur_litre is not null
)

select
    *,
    safe_divide(prix_eur_litre, prix_5_jours_ouvres_avant) - 1 as variation_5j_pct,
    coalesce(safe_divide(prix_eur_litre, prix_5_jours_ouvres_avant) - 1 >= 0.05, false)
        as alerte_hausse
from brent

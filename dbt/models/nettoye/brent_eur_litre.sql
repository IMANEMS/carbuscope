{#
  Rapprochement Brent ↔ pompe : on convertit le Brent dans l'unité de la pompe.
  prix €/L = prix $/baril × taux du jour ÷ 158,987 L.
  S'il n'y a pas de taux ce jour-là (week-end, jour férié BCE), on prend le dernier taux connu
  dans les 10 jours précédents.
#}
with candidats as (
    select
        brent.date_prix,
        brent.prix_usd_baril,
        brent.lot_id,
        taux.date_taux,
        taux.eur_pour_1_usd
    from {{ ref('stg_brent') }} as brent
    cross join unnest(
        generate_date_array(date_sub(brent.date_prix, interval 10 day), brent.date_prix)
    ) as jour
    left join {{ ref('stg_taux_change') }} as taux
        on taux.date_taux = jour
)

select
    date_prix,
    prix_usd_baril,
    eur_pour_1_usd,
    date_taux,
    prix_usd_baril * eur_pour_1_usd / 158.987 as prix_eur_litre,
    lot_id
from candidats
-- Le taux le plus récent ; les jours sans taux (NULL) passent en dernier.
qualify row_number() over (partition by date_prix order by date_taux desc nulls last) = 1

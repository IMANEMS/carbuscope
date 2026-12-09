{#
  Q2 – Quand le pétrole monte, combien de jours après le prix à la pompe monte-t-il aussi ?
  Définition : pour chaque décalage de 0 à 21 jours, corrélation entre le Brent en €/L au jour J
  et le prix moyen national du gazole au jour J + décalage. Le meilleur décalage est celui
  dont la corrélation est la plus forte. Fiable seulement après plusieurs semaines d'historique.
#}
with gazole as (
    select date_jour, avg(prix_eur_litre) as gazole_moyen
    from {{ ref('prix_journalier') }}
    where code_produit = 'GAZOLE' and prix_recent
    group by date_jour
),

brent as (
    select date_prix, prix_eur_litre as brent_eur_litre
    from {{ ref('brent_eur_litre') }}
    where prix_eur_litre is not null
),

par_decalage as (
    select
        decalage as delai_jours,
        corr(brent.brent_eur_litre, gazole.gazole_moyen) as correlation,
        count(*) as nb_jours_compares
    from unnest(generate_array(0, 21)) as decalage
    cross join brent
    join gazole on gazole.date_jour = date_add(brent.date_prix, interval decalage day)
    group by decalage
)

select
    *,
    row_number() over (order by correlation desc) = 1 and nb_jours_compares >= 10
        as est_meilleur_delai
from par_decalage

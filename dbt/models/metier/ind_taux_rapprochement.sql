{#
  Taux de rapprochement entre les deux sources de prix.
  Un prix à la pompe est « rapproché » si son produit est relié au pétrole brut dans la table
  de référence ET qu'un prix du Brent converti en €/L existe pour ce jour (ou les 5 jours avant,
  le Brent n'étant publié que les jours ouvrés).
#}
with pompe_par_jour as (
    select fait.date_prix, produit.code_parent, count(*) as nb_prix
    from {{ ref('fait_prix') }} as fait
    join {{ ref('dim_produit') }} as produit on produit.code_produit = fait.code_produit
    where fait.code_source = 'carburants'
    group by 1, 2
),

jours_couverts as (
    select distinct jour
    from {{ ref('brent_eur_litre') }} as brent,
        unnest(generate_date_array(brent.date_prix, date_add(brent.date_prix, interval 5 day))) as jour
    where brent.prix_eur_litre is not null
)

select
    sum(pompe.nb_prix) as nb_prix_pompe,
    sum(if(pompe.code_parent = 'PETROLE_BRUT' and couverts.jour is not null, pompe.nb_prix, 0))
        as nb_prix_rapproches,
    safe_divide(
        sum(if(pompe.code_parent = 'PETROLE_BRUT' and couverts.jour is not null, pompe.nb_prix, 0)),
        sum(pompe.nb_prix)
    ) as taux_rapprochement,
    (select count(*) from {{ ref('dim_produit') }} where code_parent = 'PETROLE_BRUT')
        as nb_produits_relies_au_brent
from pompe_par_jour as pompe
left join jours_couverts as couverts on couverts.jour = pompe.date_prix
